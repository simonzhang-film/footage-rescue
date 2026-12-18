import Foundation

/// 负责调用本地修复内核并解析 JSON-Lines 进度流。
/// 后续将 Python 内核替换为 Rust/Swift 二进制时，只需改此文件的可执行路径即可，UI 层零改动。
final class EngineBridge: @unchecked Sendable {
    enum BridgeError: LocalizedError {
        case engineNotFound(String)
        case cancelled
        case processFailed(String)

        var errorDescription: String? {
            switch self {
            case .engineNotFound(let msg): return msg
            case .cancelled: return "已取消操作"
            case .processFailed(let msg): return msg
            }
        }
    }

    private let lock = NSLock()
    private var activeProcess: Process?

    /// 查找 Python 解释器
    private static func findPython() -> String? {
        let candidates = [
            "/usr/local/bin/python3",
            "/opt/homebrew/bin/python3",
            "/usr/bin/python3",
        ]
        return candidates.first { FileManager.default.isExecutableFile(atPath: $0) }
    }

    /// 查找内核模块路径：优先 App Bundle 内置 engine，其次开发目录 src
    private static func findEngineRoot() -> String? {
        var candidates: [String] = []
        if let res = Bundle.main.resourceURL {
            candidates.append(res.appendingPathComponent("engine").path)
        }
        // 开发期从 macos/build/FootageRescue.app 往上回溯到项目根目录 src
        let exeDir = Bundle.main.bundleURL.deletingLastPathComponent()
        candidates.append(exeDir.appendingPathComponent("../../src").standardized.path)
        // 支持通过环境变量覆盖源码路径（开发调试用，不硬编码个人目录）
        if let envSrc = ProcessInfo.processInfo.environment["FOOTAGE_RESCUE_SRC"], !envSrc.isEmpty {
            candidates.append(envSrc)
        }

        let fm = FileManager.default
        return candidates.first { fm.fileExists(atPath: $0 + "/footage_rescue/__main__.py") }
    }

    func cancel() {
        lock.lock()
        let proc = activeProcess
        lock.unlock()
        if let proc, proc.isRunning {
            proc.terminate()
        }
    }

    private func makeProcess(args: [String]) throws -> Process {
        guard let py = Self.findPython() else {
            throw BridgeError.engineNotFound("未找到系统 python3，无法启动修复内核。")
        }
        guard let root = Self.findEngineRoot() else {
            throw BridgeError.engineNotFound("未找到内置修复内核（footage_rescue）。")
        }
        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: py)
        proc.arguments = ["-u", "-m", "footage_rescue"] + args

        var env = ProcessInfo.processInfo.environment
        let oldPath = env["PATH"] ?? "/usr/bin:/bin"
        env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + oldPath
        env["PYTHONPATH"] = root
        env["PYTHONUTF8"] = "1"
        proc.environment = env
        return proc
    }

    /// 一次性命令（用于 auto-match）
    func runAutoMatch(brokenPath: String, lang: AppLanguage) async throws -> AutoMatchResult {
        try await withCheckedThrowingContinuation { cont in
            DispatchQueue.global(qos: .userInitiated).async {
                do {
                    let proc = try self.makeProcess(args: ["auto-match", brokenPath, "--lang", lang.rawValue])
                    let outPipe = Pipe()
                    let errPipe = Pipe()
                    proc.standardOutput = outPipe
                    proc.standardError = errPipe
                    try proc.run()
                    let outData = outPipe.fileHandleForReading.readDataToEndOfFile()
                    let errData = errPipe.fileHandleForReading.readDataToEndOfFile()
                    proc.waitUntilExit()
                    if proc.terminationStatus != 0 {
                        let msg = String(data: errData, encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines)
                        cont.resume(throwing: BridgeError.processFailed(msg?.isEmpty == false ? msg! : "自动匹配失败"))
                        return
                    }
                    let decoded = try JSONDecoder().decode(AutoMatchResult.self, from: outData)
                    cont.resume(returning: decoded)
                } catch {
                    cont.resume(throwing: error)
                }
            }
        }
    }

    /// 流式 JSON-Lines 任务（用于扫描预览与无损导出）
    func runStreaming<DoneType: Decodable>(
        args: [String],
        doneType: DoneType.Type,
        onProgress: @escaping @Sendable (String, Double, String) -> Void
    ) async throws -> DoneType {
        try await withCheckedThrowingContinuation { cont in
            DispatchQueue.global(qos: .userInitiated).async {
                do {
                    let proc = try self.makeProcess(args: args)
                    let outPipe = Pipe()
                    let errPipe = Pipe()
                    proc.standardOutput = outPipe
                    proc.standardError = errPipe

                    self.lock.lock()
                    self.activeProcess = proc
                    self.lock.unlock()

                    defer {
                        self.lock.lock()
                        if self.activeProcess === proc {
                            self.activeProcess = nil
                        }
                        self.lock.unlock()
                    }

                    var buffer = Data()
                    var doneResult: DoneType?
                    var engineError: String?
                    var wasCancelled = false
                    let lineQueue = DispatchQueue(label: "com.footagerescue.jsonl")

                    let processLine: (Data) -> Void = { lineData in
                        guard !lineData.isEmpty else { return }
                        if let ev = try? JSONDecoder().decode(ProgressPayload.self, from: lineData) {
                            switch ev.event {
                            case "progress":
                                onProgress(ev.phase ?? "", ev.percent ?? 0, ev.message ?? "")
                            case "error":
                                engineError = ev.message ?? "内核执行失败"
                            case "cancelled":
                                wasCancelled = true
                            case "done":
                                if let decoded = try? JSONDecoder().decode(DoneType.self, from: lineData) {
                                    doneResult = decoded
                                }
                            default:
                                break
                            }
                        }
                    }

                    outPipe.fileHandleForReading.readabilityHandler = { handle in
                        let chunk = handle.availableData
                        guard !chunk.isEmpty else { return }
                        lineQueue.sync {
                            buffer.append(chunk)
                            while let nl = buffer.firstIndex(of: 0x0A) {
                                let line = buffer.subdata(in: buffer.startIndex..<nl)
                                buffer.removeSubrange(buffer.startIndex...nl)
                                processLine(line)
                            }
                        }
                    }

                    try proc.run()
                    proc.waitUntilExit()
                    outPipe.fileHandleForReading.readabilityHandler = nil

                    let tail = outPipe.fileHandleForReading.readDataToEndOfFile()
                    let errData = errPipe.fileHandleForReading.readDataToEndOfFile()

                    lineQueue.sync {
                        if !tail.isEmpty { buffer.append(tail) }
                        if !buffer.isEmpty {
                            let lines = buffer.split(separator: 0x0A)
                            for l in lines { processLine(Data(l)) }
                        }
                    }

                    if wasCancelled || proc.terminationReason == .uncaughtSignal {
                        cont.resume(throwing: BridgeError.cancelled)
                        return
                    }
                    if let doneResult {
                        cont.resume(returning: doneResult)
                        return
                    }
                    if let engineError {
                        cont.resume(throwing: BridgeError.processFailed(engineError))
                        return
                    }
                    let errText = String(data: errData, encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines)
                    cont.resume(throwing: BridgeError.processFailed(
                        (errText?.isEmpty == false) ? errText! : "处理中断（退出码 \(proc.terminationStatus)）"
                    ))
                } catch {
                    cont.resume(throwing: error)
                }
            }
        }
    }
}
