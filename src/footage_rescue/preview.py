"""macOS 原生可播预览生成（支持中英文居中 20% 透明度水印：恢复预览 / RECOVERY PREVIEW）。"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .builder import build_output, slice_scan
from .i18n import norm_lang, tr
from .profile import ReferenceProfile
from .scanner import ProgressCallback, ScanResult

ASSETS_DIR = Path(__file__).resolve().parent / "assets"


@dataclass
class PreviewArtifact:
    video_path: str | None
    poster_path: str | None
    duration_seconds: float
    note: str = ""


def _watermark_path(lang: str) -> Path | None:
    if norm_lang(lang) == "en":
        en = ASSETS_DIR / "watermark_preview_en.png"
        if en.is_file():
            return en
    zh = ASSETS_DIR / "watermark_preview.png"
    return zh if zh.is_file() else None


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


def _run_transcode(ffmpeg: str, raw_slice: str, out_mp4: str, wm: Path | None, use_vt: bool) -> bool:
    vcodec = (
        ["-c:v", "h264_videotoolbox", "-b:v", "4M", "-allow_sw", "1"]
        if use_vt
        else ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "24"]
    )
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", raw_slice]
    if wm is not None:
        cmd += ["-i", str(wm)]
    cmd += _video_filter_with_watermark(wm is not None)
    cmd += [
        "-map", "0:a:0?",
        *vcodec,
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        out_mp4,
    ]
    r = subprocess.run(cmd, capture_output=True)
    return r.returncode == 0 and os.path.exists(out_mp4) and os.path.getsize(out_mp4) > 0


def _extract_poster(ffmpeg: str, raw_slice: str, poster_jpg: str, wm: Path | None) -> str | None:
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", raw_slice]
    if wm is not None:
        cmd += ["-i", str(wm)]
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
    lang: str = "zh",
) -> PreviewArtifact:
    d = Path(preview_dir)
    d.mkdir(parents=True, exist_ok=True)
    raw_slice = str(d / "raw_preview.mp4")
    proxy_mp4 = str(d / "preview_proxy.mp4")
    poster_jpg = str(d / "poster.jpg")
    wm = _watermark_path(lang)

    if progress_cb:
        progress_cb("preview", 0, 2, tr(lang, "preview_slice"))

    sliced = slice_scan(scan, max_seconds=max_seconds)
    rep = build_output(ref, sliced, raw_slice, lang=lang)

    ffmpeg = _find_ffmpeg()
    if ffmpeg is None:
        return PreviewArtifact(
            video_path=raw_slice,
            poster_path=None,
            duration_seconds=rep.duration_seconds,
            note=tr(lang, "preview_no_ffmpeg"),
        )

    if progress_cb:
        progress_cb("preview", 1, 2, tr(lang, "preview_transcode"))

    poster = _extract_poster(ffmpeg, raw_slice, poster_jpg, wm)

    # 优先苹果硬件编码，失败则回退软件 ultrafast
    ok = _run_transcode(ffmpeg, raw_slice, proxy_mp4, wm, use_vt=True)
    if not ok:
        ok = _run_transcode(ffmpeg, raw_slice, proxy_mp4, wm, use_vt=False)

    try:
        os.unlink(raw_slice)
    except OSError:
        pass

    if progress_cb:
        progress_cb("preview", 2, 2, tr(lang, "preview_ready"))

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
        note=tr(lang, "preview_fail"),
    )
