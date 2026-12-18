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

    func setBrokenFile(_ url: URL, lang: AppLanguage) {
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
        refreshAutoMatch(url: url, lang: lang, keepExistingRef: false)
    }

    func refreshMatchForLanguage(_ lang: AppLanguage) {
        guard let url = brokenURL, !isBusy else { return }
        refreshAutoMatch(url: url, lang: lang, keepExistingRef: true)
    }

    private func refreshAutoMatch(url: URL, lang: AppLanguage, keepExistingRef: Bool) {
        isMatching = true
        Task {
            do {
                let res = try await bridge.runAutoMatch(brokenPath: url.path, lang: lang)
                self.matchInfo = res
                if !keepExistingRef, let best = res.bestRef {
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

    func startInspectAndPreview(lang: AppLanguage) {
        guard let broken = brokenURL, let ref = refURL else { return }
        let l10n = L10n(lang: lang)
        cleanupPreview()
        errorMessage = nil
        exportResult = nil
        savedPreviewURL = nil
        inspectResult = nil
        isBusy = true
        busyMode = "inspect"
        progressPhase = "analyzing"
        progressValue = 0
        progressMessage = l10n.initMessage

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
                        "--lang", lang.rawValue,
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

    func downloadPreviewVideo(lang: AppLanguage) {
        guard let srcPath = inspectResult?.previewVideo,
              let broken = brokenURL,
              FileManager.default.fileExists(atPath: srcPath) else { return }
        let l10n = L10n(lang: lang)

        let panel = NSSavePanel()
        panel.title = l10n.savePreviewPanelTitle
        panel.prompt = l10n.savePreviewPanelPrompt
        let stem = broken.deletingPathExtension().lastPathComponent
        panel.nameFieldStringValue = l10n.previewVideoFilename(stem)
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
            errorMessage = l10n.savePreviewError(error.localizedDescription)
        }
    }

    func downloadPosterImage(lang: AppLanguage) {
        guard let srcPath = inspectResult?.posterImage,
              let broken = brokenURL,
              FileManager.default.fileExists(atPath: srcPath) else { return }
        let l10n = L10n(lang: lang)

        let panel = NSSavePanel()
        panel.title = l10n.savePosterPanelTitle
        panel.prompt = l10n.savePosterPanelPrompt
        let stem = broken.deletingPathExtension().lastPathComponent
        panel.nameFieldStringValue = l10n.posterFilename(stem)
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
            errorMessage = l10n.savePosterError(error.localizedDescription)
        }
    }

    func revealSavedPreviewInFinder() {
        guard let url = savedPreviewURL else { return }
        NSWorkspace.shared.activateFileViewerSelecting([url])
    }

    func startExport(lang: AppLanguage) {
        guard let broken = brokenURL, let ref = refURL else { return }
        let l10n = L10n(lang: lang)

        let panel = NSSavePanel()
        panel.title = l10n.exportPanelTitle
        panel.prompt = l10n.exportPanelPrompt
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
        progressMessage = l10n.prepareExportMessage

        Task {
            do {
                let done = try await bridge.runStreaming(
                    args: [
                        "repair",
                        broken.path,
                        "--ref", ref.path,
                        "-o", dest.path,
                        "--lang", lang.rawValue,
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
    @AppStorage("footageRescue.language") private var langRaw: String = AppLanguage.zh.rawValue
    @StateObject private var vm = RescueViewModel()

    private var lang: AppLanguage {
        AppLanguage(rawValue: langRaw) ?? .zh
    }

    private var l10n: L10n {
        L10n(lang: lang)
    }

    var body: some View {
        HStack(spacing: 0) {
            leftSidebar
                .frame(width: 356)
                .background(Color(nsColor: .windowBackgroundColor))

            Divider()

            rightWorkspace
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background(Color(nsColor: .controlBackgroundColor).opacity(0.45))
        }
        .frame(minWidth: 1000, minHeight: 650)
        .onChange(of: langRaw) { _, newValue in
            if let newLang = AppLanguage(rawValue: newValue) {
                vm.refreshMatchForLanguage(newLang)
            }
        }
        .onDisappear { vm.cleanupPreview() }
    }

    // MARK: 左侧面板

    private var leftSidebar: some View {
        VStack(alignment: .leading, spacing: 16) {
            // 顶部品牌头 + 中英文切换开关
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
                        .font(.system(size: 15, weight: .bold))
                    Text(l10n.appSubtitle)
                        .font(.system(size: 10.5))
                        .foregroundColor(.secondary)
                        .lineLimit(1)
                }
                Spacer(minLength: 4)
                LanguageSwitchPill(selected: Binding(
                    get: { lang },
                    set: { langRaw = $0.rawValue }
                ))
            }
            .padding(.bottom, 4)

            // 1. 损坏素材拖入区
            VStack(alignment: .leading, spacing: 8) {
                Label(l10n.step1Header, systemImage: "exclamationmark.triangle.fill")
                    .font(.system(size: 12, weight: .semibold))
                    .foregroundColor(.primary)

                FileDropBox(
                    title: l10n.step1DropTitle,
                    subtitle: l10n.step1DropSubtitle,
                    replaceLabel: l10n.clickToReplace,
                    selectedURL: vm.brokenURL,
                    detail: vm.brokenURL != nil ? Formatters.bytes(vm.brokenSize) : nil,
                    badge: vm.matchInfo?.brand,
                    accent: .orange,
                    onDropURL: { vm.setBrokenFile($0, lang: lang) },
                    onTapBrowse: {
                        vm.openPanel(title: l10n.step1OpenTitle, allowed: []) {
                            vm.setBrokenFile($0, lang: lang)
                        }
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
                        Text(l10n.zeroByteTitle)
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
                    Label(l10n.step2Header, systemImage: "checkmark.seal.fill")
                        .font(.system(size: 12, weight: .semibold))
                    Spacer()
                    if vm.isMatching {
                        ProgressView().scaleEffect(0.55)
                        Text(l10n.matchingFolder).font(.system(size: 11)).foregroundColor(.secondary)
                    } else if let best = vm.matchInfo?.candidates.first, best.path == vm.refURL?.path {
                        Text(l10n.autoMatchedBadge(Formatters.percent(best.score)))
                            .font(.system(size: 10, weight: .semibold))
                            .padding(.horizontal, 7).padding(.vertical, 2)
                            .background(Color.green.opacity(0.18))
                            .foregroundColor(.green)
                            .cornerRadius(6)
                    }
                }

                FileDropBox(
                    title: l10n.step2DropTitle,
                    subtitle: l10n.step2DropSubtitle,
                    replaceLabel: l10n.clickToReplace,
                    selectedURL: vm.refURL,
                    detail: vm.matchInfo?.candidates.first(where: { $0.path == vm.refURL?.path })?.codec,
                    badge: nil,
                    accent: .blue,
                    onDropURL: { vm.setReferenceFile($0) },
                    onTapBrowse: {
                        vm.openPanel(title: l10n.step2OpenTitle, allowed: [.mpeg4Movie, .quickTimeMovie]) {
                            vm.setReferenceFile($0)
                        }
                    }
                )

                if let cands = vm.matchInfo?.candidates, cands.count > 1 {
                    Menu(l10n.switchCandidates(cands.count)) {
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
                Text(l10n.safetyNotice)
                    .font(.system(size: 11))
                    .foregroundColor(.secondary)
            }

            // 扫描与预览主按钮
            HStack(spacing: 8) {
                Button(action: { vm.startInspectAndPreview(lang: lang) }) {
                    HStack {
                        Image(systemName: "play.rectangle.on.rectangle.fill")
                        Text(vm.isBusy && vm.busyMode == "inspect" ? l10n.scanButtonBusy : l10n.scanButtonIdle)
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
                    Button(l10n.cancelButton) { vm.cancelTask() }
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
                    Text(vm.progressMessage.isEmpty ? l10n.analyzingFallback : vm.progressMessage)
                        .font(.system(size: 13))
                        .foregroundColor(.white.opacity(0.85))
                }
            } else {
                VStack(spacing: 10) {
                    Image(systemName: "video.badge.waveform")
                        .font(.system(size: 40))
                        .foregroundColor(.white.opacity(0.28))
                    Text(l10n.emptyPreviewTitle)
                        .font(.system(size: 14, weight: .medium))
                        .foregroundColor(.white.opacity(0.65))
                    Text(l10n.emptyPreviewSubtitle)
                        .font(.system(size: 11))
                        .foregroundColor(.white.opacity(0.4))
                        .multilineTextAlignment(.center)
                }
                .padding()
            }

            if let res = vm.inspectResult {
                VStack {
                    HStack(spacing: 8) {
                        HStack(spacing: 6) {
                            Circle().fill(Color.green).frame(width: 7, height: 7)
                            Text(l10n.previewPill(res.previewDuration))
                                .font(.system(size: 11, weight: .medium))
                        }
                        .padding(.horizontal, 10).padding(.vertical, 5)
                        .background(.ultraThinMaterial)
                        .cornerRadius(20)

                        Spacer()

                        if vm.canSavePoster {
                            Button(action: { vm.downloadPosterImage(lang: lang) }) {
                                Label(l10n.savePosterShort, systemImage: "camera.fill")
                                    .font(.system(size: 11, weight: .medium))
                                    .padding(.horizontal, 9).padding(.vertical, 5)
                                    .background(.ultraThinMaterial)
                                    .cornerRadius(16)
                            }
                            .buttonStyle(.plain)
                            .help(l10n.savePosterHelp)
                        }

                        if vm.canDownloadPreview {
                            Button(action: { vm.downloadPreviewVideo(lang: lang) }) {
                                Label(l10n.downloadPreviewShort, systemImage: "arrow.down.circle.fill")
                                    .font(.system(size: 11, weight: .semibold))
                                    .padding(.horizontal, 10).padding(.vertical, 5)
                                    .background(Color.accentColor.opacity(0.88))
                                    .foregroundColor(.white)
                                    .cornerRadius(16)
                            }
                            .buttonStyle(.plain)
                            .help(l10n.downloadPreviewHelp)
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
                title: l10n.metricDuration,
                value: Formatters.duration(res.durationSeconds, lang: lang),
                icon: "clock.fill",
                tint: .blue
            )
            MetricTile(
                title: l10n.metricRatio,
                value: Formatters.percent(res.recoveredRatio),
                icon: "checkmark.circle.fill",
                tint: res.recoveredRatio >= 0.95 ? .green : .orange
            )
            MetricTile(
                title: l10n.metricGyro,
                value: res.hasRtmd ? l10n.metricGyroKept : l10n.metricGyroNone,
                icon: "gyroscope",
                tint: res.hasRtmd ? .purple : .secondary
            )
            MetricTile(
                title: l10n.metricEstSize,
                value: Formatters.bytes(res.estimatedOutputBytes),
                icon: "internaldrive.fill",
                tint: .teal
            )
        }
    }

    private func tracksCard(_ res: InspectResult) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Text(l10n.tracksHeader)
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
                    Text(l10n.trackPrefix(t.trackId, t.handlerDisplay(lang: lang)))
                        .font(.system(size: 12, weight: .medium))
                    Text(t.codec.uppercased())
                        .font(.system(size: 10, weight: .bold, design: .monospaced))
                        .padding(.horizontal, 6).padding(.vertical, 2)
                        .background(Color.primary.opacity(0.07))
                        .cornerRadius(4)
                    Spacer()
                    if let kf = t.keyframes {
                        Text(l10n.framesWithKeys(t.samples, kf))
                            .font(.system(size: 12))
                            .foregroundColor(.secondary)
                    } else {
                        Text(l10n.sampleCount(t.samples))
                            .font(.system(size: 12))
                            .foregroundColor(.secondary)
                    }
                    Text(Formatters.duration(t.seconds, lang: lang))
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
            StepHint(badge: l10n.stepBadge("1"), title: l10n.guide1Title, desc: l10n.guide1Desc)
            StepHint(badge: l10n.stepBadge("2"), title: l10n.guide2Title, desc: l10n.guide2Desc)
            StepHint(badge: l10n.stepBadge("3"), title: l10n.guide3Title, desc: l10n.guide3Desc)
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
        HStack(spacing: 14) {
            VStack(alignment: .leading, spacing: 4) {
                if vm.isBusy {
                    HStack {
                        Text(l10n.phaseLabel(vm.progressPhase))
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
                        Text(l10n.statusExportDone(
                            URL(fileURLWithPath: exp.output).lastPathComponent,
                            Formatters.bytes(exp.bytesWritten),
                            Formatters.duration(exp.durationSeconds, lang: lang)
                        ))
                        .font(.system(size: 12, weight: .medium))
                        .lineLimit(1)
                    }
                } else if let saved = vm.savedPreviewURL {
                    HStack(spacing: 8) {
                        Image(systemName: "checkmark.circle.fill").foregroundColor(.blue)
                        Text(l10n.statusPreviewSaved(saved.lastPathComponent))
                            .font(.system(size: 12, weight: .medium))
                            .lineLimit(1)
                        Button(l10n.revealInFinder) { vm.revealSavedPreviewInFinder() }
                            .buttonStyle(.link)
                            .font(.system(size: 12))
                    }
                } else if let res = vm.inspectResult {
                    Text(l10n.statusInspectReady(Formatters.duration(res.durationSeconds, lang: lang)))
                        .font(.system(size: 12))
                        .foregroundColor(.secondary)
                } else {
                    Text(l10n.statusReady)
                        .font(.system(size: 12))
                        .foregroundColor(.secondary)
                }
            }
            .frame(maxWidth: .infinity, alignment: .leading)

            if vm.exportResult != nil && !vm.isBusy {
                Button(l10n.revealInFinder) { vm.revealExportedInFinder() }
                    .buttonStyle(.bordered)
                Button(l10n.openExported) { vm.openExportedWithDefaultApp() }
                    .buttonStyle(.bordered)
            }

            Button(action: { vm.downloadPreviewVideo(lang: lang) }) {
                HStack(spacing: 5) {
                    Image(systemName: "arrow.down.to.line.compact")
                    Text(l10n.downloadPreviewBtn)
                        .fontWeight(.medium)
                }
                .padding(.horizontal, 10)
                .padding(.vertical, 6)
            }
            .buttonStyle(.bordered)
            .controlSize(.large)
            .disabled(!vm.canDownloadPreview)

            Button(action: { vm.startExport(lang: lang) }) {
                HStack(spacing: 6) {
                    Image(systemName: "square.and.arrow.down.fill")
                    Text(vm.isBusy && vm.busyMode == "export" ? l10n.exportBtnBusy : l10n.exportBtnIdle)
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
}

// MARK: - 复用子组件

struct LanguageSwitchPill: View {
    @Binding var selected: AppLanguage

    var body: some View {
        HStack(spacing: 2) {
            ForEach(AppLanguage.allCases) { item in
                let active = selected == item
                Button(action: { selected = item }) {
                    Text(item.shortLabel)
                        .font(.system(size: 11, weight: active ? .bold : .medium))
                        .foregroundColor(active ? .white : .secondary)
                        .padding(.horizontal, 8)
                        .padding(.vertical, 4)
                        .background(active ? Color.accentColor : Color.clear)
                        .cornerRadius(6)
                }
                .buttonStyle(.plain)
            }
        }
        .padding(2)
        .background(Color.primary.opacity(0.08))
        .cornerRadius(8)
        .help("切换界面语言 / Switch Language (⌘L)")
    }
}

struct FileDropBox: View {
    let title: String
    let subtitle: String
    let replaceLabel: String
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
                        Text(replaceLabel)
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
    let badge: String
    let title: String
    let desc: String

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(badge)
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
