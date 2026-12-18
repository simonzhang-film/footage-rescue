"""macOS 原生可播预览生成（带居中 20% 透明度“恢复预览”水印）。

背景：macOS AVFoundation / QuickTime 无法原生硬件解码索尼 10-bit 4:2:2 XAVC（avc1/hvc1）。
因此预览阶段采用两步：
1. 用 slice_scan + build_output 在百毫秒内无损切出前 6 秒原始片（不拷贝整段几十 GB）；
2. 用 ffmpeg 将这 6 秒极速转码为 960px 宽的 8-bit H.264 + AAC 代理预览片（优先使用苹果
   h264_videotoolbox 硬件编码），并在画面正中央叠加 20% 透明度的“恢复预览”中文水印，
   同时输出带水印的首帧缩略图。
（正式导出完整成片时完全不重编码、不加水印，100% 保持原片 10-bit 4:2:2 与 rtmd 陀螺仪。）
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .builder import build_output, slice_scan
from .profile import ReferenceProfile
from .scanner import ProgressCallback, ScanResult

WATERMARK_PATH = Path(__file__).resolve().parent / "assets" / "watermark_preview.png"


@dataclass
class PreviewArtifact:
    video_path: str | None
    poster_path: str | None
    duration_seconds: float
    note: str = ""


def _find_ffmpeg() -> str | None:
    for candidate in (
        shutil.which("ffmpeg"),
        "/opt/homebrew/bin/ffmpeg",
        "/usr/local/bin/ffmpeg",
        "/usr/bin/ffmpeg",
    ):
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def _video_filter_with_watermark(has_watermark: bool) -> list[str]:
    if has_watermark:
        # 严格保持水印 1280:340 原始宽高比，按画面宽度 58% 居中叠加（略大、不拉伸）
        fc = (
            "[0:v]scale=min(960\\,iw):-2[base];"
            "[1:v][base]scale2ref=w=main_w*0.58:h=ow*340/1280[wm][ref];"
            "[ref][wm]overlay=(W-w)/2:(H-h)/2,format=yuv420p[vout]"
        )
        return ["-filter_complex", fc, "-map", "[vout]"]
    return ["-map", "0:v:0", "-vf", "scale=min(960\\,iw):-2,format=yuv420p"]


def _run_transcode(ffmpeg: str, raw_slice: str, out_mp4: str, use_vt: bool) -> bool:
    vcodec = (
        ["-c:v", "h264_videotoolbox", "-b:v", "4M", "-allow_sw", "1"]
        if use_vt
        else ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "24"]
    )
    has_wm = WATERMARK_PATH.is_file()
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", raw_slice]
    if has_wm:
        cmd += ["-i", str(WATERMARK_PATH)]
    cmd += _video_filter_with_watermark(has_wm)
    cmd += [
        "-map", "0:a:0?",
        *vcodec,
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        out_mp4,
    ]
    r = subprocess.run(cmd, capture_output=True)
    return r.returncode == 0 and os.path.exists(out_mp4) and os.path.getsize(out_mp4) > 0


def _extract_poster(ffmpeg: str, raw_slice: str, poster_jpg: str) -> str | None:
    has_wm = WATERMARK_PATH.is_file()
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", raw_slice]
    if has_wm:
        cmd += ["-i", str(WATERMARK_PATH)]
        fc = (
            "[0:v]scale=min(960\\,iw):-2[base];"
            "[1:v][base]scale2ref=w=main_w*0.58:h=ow*340/1280[wm][ref];"
            "[ref][wm]overlay=(W-w)/2:(H-h)/2[vout]"
        )
        cmd += ["-filter_complex", fc, "-map", "[vout]"]
    else:
        cmd += ["-vf", "scale=min(960\\,iw):-2"]
    cmd += ["-frames:v", "1", "-q:v", "3", poster_jpg]
    subprocess.run(cmd, capture_output=True)
    return poster_jpg if os.path.exists(poster_jpg) and os.path.getsize(poster_jpg) > 0 else None


def generate_preview(
    ref: ReferenceProfile,
    scan: ScanResult,
    preview_dir: str,
    *,
    max_seconds: float = 6.0,
    progress_cb: ProgressCallback | None = None,
) -> PreviewArtifact:
    d = Path(preview_dir)
    d.mkdir(parents=True, exist_ok=True)
    raw_slice = str(d / "raw_preview.mp4")
    proxy_mp4 = str(d / "preview_proxy.mp4")
    poster_jpg = str(d / "poster.jpg")

    if progress_cb:
        progress_cb("preview", 0, 2, "正在切出前 6 秒无损预览片…")

    sliced = slice_scan(scan, max_seconds=max_seconds)
    rep = build_output(ref, sliced, raw_slice)

    ffmpeg = _find_ffmpeg()
    if ffmpeg is None:
        return PreviewArtifact(
            video_path=raw_slice,
            poster_path=None,
            duration_seconds=rep.duration_seconds,
            note="未找到 ffmpeg，已直接输出原始预览片（10-bit 4:2:2 在系统原生播放器中可能无法显示画面）。",
        )

    if progress_cb:
        progress_cb("preview", 1, 2, "正在生成带“恢复预览”水印的可播预览…")

    poster = _extract_poster(ffmpeg, raw_slice, poster_jpg)

    # 优先苹果硬件编码，失败则回退软件 ultrafast
    ok = _run_transcode(ffmpeg, raw_slice, proxy_mp4, use_vt=True)
    if not ok:
        ok = _run_transcode(ffmpeg, raw_slice, proxy_mp4, use_vt=False)

    try:
        os.unlink(raw_slice)
    except OSError:
        pass

    if progress_cb:
        progress_cb("preview", 2, 2, "预览已就绪")

    if ok:
        return PreviewArtifact(
            video_path=proxy_mp4,
            poster_path=poster,
            duration_seconds=rep.duration_seconds,
        )
    return PreviewArtifact(
        video_path=None,
        poster_path=poster,
        duration_seconds=rep.duration_seconds,
        note="代理预览转码失败，仍可直接导出完整无损成片。",
    )
