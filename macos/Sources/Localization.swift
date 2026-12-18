import Foundation

/// 应用显示语言（持久化于 UserDefaults，支持实时热切换）
enum AppLanguage: String, CaseIterable, Identifiable {
    case zh = "zh"
    case en = "en"

    var id: String { rawValue }

    var shortLabel: String {
        switch self {
        case .zh: return "中"
        case .en: return "EN"
        }
    }

    var displayName: String {
        switch self {
        case .zh: return "简体中文"
        case .en: return "English"
        }
    }

    var toggled: AppLanguage {
        self == .zh ? .en : .zh
    }
}

/// 界面双语文案表
struct L10n {
    let lang: AppLanguage

    var isEN: Bool { lang == .en }

    var windowTitle: String {
        isEN ? "Footage Rescue · Lossless Camera Recovery" : "Footage Rescue · 断电素材急救"
    }
    var appSubtitle: String {
        isEN ? "Lossless Power-Loss Recovery · Local" : "相机断电素材无损急救 · 本地引擎"
    }

    // 左侧步骤
    var step1Header: String {
        isEN ? "1. Corrupted File (.RSV / .MDT / .MP4)" : "1. 损坏文件（.RSV / .MDT / .MP4）"
    }
    var step1DropTitle: String {
        isEN ? "Drop corrupted video file here" : "拖入断电损坏的视频文件"
    }
    var step1DropSubtitle: String {
        isEN ? "Supports Sony .RSV · DJI .MP4 · Panasonic .MDT" : "支持 Sony .RSV · DJI .MP4 · Panasonic .MDT"
    }
    var step1OpenTitle: String {
        isEN ? "Select Corrupted Footage File" : "选择损坏的素材文件"
    }
    var zeroByteTitle: String {
        isEN ? "0-Byte Empty File Detected" : "检测到 0 字节空文件"
    }

    var step2Header: String {
        isEN ? "2. Matching Reference Clip" : "2. 同参数参考样本"
    }
    var matchingFolder: String {
        isEN ? "Matching folder…" : "匹配同目录…"
    }
    func autoMatchedBadge(_ pct: String) -> String {
        isEN ? "Auto-matched \(pct)" : "自动匹配 \(pct)"
    }
    var step2DropTitle: String {
        isEN ? "Drop healthy clip from same camera" : "拖入同机身同参数正常样片"
    }
    var step2DropSubtitle: String {
        isEN ? "Auto-matched from same folder when available" : "选中损坏文件后会自动匹配同目录样片"
    }
    var step2OpenTitle: String {
        isEN ? "Select Healthy Reference Clip" : "选择正常参考样片"
    }
    func switchCandidates(_ count: Int) -> String {
        isEN ? "Switch reference candidate (\(count))" : "切换同目录其他候选样本 (\(count))"
    }
    var clickToReplace: String {
        isEN ? "Change" : "点击更换"
    }

    var safetyNotice: String {
        isEN ? "100% local read-only scan · original card untouched" : "全程本地只读扫描，绝不修改原卡或原文件"
    }
    var scanButtonIdle: String {
        isEN ? "Scan & Generate Preview" : "扫描并生成免费预览"
    }
    var scanButtonBusy: String {
        isEN ? "Scanning & Rendering Preview…" : "正在扫描并生成预览…"
    }
    var cancelButton: String {
        isEN ? "Cancel" : "取消"
    }

    // 预览监视器
    var emptyPreviewTitle: String {
        isEN ? "Drop a corrupted clip and click “Scan & Generate Preview”" : "拖入损坏素材后点击“扫描并生成免费预览”"
    }
    var emptyPreviewSubtitle: String {
        isEN ? "Generates a 6s watermarked preview · Full export stays 10-bit 4:2:2 lossless" : "自动生成前 6 秒原生可播预览画面与声音 · 正式导出保持原片 10-bit 4:2:2 无重编码"
    }
    var analyzingFallback: String {
        isEN ? "Analyzing footage…" : "正在分析素材…"
    }
    func previewPill(_ seconds: Double) -> String {
        let s = String(format: "%.1f", seconds)
        return isEN ? "First \(s)s watermarked preview · Full export is clean & lossless" : "前 \(s) 秒带水印预览 · 正式导出无水印零重编码"
    }
    var savePosterShort: String {
        isEN ? "Snapshot" : "存截图"
    }
    var savePosterHelp: String {
        isEN ? "Save watermarked preview snapshot" : "保存带“恢复预览”水印的高清截图"
    }
    var downloadPreviewShort: String {
        isEN ? "Save Preview" : "下载预览视频"
    }
    var downloadPreviewHelp: String {
        isEN ? "Save 20% watermarked preview MP4 to verify footage before delivery" : "导出带居中 20% 透明度“恢复预览”水印的 MP4 预览片段发给客户验货"
    }

    // 指标卡片
    var metricDuration: String { isEN ? "Recoverable Duration" : "可恢复时长" }
    var metricRatio: String { isEN ? "Data Recognition" : "数据识别率" }
    var metricGyro: String { isEN ? "Gyro Metadata" : "陀螺仪元数据" }
    var metricGyroKept: String { isEN ? "rtmd Preserved" : "rtmd 无损保留" }
    var metricGyroNone: String { isEN ? "No Metadata Track" : "无元数据轨" }
    var metricEstSize: String { isEN ? "Estimated Output" : "预计成片体积" }

    // 轨道明细
    var tracksHeader: String { isEN ? "Recovered Tracks" : "已识别轨道明细" }
    func trackPrefix(_ id: Int, _ kind: String) -> String {
        isEN ? "Track \(id) · \(kind)" : "轨道 \(id) · \(kind)"
    }
    func framesWithKeys(_ frames: Int, _ keys: Int) -> String {
        isEN ? "\(frames) frames (\(keys) keyframes)" : "\(frames) 帧（\(keys) 关键帧）"
    }
    func sampleCount(_ samples: Int) -> String {
        isEN ? "\(samples) samples" : "\(samples) 样本"
    }

    // 引导三步卡片
    func stepBadge(_ num: String) -> String {
        isEN ? "STEP \(num)" : "步骤 \(num)"
    }
    var guide1Title: String { isEN ? "Drop Corrupted Clip" : "拖入损坏素材" }
    var guide1Desc: String { isEN ? "Supports Sony .RSV, Panasonic .MDT, truncated DJI .MP4" : "支持索尼 .RSV、松下 .MDT、大疆截断 .MP4" }
    var guide2Title: String { isEN ? "Auto-Match Reference" : "自动匹配参考片" }
    var guide2Desc: String { isEN ? "Verifies codec & chunk interleaving automatically" : "同目录自动验证编码与块交织，无需猜参数" }
    var guide3Title: String { isEN ? "Preview Then Export" : "确认预览再导出" }
    var guide3Desc: String { isEN ? "Zero re-encoding keeps 10-bit 4:2:2 & rtmd gyro intact" : "零重编码保住 10-bit 4:2:2 与 rtmd 陀螺仪" }

    // 底部导出栏
    var statusReady: String { isEN ? "Ready · Drop a corrupted clip to start" : "就绪 · 等待导入素材" }
    func statusInspectReady(_ durationText: String) -> String {
        isEN
            ? "Save the watermarked preview to review, or export the full \(durationText) lossless clip"
            : "可先下载带“恢复预览”水印片段发给客户验货，确认后再导出完整 \(durationText) 无损原片"
    }
    func statusPreviewSaved(_ name: String) -> String {
        isEN ? "Preview saved: \(name)" : "带水印预览已保存：\(name)"
    }
    func statusExportDone(_ name: String, _ bytes: String, _ duration: String) -> String {
        isEN
            ? "Lossless export complete: \(name) (\(bytes) · \(duration))"
            : "无损导出完成：\(name)（\(bytes) · \(duration)）"
    }
    var revealInFinder: String { isEN ? "Show in Finder" : "在访达中显示" }
    var openExported: String { isEN ? "Open Clip" : "播放成片" }
    var downloadPreviewBtn: String { isEN ? "Save Preview…" : "下载预览…" }
    var exportBtnIdle: String { isEN ? "Export Full Lossless…" : "导出完整无损成片…" }
    var exportBtnBusy: String { isEN ? "Exporting Lossless…" : "正在无损导出…" }

    // 弹窗标题与默认文件名
    var savePreviewPanelTitle: String { isEN ? "Save Watermarked Preview Video" : "下载带水印预览视频" }
    var savePreviewPanelPrompt: String { isEN ? "Save Preview" : "保存预览视频" }
    func previewVideoFilename(_ stem: String) -> String {
        isEN ? "\(stem)_preview.mp4" : "\(stem)_恢复预览.mp4"
    }
    var savePosterPanelTitle: String { isEN ? "Save Watermarked Snapshot" : "保存带水印预览截图" }
    var savePosterPanelPrompt: String { isEN ? "Save Snapshot" : "保存截图" }
    func posterFilename(_ stem: String) -> String {
        isEN ? "\(stem)_preview.jpg" : "\(stem)_恢复预览截图.jpg"
    }
    var exportPanelTitle: String { isEN ? "Export Lossless Repaired Footage" : "导出无损修复成片" }
    var exportPanelPrompt: String { isEN ? "Export Lossless" : "开始无损导出" }
    var initMessage: String { isEN ? "Initializing…" : "正在初始化…" }
    var prepareExportMessage: String { isEN ? "Preparing lossless export…" : "准备无损导出…" }
    func savePreviewError(_ detail: String) -> String {
        isEN ? "Failed to save preview video: \(detail)" : "保存预览视频失败：\(detail)"
    }
    func savePosterError(_ detail: String) -> String {
        isEN ? "Failed to save snapshot: \(detail)" : "保存预览截图失败：\(detail)"
    }

    func phaseLabel(_ phase: String) -> String {
        if isEN {
            switch phase {
            case "analyzing": return "Analyzing"
            case "scanning": return "Scanning"
            case "preview": return "Preview"
            case "building": return "Rebuilding"
            case "writing": return "Writing"
            default: return "Working"
            }
        }
        switch phase {
        case "analyzing": return "解析样本"
        case "scanning": return "扫描码流"
        case "preview": return "生成预览"
        case "building": return "重建索引"
        case "writing": return "流式写盘"
        default: return "处理中"
        }
    }

    // 菜单栏
    var menuLanguageSection: String { isEN ? "Language" : "语言 / Language" }
    var menuToggleLanguage: String { isEN ? "Switch to 中文" : "Switch to English" }
}
