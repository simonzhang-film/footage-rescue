import AVKit
import AppKit
import SwiftUI
import UniformTypeIdentifiers

// MARK: - 主状态管理

@MainActor
final class RescueViewModel: ObservableObject {
    @Published var brokenURL: URL?
    @Published var brokenSize: Int64 = 0
    @Published var refURL: URL?

    @Published var matchInfo: AutoMatchResult?
    @Published var isMatching = false

    @Published var isBusy = false
    @Published var busyMode: String = "" // "inspect" | "export"
    @Published var progressPhase: String = ""
    @Published var progressValue: Double = 0
    @Published var progressMessage: String = ""

    @Published var inspectResult: InspectResult?
    @Published var exportResult: ExportResult?
    @Published var savedPreviewURL: URL?
    @Published var errorMessage: String?

    @Published var player: AVPlayer?
    @Published var posterImage: NSImage?

    private let bridge = EngineBridge()
    private var previewSessionDir: URL?

    var canScan: Bool {
        brokenURL != nil && refURL != nil && !isBusy && !(matchInfo?.isZeroByte ?? false)
    }

    var canDownloadPreview: Bool {
        guard let p = inspectResult?.previewVideo else { return false }
        return !isBusy && FileManager.default.fileExists(atPath: p)
    }

    var canSavePoster: Bool {
        guard let p = inspectResult?.posterImage else { return false }
        return !isBusy && FileManager.default.fileExists(atPath: p)
    }

    var canExport: Bool {
        inspectResult != nil && brokenURL != nil && refURL != nil && !isBusy
    }

    func setBrokenFile(_ url: URL) {
        cleanupPreview()
        brokenURL = url
        refURL = nil
        matchInfo = nil
        inspectResult = nil
        exportResult = nil
        savedPreviewURL = nil
        errorMessage = nil

        if let attrs = try? FileManager.default.attributesOfItem(atPath: url.path),
           let sz = attrs[.size] as? Int64 {
            brokenSize = sz
        } else {
            brokenSize = 0
        }

        // 自动检测 0B 文件并匹配同目录最佳参考样片
        isMatching = true
        Task {
            do {
                let res = try await bridge.runAutoMatch(brokenPath: url.path)
                self.matchInfo = res
                if let best = res.bestRef {
                    self.refURL = URL(fileURLWithPath: best)
                }
            } catch {
                self.errorMessage = error.localizedDescription
            }
            self.isMatching = false
        }
    }

    func setReferenceFile(_ url: URL) {
        refURL = url
        inspectResult = nil
        exportResult = nil
        savedPreviewURL = nil
        errorMessage = nil
        cleanupPreview()
    }

    func startInspectAndPreview() {
        guard let broken = brokenURL, let ref = refURL else { return }
        cleanupPreview()
        errorMessage = nil
        exportResult = nil
        savedPreviewURL = nil
        inspectResult = nil
        isBusy = true
        busyMode = "inspect"
        progressPhase = "analyzing"
        progressValue = 0
        progressMessage = "正在初始化…"

        let tempDir = FileManager.default.temporaryDirectory
            .appendingPathComponent("FootageRescue-\(UUID().uuidString)", isDirectory: true)
        previewSessionDir = tempDir

        Task {
            do {
                let done = try await bridge.runStreaming(
                    args: [
                        "inspect-preview",
                        broken.path,
                        "--ref", ref.path,
                        "--preview-dir", tempDir.path,
                        "--seconds", "6",
                        "--progress",
                    ],
                    doneType: InspectDonePayload.self
                ) { phase, pct, msg in
                    Task { @MainActor in
                        self.progressPhase = phase
                        self.progressValue = pct
                        self.progressMessage = msg
                    }
                }
                self.inspectResult = done.result
                self.loadPreviewMedia(from: done.result)
            } catch {
                self.errorMessage = error.localizedDescription
            }
            self.isBusy = false
            self.busyMode = ""
        }
    }

    func downloadPreviewVideo() {
        guard let srcPath = inspectResult?.previewVideo,
              let broken = brokenURL,
              FileManager.default.fileExists(atPath: srcPath) else { return }

        let panel = NSSavePanel()
        panel.title = "下载带水印预览视频"
        panel.prompt = "保存预览视频"
        let stem = broken.deletingPathExtension().lastPathComponent
        panel.nameFieldStringValue = "\(stem)_恢复预览.mp4"
        panel.directoryURL = FileManager.default.urls(for: .desktopDirectory, in: .userDomainMask).first
            ?? broken.deletingLastPathComponent()
        panel.allowedContentTypes = [.mpeg4Movie]
        panel.canCreateDirectories = true

        guard panel.runModal() == .OK, let dest = panel.url else { return }
        do {
            let fm = FileManager.default
            if fm.fileExists(atPath: dest.path) {
                try fm.removeItem(at: dest)
            }
            try fm.copyItem(at: URL(fileURLWithPath: srcPath), to: dest)
            savedPreviewURL = dest
            errorMessage = nil
        } catch {
            errorMessage = "保存预览视频失败：\(error.localizedDescription)"
        }
    }

    func downloadPosterImage() {
        guard let srcPath = inspectResult?.posterImage,
              let broken = brokenURL,
              FileManager.default.fileExists(atPath: srcPath) else { return }

        let panel = NSSavePanel()
        panel.title = "保存带水印预览截图"
        panel.prompt = "保存截图"
        let stem = broken.deletingPathExtension().lastPathComponent
        panel.nameFieldStringValue = "\(stem)_恢复预览截图.jpg"
        panel.directoryURL = FileManager.default.urls(for: .desktopDirectory, in: .userDomainMask).first
            ?? broken.deletingLastPathComponent()
        panel.allowedContentTypes = [.jpeg]
        panel.canCreateDirectories = true

        guard panel.runModal() == .OK, let dest = panel.url else { return }
        do {
            let fm = FileManager.default
            if fm.fileExists(atPath: dest.path) {
                try fm.removeItem(at: dest)
            }
            try fm.copyItem(at: URL(fileURLWithPath: srcPath), to: dest)
            savedPreviewURL = dest
            errorMessage = nil
        } catch {
            errorMessage = "保存预览截图失败：\(error.localizedDescription)"
        }
    }

    func revealSavedPreviewInFinder() {
        guard let url = savedPreviewURL else { return }
        NSWorkspace.shared.activateFileViewerSelecting([url])
    }

    func startExport() {
        guard let broken = brokenURL, let ref = refURL else { return }

        let panel = NSSavePanel()
        panel.title = "导出无损修复成片"
        panel.prompt = "开始无损导出"
        let ext = ref.pathExtension.isEmpty ? "MP4" : ref.pathExtension
        let stem = broken.deletingPathExtension().lastPathComponent
        panel.nameFieldStringValue = "\(stem)_repaired.\(ext)"
        panel.directoryURL = broken.deletingLastPathComponent()
        panel.canCreateDirectories = true

        guard panel.runModal() == .OK, let dest = panel.url else { return }

        errorMessage = nil
        exportResult = nil
        isBusy = true
        busyMode = "export"
        progressPhase = "scanning"
        progressValue = 0
        progressMessage = "准备无损导出…"

        Task {
            do {
                let done = try await bridge.runStreaming(
                    args: [
                        "repair",
                        broken.path,
                        "--ref", ref.path,
                        "-o", dest.path,
                        "--progress",
                    ],
                    doneType: ExportDonePayload.self
                ) { phase, pct, msg in
                    Task { @MainActor in
                        self.progressPhase = phase
                        self.progressValue = pct
                        self.progressMessage = msg
                    }
                }
                self.exportResult = done.result
            } catch {
                self.errorMessage = error.localizedDescription
            }
            self.isBusy = false
            self.busyMode = ""
        }
    }

    func cancelTask() {
        bridge.cancel()
    }

    func openPanel(title: String, allowed: [UTType], onPick: (URL) -> Void) {
        let panel = NSOpenPanel()
        panel.title = title
        panel.allowsMultipleSelection = false
        panel.canChooseDirectories = false
        panel.canChooseFiles = true
        if !allowed.isEmpty {
            panel.allowedContentTypes = allowed
        }
        if panel.runModal() == .OK, let url = panel.url {
            onPick(url)
        }
    }

    func revealExportedInFinder() {
        guard let path = exportResult?.output else { return }
        NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: path)])
    }

    func openExportedWithDefaultApp() {
        guard let path = exportResult?.output else { return }
        NSWorkspace.shared.open(URL(fileURLWithPath: path))
    }

    private func loadPreviewMedia(from result: InspectResult) {
        if let poster = result.posterImage, let img = NSImage(contentsOfFile: poster) {
            posterImage = img
        }
        if let video = result.previewVideo, FileManager.default.fileExists(atPath: video) {
            let p = AVPlayer(url: URL(fileURLWithPath: video))
            player = p
            p.play()
        }
    }

    func cleanupPreview() {
        player?.pause()
        player = nil
        posterImage = nil
        if let dir = previewSessionDir {
            try? FileManager.default.removeItem(at: dir)
            previewSessionDir = nil
        }
    }
}

// MARK: - 主界面

struct ContentView: View {
    @StateObject private var vm = RescueViewModel()

    var body: some View {
        HStack(spacing: 0) {
            leftSidebar
                .frame(width: 340)
                .background(Color(nsColor: .windowBackgroundColor))

            Divider()

            rightWorkspace
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background(Color(nsColor: .controlBackgroundColor).opacity(0.45))
        }
        .frame(minWidth: 980, minHeight: 650)
        .onDisappear { vm.cleanupPreview() }
    }

    // MARK: 左侧面板

    private var leftSidebar: some View {
        VStack(alignment: .leading, spacing: 16) {
            // 顶部品牌头
            HStack(spacing: 10) {
                ZStack {
                    RoundedRectangle(cornerRadius: 10, style: .continuous)
                        .fill(LinearGradient(
                            colors: [Color(red: 0.12, green: 0.52, blue: 0.96), Color(red: 0.36, green: 0.30, blue: 0.92)],
                            startPoint: .topLeading, endPoint: .bottomTrailing
                        ))
                        .frame(width: 38, height: 38)
                    Image(systemName: "film.stack.fill")
                        .font(.system(size: 18, weight: .semibold))
                        .foregroundColor(.white)
                }
                VStack(alignment: .leading, spacing: 2) {
                    Text("Footage Rescue")
                        .font(.system(size: 16, weight: .bold))
                    Text("相机断电素材无损急救 · 本地引擎")
                        .font(.system(size: 11))
                        .foregroundColor(.secondary)
                }
                Spacer()
            }
            .padding(.bottom, 4)

            // 1. 损坏素材拖入区
            VStack(alignment: .leading, spacing: 8) {
                Label("1. 损坏文件（.RSV / .MDT / .MP4）", systemImage: "exclamationmark.triangle.fill")
                    .font(.system(size: 12, weight: .semibold))
                    .foregroundColor(.primary)

                FileDropBox(
                    title: "拖入断电损坏的视频文件",
                    subtitle: "支持 Sony .RSV · DJI .MP4 · Panasonic .MDT",
                    selectedURL: vm.brokenURL,
                    detail: vm.brokenURL != nil ? Formatters.bytes(vm.brokenSize) : nil,
                    badge: vm.matchInfo?.brand,
                    accent: .orange,
                    onDropURL: { vm.setBrokenFile($0) },
                    onTapBrowse: {
                        vm.openPanel(title: "选择损坏的素材文件", allowed: []) { vm.setBrokenFile($0) }
                    }
                )
            }

            // 0B 空文件醒目告警
            if let info = vm.matchInfo, info.isZeroByte {
                HStack(alignment: .top, spacing: 8) {
                    Image(systemName: "externaldrive.badge.exclamationmark")
                        .foregroundColor(.orange)
                        .font(.system(size: 15))
                    VStack(alignment: .leading, spacing: 4) {
                        Text("检测到 0 字节空文件")
                            .font(.system(size: 12, weight: .bold))
                            .foregroundColor(.orange)
                        Text(info.notice)
                            .font(.system(size: 11))
                            .foregroundColor(.secondary)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
                .padding(10)
                .background(Color.orange.opacity(0.12))
                .cornerRadius(10)
                .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color.orange.opacity(0.35), lineWidth: 1))
            }

            // 2. 参考样本选择区
            VStack(alignment: .leading, spacing: 8) {
                HStack {
                    Label("2. 同参数参考样本", systemImage: "checkmark.seal.fill")
                        .font(.system(size: 12, weight: .semibold))
                    Spacer()
                    if vm.isMatching {
                        ProgressView().scaleEffect(0.55)
                        Text("匹配同目录…").font(.system(size: 11)).foregroundColor(.secondary)
                    } else if let best = vm.matchInfo?.candidates.first, best.path == vm.refURL?.path {
                        Text("自动匹配 \(Formatters.percent(best.score))")
                            .font(.system(size: 10, weight: .semibold))
                            .padding(.horizontal, 7).padding(.vertical, 2)
                            .background(Color.green.opacity(0.18))
                            .foregroundColor(.green)
                            .cornerRadius(6)
                    }
                }

                FileDropBox(
                    title: "拖入同机身同参数正常样片",
                    subtitle: "选中损坏文件后会自动匹配同目录样片",
                    selectedURL: vm.refURL,
                    detail: vm.matchInfo?.candidates.first(where: { $0.path == vm.refURL?.path })?.codec,
                    badge: nil,
                    accent: .blue,
                    onDropURL: { vm.setReferenceFile($0) },
                    onTapBrowse: {
                        vm.openPanel(title: "选择正常参考样片", allowed: [.mpeg4Movie, .quickTimeMovie]) {
                            vm.setReferenceFile($0)
                        }
                    }
                )

                // 若同目录有多个候选参考片，允许快速切换
                if let cands = vm.matchInfo?.candidates, cands.count > 1 {
                    Menu("切换同目录其他候选样本 (\(cands.count))") {
                        ForEach(cands) { c in
                            Button("\(c.name)  [\(c.codec) · \(Formatters.percent(c.score))]") {
                                vm.setReferenceFile(URL(fileURLWithPath: c.path))
                            }
                        }
                    }
                    .font(.system(size: 11))
                }
            }

            Spacer()

            // 安全承诺
            HStack(spacing: 6) {
                Image(systemName: "lock.shield.fill")
                    .foregroundColor(.green)
                    .font(.system(size: 12))
                Text("全程本地只读扫描，绝不修改原卡或原文件")
                    .font(.system(size: 11))
                    .foregroundColor(.secondary)
            }

            // 扫描与预览主按钮
            HStack(spacing: 8) {
                Button(action: { vm.startInspectAndPreview() }) {
                    HStack {
                        Image(systemName: "play.rectangle.on.rectangle.fill")
                        Text(vm.isBusy && vm.busyMode == "inspect" ? "正在扫描并生成预览…" : "扫描并生成免费预览")
                            .fontWeight(.semibold)
                    }
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 9)
                }
                .buttonStyle(.borderedProminent)
                .controlSize(.large)
                .disabled(!vm.canScan)
                .keyboardShortcut(.defaultAction)

                if vm.isBusy {
                    Button("取消") { vm.cancelTask() }
                        .buttonStyle(.bordered)
                        .controlSize(.large)
                }
            }
        }
        .padding(18)
    }

    // MARK: 右侧预览与诊断工作台

    private var rightWorkspace: some View {
        VStack(spacing: 0) {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    previewMonitor

                    if let err = vm.errorMessage {
                        errorBanner(err)
                    }

                    if let res = vm.inspectResult {
                        metricsGrid(res)
                        tracksCard(res)
                        notesSection(res)
                    } else if !vm.isBusy {
                        howItWorksCard
                    }
                }
                .padding(20)
            }

            Divider()

            bottomExportBar
                .padding(.horizontal, 20)
                .padding(.vertical, 14)
                .background(Color(nsColor: .windowBackgroundColor))
        }
    }

    private var previewMonitor: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 12, style: .continuous)
                .fill(Color.black)

            if let player = vm.player {
                VideoPlayer(player: player)
                    .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
            } else if let img = vm.posterImage {
                Image(nsImage: img)
                    .resizable()
                    .scaledToFit()
                    .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
            } else if vm.isBusy && vm.busyMode == "inspect" {
                VStack(spacing: 12) {
                    ProgressView()
                        .scaleEffect(1.1)
                        .tint(.white)
                    Text(vm.progressMessage.isEmpty ? "正在分析素材…" : vm.progressMessage)
                        .font(.system(size: 13))
                        .foregroundColor(.white.opacity(0.85))
                }
            } else {
                VStack(spacing: 10) {
                    Image(systemName: "video.badge.waveform")
                        .font(.system(size: 40))
                        .foregroundColor(.white.opacity(0.28))
                    Text("拖入损坏素材后点击“扫描并生成免费预览”")
                        .font(.system(size: 14, weight: .medium))
                        .foregroundColor(.white.opacity(0.65))
                    Text("自动生成前 6 秒原生可播预览画面与声音 · 正式导出保持原片 10-bit 4:2:2 无重编码")
                        .font(.system(size: 11))
                        .foregroundColor(.white.opacity(0.4))
                }
                .padding()
            }

            if let res = vm.inspectResult {
                VStack {
                    HStack(spacing: 8) {
                        HStack(spacing: 6) {
                            Circle().fill(Color.green).frame(width: 7, height: 7)
                            Text("前 \(String(format: "%.1f", res.previewDuration)) 秒带水印预览 · 正式导出无水印零重编码")
                                .font(.system(size: 11, weight: .medium))
                        }
                        .padding(.horizontal, 10).padding(.vertical, 5)
                        .background(.ultraThinMaterial)
                        .cornerRadius(20)

                        Spacer()

                        if vm.canSavePoster {
                            Button(action: { vm.downloadPosterImage() }) {
                                Label("存截图", systemImage: "camera.fill")
                                    .font(.system(size: 11, weight: .medium))
                                    .padding(.horizontal, 9).padding(.vertical, 5)
                                    .background(.ultraThinMaterial)
                                    .cornerRadius(16)
                            }
                            .buttonStyle(.plain)
                            .help("保存带“恢复预览”水印的高清截图")
                        }

                        if vm.canDownloadPreview {
                            Button(action: { vm.downloadPreviewVideo() }) {
                                Label("下载预览视频", systemImage: "arrow.down.circle.fill")
                                    .font(.system(size: 11, weight: .semibold))
                                    .padding(.horizontal, 10).padding(.vertical, 5)
                                    .background(Color.accentColor.opacity(0.88))
                                    .foregroundColor(.white)
                                    .cornerRadius(16)
                            }
                            .buttonStyle(.plain)
                            .help("导出带居中 20% 透明度“恢复预览”水印的 MP4 预览片段发给客户验货")
                        }
                    }
                    Spacer()
                }
                .padding(12)
            }
        }
        .frame(height: 310)
        .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).stroke(Color.primary.opacity(0.08), lineWidth: 1))
    }

    private func metricsGrid(_ res: InspectResult) -> some View {
        HStack(spacing: 12) {
            MetricTile(
                title: "可恢复时长",
                value: Formatters.duration(res.durationSeconds),
                icon: "clock.fill",
                tint: .blue
            )
            MetricTile(
                title: "数据识别率",
                value: Formatters.percent(res.recoveredRatio),
                icon: "checkmark.circle.fill",
                tint: res.recoveredRatio >= 0.95 ? .green : .orange
            )
            MetricTile(
                title: "陀螺仪元数据",
                value: res.hasRtmd ? "rtmd 无损保留" : "无元数据轨",
                icon: "gyroscope",
                tint: res.hasRtmd ? .purple : .secondary
            )
            MetricTile(
                title: "预计成片体积",
                value: Formatters.bytes(res.estimatedOutputBytes),
                icon: "internaldrive.fill",
                tint: .teal
            )
        }
    }

    private func tracksCard(_ res: InspectResult) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Text("已识别轨道明细")
                    .font(.system(size: 13, weight: .semibold))
                Spacer()
                Text(res.stopReason)
                    .font(.system(size: 11))
                    .foregroundColor(.secondary)
            }

            ForEach(res.tracks) { t in
                HStack(spacing: 10) {
                    Image(systemName: t.iconName)
                        .frame(width: 20)
                        .foregroundColor(.accentColor)
                    Text("轨道 \(t.trackId) · \(t.handlerDisplay)")
                        .font(.system(size: 12, weight: .medium))
                    Text(t.codec.uppercased())
                        .font(.system(size: 10, weight: .bold, design: .monospaced))
                        .padding(.horizontal, 6).padding(.vertical, 2)
                        .background(Color.primary.opacity(0.07))
                        .cornerRadius(4)
                    Spacer()
                    if let kf = t.keyframes {
                        Text("\(t.samples) 帧（\(kf) 关键帧）")
                            .font(.system(size: 12))
                            .foregroundColor(.secondary)
                    } else {
                        Text("\(t.samples) 样本")
                            .font(.system(size: 12))
                            .foregroundColor(.secondary)
                    }
                    Text(Formatters.duration(t.seconds))
                        .font(.system(size: 12, design: .monospaced))
                        .frame(width: 78, alignment: .trailing)
                }
                .padding(.vertical, 4)
            }
        }
        .padding(14)
        .background(Color(nsColor: .windowBackgroundColor))
        .cornerRadius(10)
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color.primary.opacity(0.07), lineWidth: 1))
    }

    @ViewBuilder
    private func notesSection(_ res: InspectResult) -> some View {
        if !res.warnings.isEmpty || !res.previewNote.isEmpty {
            VStack(alignment: .leading, spacing: 6) {
                ForEach(res.warnings, id: \.self) { w in
                    Label(w, systemImage: "exclamationmark.triangle.fill")
                        .font(.system(size: 12))
                        .foregroundColor(.orange)
                }
                if !res.previewNote.isEmpty {
                    Label(res.previewNote, systemImage: "info.circle.fill")
                        .font(.system(size: 12))
                        .foregroundColor(.secondary)
                }
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Color.orange.opacity(0.09))
            .cornerRadius(10)
        }
    }

    private var howItWorksCard: some View {
        HStack(spacing: 14) {
            StepHint(num: "1", title: "拖入损坏素材", desc: "支持索尼 .RSV、松下 .MDT、大疆截断 .MP4")
            StepHint(num: "2", title: "自动匹配参考片", desc: "同目录自动验证编码与块交织，无需猜参数")
            StepHint(num: "3", title: "确认预览再导出", desc: "零重编码保住 10-bit 4:2:2 与 rtmd 陀螺仪")
        }
    }

    private func errorBanner(_ msg: String) -> some View {
        HStack(spacing: 8) {
            Image(systemName: "xmark.octagon.fill").foregroundColor(.red)
            Text(msg).font(.system(size: 12)).foregroundColor(.primary)
            Spacer()
        }
        .padding(12)
        .background(Color.red.opacity(0.12))
        .cornerRadius(10)
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color.red.opacity(0.35), lineWidth: 1))
    }

    // MARK: 底部导出栏

    private var bottomExportBar: some View {
        HStack(spacing: 16) {
            VStack(alignment: .leading, spacing: 4) {
                if vm.isBusy {
                    HStack {
                        Text(phaseLabel(vm.progressPhase))
                            .font(.system(size: 12, weight: .semibold))
                        Text(vm.progressMessage)
                            .font(.system(size: 12))
                            .foregroundColor(.secondary)
                        Spacer()
                        Text(Formatters.percent(vm.progressValue))
                            .font(.system(size: 12, design: .monospaced))
                    }
                    ProgressView(value: vm.progressValue)
                        .progressViewStyle(.linear)
                } else if let exp = vm.exportResult {
                    HStack(spacing: 8) {
                        Image(systemName: "checkmark.circle.fill").foregroundColor(.green)
                        Text("无损导出完成：\(URL(fileURLWithPath: exp.output).lastPathComponent)（\(Formatters.bytes(exp.bytesWritten)) · \(Formatters.duration(exp.durationSeconds))）")
                            .font(.system(size: 12, weight: .medium))
                            .lineLimit(1)
                    }
                } else if let saved = vm.savedPreviewURL {
                    HStack(spacing: 8) {
                        Image(systemName: "checkmark.circle.fill").foregroundColor(.blue)
                        Text("带水印预览已保存：\(saved.lastPathComponent)")
                            .font(.system(size: 12, weight: .medium))
                            .lineLimit(1)
                        Button("在访达中显示") { vm.revealSavedPreviewInFinder() }
                            .buttonStyle(.link)
                            .font(.system(size: 12))
                    }
                } else if let res = vm.inspectResult {
                    Text("可先下载带“恢复预览”水印片段发给客户验货，确认后再导出完整 \(Formatters.duration(res.durationSeconds)) 无损原片")
                        .font(.system(size: 12))
                        .foregroundColor(.secondary)
                } else {
                    Text("就绪 · 等待导入素材")
                        .font(.system(size: 12))
                        .foregroundColor(.secondary)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)

            if vm.exportResult != nil && !vm.isBusy {
                Button("在访达中显示") { vm.revealExportedInFinder() }
                    .buttonStyle(.bordered)
                Button("播放成片") { vm.openExportedWithDefaultApp() }
                    .buttonStyle(.bordered)
            }

            Button(action: { vm.downloadPreviewVideo() }) {
                HStack(spacing: 5) {
                    Image(systemName: "arrow.down.to.line.compact")
                    Text("下载预览…")
                        .fontWeight(.medium)
                }
                .padding(.horizontal, 10)
                .padding(.vertical, 6)
            }
            .buttonStyle(.bordered)
            .controlSize(.large)
            .disabled(!vm.canDownloadPreview)

            Button(action: { vm.startExport() }) {
                HStack(spacing: 6) {
                    Image(systemName: "square.and.arrow.down.fill")
                    Text(vm.isBusy && vm.busyMode == "export" ? "正在无损导出…" : "导出完整无损成片…")
                        .fontWeight(.semibold)
                }
                .padding(.horizontal, 14)
                .padding(.vertical, 6)
            }
            .buttonStyle(.borderedProminent)
            .tint(.green)
            .controlSize(.large)
            .disabled(!vm.canExport)
        }
    }

    private func phaseLabel(_ phase: String) -> String {
        switch phase {
        case "analyzing": return "解析样本"
        case "scanning": return "扫描码流"
        case "preview": return "生成预览"
        case "building": return "重建索引"
        case "writing": return "流式写盘"
        default: return "处理中"
        }
    }
}

// MARK: - 复用子组件

struct FileDropBox: View {
    let title: String
    let subtitle: String
    let selectedURL: URL?
    let detail: String?
    let badge: String?
    let accent: Color
    let onDropURL: (URL) -> Void
    let onTapBrowse: () -> Void

    @State private var isTargeted = false

    var body: some View {
        Button(action: onTapBrowse) {
            VStack(alignment: .leading, spacing: 6) {
                if let url = selectedURL {
                    HStack {
                        Image(systemName: "doc.fill")
                            .foregroundColor(accent)
                        Text(url.lastPathComponent)
                            .font(.system(size: 12, weight: .semibold))
                            .lineLimit(1)
                            .truncationMode(.middle)
                        Spacer()
                        if let badge {
                            Text(badge)
                                .font(.system(size: 10, weight: .medium))
                                .padding(.horizontal, 6).padding(.vertical, 2)
                                .background(accent.opacity(0.15))
                                .foregroundColor(accent)
                                .cornerRadius(5)
                        }
                    }
                    HStack {
                        Text(url.deletingLastPathComponent().lastPathComponent + "/")
                            .font(.system(size: 10))
                            .foregroundColor(.secondary)
                            .lineLimit(1)
                        if let detail {
                            Text("· " + detail)
                                .font(.system(size: 10, design: .monospaced))
                                .foregroundColor(.secondary)
                        }
                        Spacer()
                        Text("点击更换")
                            .font(.system(size: 10))
                            .foregroundColor(accent)
                    }
                } else {
                    HStack {
                        Spacer()
                        VStack(spacing: 4) {
                            Image(systemName: "arrow.down.doc.fill")
                                .font(.system(size: 18))
                                .foregroundColor(isTargeted ? accent : .secondary)
                            Text(title)
                                .font(.system(size: 12, weight: .medium))
                                .foregroundColor(.primary)
                            Text(subtitle)
                                .font(.system(size: 10))
                                .foregroundColor(.secondary)
                                .multilineTextAlignment(.center)
                        }
                        .padding(.vertical, 10)
                        Spacer()
                    }
                }
            }
            .padding(12)
            .background(isTargeted ? accent.opacity(0.12) : Color.primary.opacity(0.035))
            .cornerRadius(10)
            .overlay(
                RoundedRectangle(cornerRadius: 10)
                    .strokeBorder(
                        isTargeted ? accent : Color.primary.opacity(0.15),
                        style: StrokeStyle(lineWidth: isTargeted ? 2 : 1, dash: selectedURL == nil ? [5, 4] : [])
                    )
            )
        }
        .buttonStyle(.plain)
        .onDrop(of: [.fileURL], isTargeted: $isTargeted) { providers in
            guard let item = providers.first else { return false }
            _ = item.loadObject(ofClass: URL.self) { url, _ in
                if let url {
                    DispatchQueue.main.async { onDropURL(url) }
                }
            }
            return true
        }
    }
}

struct MetricTile: View {
    let title: String
    let value: String
    let icon: String
    let tint: Color

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 5) {
                Image(systemName: icon)
                    .font(.system(size: 11))
                    .foregroundColor(tint)
                Text(title)
                    .font(.system(size: 11))
                    .foregroundColor(.secondary)
            }
            Text(value)
                .font(.system(size: 15, weight: .bold))
                .lineLimit(1)
                .minimumScaleFactor(0.8)
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color(nsColor: .windowBackgroundColor))
        .cornerRadius(10)
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color.primary.opacity(0.07), lineWidth: 1))
    }
}

struct StepHint: View {
    let num: String
    let title: String
    let desc: String

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text("步骤 \(num)")
                .font(.system(size: 10, weight: .bold))
                .foregroundColor(.accentColor)
            Text(title)
                .font(.system(size: 13, weight: .semibold))
            Text(desc)
                .font(.system(size: 11))
                .foregroundColor(.secondary)
                .fixedSize(horizontal: false, vertical: true)
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color(nsColor: .windowBackgroundColor))
        .cornerRadius(10)
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color.primary.opacity(0.07), lineWidth: 1))
    }
}
