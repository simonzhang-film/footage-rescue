import Foundation

// MARK: - 引擎 JSON 数据模型（与 Python / 未来 Rust 内核统一协议）

struct MatchCandidate: Codable, Identifiable, Equatable {
    var id: String { path }
    let path: String
    let name: String
    let codec: String
    let score: Double
    let framesProbed: Int
    let timeDiffSeconds: Double

    enum CodingKeys: String, CodingKey {
        case path, name, codec, score
        case framesProbed = "frames_probed"
        case timeDiffSeconds = "time_diff_seconds"
    }
}

struct AutoMatchResult: Codable {
    let broken: String
    let sizeBytes: Int64
    let isZeroByte: Bool
    let brand: String?
    let bestRef: String?
    let candidates: [MatchCandidate]
    let notice: String

    enum CodingKeys: String, CodingKey {
        case broken, brand, candidates, notice
        case sizeBytes = "size_bytes"
        case isZeroByte = "is_zero_byte"
        case bestRef = "best_ref"
    }
}

struct TrackInfo: Codable, Identifiable {
    var id: Int { trackId }
    let trackId: Int
    let handler: String
    let codec: String
    let samples: Int
    let keyframes: Int?
    let seconds: Double
    let timing: String?

    enum CodingKeys: String, CodingKey {
        case handler, codec, samples, keyframes, seconds, timing
        case trackId = "track_id"
    }

    func handlerDisplay(lang: AppLanguage) -> String {
        if lang == .en {
            switch handler {
            case "vide": return "Video"
            case "soun": return "Audio"
            case "meta": return "Metadata"
            default: return handler
            }
        }
        switch handler {
        case "vide": return "视频"
        case "soun": return "音频"
        case "meta": return "元数据"
        default: return handler
        }
    }

    var iconName: String {
        switch handler {
        case "vide": return "film"
        case "soun": return "waveform"
        case "meta": return "gyroscope"
        default: return "doc"
        }
    }
}

struct InspectResult: Codable {
    let broken: String
    let reference: String
    let brand: String?
    let durationSeconds: Double
    let recoveredRatio: Double
    let stopReason: String
    let estimatedOutputBytes: Int64
    let hasRtmd: Bool
    let tracks: [TrackInfo]
    let previewVideo: String?
    let posterImage: String?
    let previewDuration: Double
    let previewNote: String
    let warnings: [String]
    let tips: [String]

    enum CodingKeys: String, CodingKey {
        case broken, reference, brand, tracks, warnings, tips
        case durationSeconds = "duration_seconds"
        case recoveredRatio = "recovered_ratio"
        case stopReason = "stop_reason"
        case estimatedOutputBytes = "estimated_output_bytes"
        case hasRtmd = "has_rtmd"
        case previewVideo = "preview_video"
        case posterImage = "poster_image"
        case previewDuration = "preview_duration"
        case previewNote = "preview_note"
    }
}

struct ExportResult: Codable {
    let brand: String?
    let output: String
    let durationSeconds: Double
    let recoveredRatio: Double
    let stopReason: String
    let bytesWritten: Int64
    let tracks: [TrackInfo]
    let warnings: [String]
    let tips: [String]

    enum CodingKeys: String, CodingKey {
        case brand, output, tracks, warnings, tips
        case durationSeconds = "duration_seconds"
        case recoveredRatio = "recovered_ratio"
        case stopReason = "stop_reason"
        case bytesWritten = "bytes_written"
    }
}

struct ProgressPayload: Codable {
    let event: String
    let phase: String?
    let done: Int64?
    let total: Int64?
    let percent: Double?
    let message: String?
}

struct InspectDonePayload: Codable {
    let event: String
    let result: InspectResult
}

struct ExportDonePayload: Codable {
    let event: String
    let result: ExportResult
}

// MARK: - 格式化工具

enum Formatters {
    static func bytes(_ count: Int64) -> String {
        let f = ByteCountFormatter()
        f.allowedUnits = [.useKB, .useMB, .useGB]
        f.countStyle = .file
        return f.string(fromByteCount: count)
    }

    static func duration(_ sec: Double, lang: AppLanguage = .zh) -> String {
        if lang == .en {
            if sec < 60 {
                return String(format: "%.2f s", sec)
            }
            let m = Int(sec) / 60
            let s = sec - Double(m * 60)
            return String(format: "%dm %04.1fs", m, s)
        }
        if sec < 60 {
            return String(format: "%.2f 秒", sec)
        }
        let m = Int(sec) / 60
        let s = sec - Double(m * 60)
        return String(format: "%d 分 %04.1f 秒", m, s)
    }

    static func percent(_ ratio: Double) -> String {
        String(format: "%.1f%%", min(max(ratio, 0), 1) * 100)
    }
}
