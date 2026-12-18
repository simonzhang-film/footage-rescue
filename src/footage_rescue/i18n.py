"""双语消息表（中文 zh / 英文 en），供内核与 macOS 客户端共用。"""

from __future__ import annotations

_EN: dict[str, str] = {
    "analyzing_ref": "Analyzing reference clip structure…",
    "scanning_start": "Scanning bitstream…",
    "scanning_frames": "Detected {n} video frames…",
    "scanning_done": "Scan complete: {n} frames",
    "mdat_empty": "mdat payload is empty",
    "stop_eof": "Reached end of file",
    "stop_tail_frame": "Reached end of file (incomplete trailing frame discarded)",
    "stop_tail_data": "Reached end of file (incomplete trailing data discarded)",
    "stop_prealloc": "Reached pre-allocated zero padding (all valid footage recovered)",
    "stop_unknown_no_fixed": "Unrecognized data (not a video frame and no fixed-size track in reference)",
    "stop_offset": "Unable to parse data beyond offset {pos}",
    "building_index": "Computing B-frame timing and rebuilding moov index…",
    "writing_start": "Streaming lossless output…",
    "writing_progress": "Written {mb:.0f} / {tot_mb:.0f} MB…",
    "writing_done": "Export complete",
    "preview_slice": "Slicing first 6s lossless preview…",
    "preview_transcode": "Rendering watermarked native preview…",
    "preview_ready": "Preview ready",
    "preview_no_ffmpeg": "ffmpeg not found; wrote raw preview slice (10-bit 4:2:2 may not decode in QuickTime).",
    "preview_fail": "Proxy preview transcode failed; you can still export the full lossless clip.",
    "err_zero_byte": (
        "This damaged file is 0 bytes and contains no readable footage. "
        "Keep the original SD card untouched and do not format it; raw card sector carving is required."
    ),
    "notice_zero_byte": (
        "This is a 0-byte empty file: the camera lost power before flushing the exFAT directory FileSize "
        "(common on Sony 3rd-gen bodies like A7R3/A7M3, or very short recordings on 4th-gen bodies). "
        "A copied 0-byte file contains no video data. Stop using the original card immediately, do not format it, "
        "and recover from the card's raw sectors via deep carving."
    ),
    "notice_no_match": "No matching reference clip was auto-detected in this folder. Please select a healthy clip shot on the same camera with identical settings.",
    "err_no_video": "No valid video frames were detected. Verify that the reference clip matches the damaged file's camera and codec settings.",
    "err_same_path": "Output path cannot overwrite the damaged input file.",
    "err_disk_space": "Insufficient disk space: requires ~{need:.2f} GB, only {free:.2f} GB available.",
    "err_cancelled_scan": "Scan cancelled",
    "err_cancelled_export": "Export cancelled",
    "warn_partial": "Only {ratio} of payload was recognized: {reason}",
    "warn_unsupported": "Track {tid} ({codec}): {reason}",
    "reason_varlen": "Variable-size samples (e.g. AAC audio) are not yet supported for block recovery",
}

_ZH: dict[str, str] = {
    "analyzing_ref": "正在解析参考样本结构…",
    "scanning_start": "正在扫描码流…",
    "scanning_frames": "已识别 {n} 帧视频…",
    "scanning_done": "扫描完成，共 {n} 帧",
    "mdat_empty": "mdat 为空",
    "stop_eof": "到达文件末尾",
    "stop_tail_frame": "到达文件末尾（尾部不完整帧已丢弃）",
    "stop_tail_data": "到达文件末尾（尾部不完整数据已丢弃）",
    "stop_prealloc": "到达预分配空区（有效数据已全部恢复）",
    "stop_unknown_no_fixed": "遇到无法识别的数据（非视频帧，且参考样本中没有定长轨）",
    "stop_offset": "在偏移 {pos} 处无法继续识别数据",
    "building_index": "正在计算 B 帧时序并重建索引…",
    "writing_start": "正在流式写出无损成片…",
    "writing_progress": "已写入 {mb:.0f} / {tot_mb:.0f} MB…",
    "writing_done": "导出完成",
    "preview_slice": "正在切出前 6 秒无损预览片…",
    "preview_transcode": "正在生成带“恢复预览”水印的可播预览…",
    "preview_ready": "预览已就绪",
    "preview_no_ffmpeg": "未找到 ffmpeg，已直接输出原始预览片（10-bit 4:2:2 在系统原生播放器中可能无法显示画面）。",
    "preview_fail": "代理预览转码失败，仍可直接导出完整无损成片。",
    "err_zero_byte": (
        "该损坏文件大小为 0 字节，不含可读取的视频数据。"
        "请保留原存储卡勿格式化，后续需通过底层原卡扇区扫描（Carving）恢复。"
    ),
    "notice_zero_byte": (
        "这是一个 0 字节空文件：相机断电前尚未把 exFAT 目录项的文件大小刷盘"
        "（常见于索尼三代机如 A7R3/A7M3，或四代机录制极短时间断电）。"
        "直接从电脑拷贝出的 0 字节文件不含任何画面数据；请立刻停止使用原存储卡、"
        "不要格式化，后续需要通过专业底层扇区扫描（Carving）从原卡恢复。"
    ),
    "notice_no_match": "同目录未自动匹配到参数一致的参考样本，请手动选择一段同机身同参数拍摄的正常视频。",
    "err_no_video": "未能从损坏文件中识别出任何有效视频帧，请确认参考样本与损坏文件是否同机身同参数。",
    "err_same_path": "输出路径不能与损坏文件相同（本工具从不覆盖原文件）",
    "err_disk_space": "目标磁盘空间不足：需要约 {need:.2f} GB，当前仅剩 {free:.2f} GB",
    "err_cancelled_scan": "已取消扫描",
    "err_cancelled_export": "已取消导出",
    "warn_partial": "仅识别了 {ratio} 的数据区：{reason}",
    "warn_unsupported": "轨道 {tid}（{codec}）：{reason}",
    "reason_varlen": "变长样本（如 AAC 音频）暂不支持按块恢复",
}


def norm_lang(lang: str | None) -> str:
    return "en" if (lang or "").lower().startswith("en") else "zh"


def tr(lang: str, key: str, **kwargs) -> str:
    table = _EN if norm_lang(lang) == "en" else _ZH
    tpl = table[key]
    return tpl.format(**kwargs) if kwargs else tpl
