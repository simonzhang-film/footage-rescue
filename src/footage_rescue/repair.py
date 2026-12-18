"""修复流水线：
- inspect_and_preview：只读扫描 + 生成前 6 秒可播预览（不拷贝几十 GB 原片）
- repair：扫描 + 无损写出完整修复成片（带进度回调与取消支持）
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from .brands import detect_brand
from .builder import BuildReport, build_output
from .i18n import tr
from .preview import PreviewArtifact, generate_preview
from .profile import KIND_VIDEO, ReferenceProfile, load_reference
from .scanner import CancelCheck, ProgressCallback, Scanner, ScanResult


@dataclass
class RepairResult:
    reference: ReferenceProfile
    scan: ScanResult
    build: BuildReport
    brand: str | None
    tips: list[str]
    warnings: list[str]

    def summary(self) -> dict:
        return {
            "brand": self.brand,
            "output": self.build.output,
            "duration_seconds": round(self.build.duration_seconds, 3),
            "recovered_ratio": round(self.scan.recovered_ratio, 4),
            "stop_reason": self.scan.stop_reason,
            "bytes_written": self.build.bytes_written,
            "tracks": self.build.tracks,
            "warnings": self.warnings,
            "tips": self.tips,
        }


@dataclass
class InspectPreviewResult:
    reference: ReferenceProfile
    scan: ScanResult
    preview: PreviewArtifact | None
    brand: str | None
    tips: list[str]
    warnings: list[str]

    def summary(self) -> dict:
        tracks: list[dict] = []
        video_seconds = 0.0
        has_rtmd = False
        for tid in sorted(self.scan.tracks):
            rt = self.scan.tracks[tid]
            if rt.sample_count <= 0:
                continue
            tp = rt.profile
            delta = tp.sample_delta or 1
            sec = rt.sample_count * delta / tp.timescale
            if tp.kind == KIND_VIDEO:
                video_seconds = sec
            if tp.codec_fourcc == "rtmd":
                has_rtmd = True
            tracks.append({
                "track_id": tp.track_id,
                "handler": tp.handler,
                "codec": tp.codec_fourcc,
                "samples": rt.sample_count,
                "keyframes": len(rt.key_samples) if tp.kind == KIND_VIDEO else None,
                "seconds": round(sec, 3),
            })

        data_bytes = max(0, self.scan.stopped_at - self.scan.mdat_start)
        return {
            "broken": self.scan.source,
            "reference": self.reference.path,
            "brand": self.brand,
            "duration_seconds": round(video_seconds, 3),
            "recovered_ratio": round(self.scan.recovered_ratio, 4),
            "stop_reason": self.scan.stop_reason,
            "estimated_output_bytes": data_bytes + 2 * 1024 * 1024,
            "has_rtmd": has_rtmd,
            "tracks": tracks,
            "preview_video": self.preview.video_path if self.preview else None,
            "poster_image": self.preview.poster_path if self.preview else None,
            "preview_duration": round(self.preview.duration_seconds, 3) if self.preview else 0.0,
            "preview_note": self.preview.note if self.preview else "",
            "warnings": self.warnings,
            "tips": self.tips,
        }


def default_output_path(broken: str, ref: str) -> str:
    stem, _ = os.path.splitext(broken)
    ext = os.path.splitext(ref)[1] or ".mp4"
    return f"{stem}.repaired{ext}"


def _check_broken_nonzero(broken: str, lang: str = "zh") -> None:
    if not os.path.exists(broken):
        raise FileNotFoundError(f"File not found: {broken}" if lang == "en" else f"找不到损坏文件：{broken}")
    if os.path.getsize(broken) == 0:
        raise ValueError(tr(lang, "err_zero_byte"))


def _is_prealloc_stop(stop_reason: str) -> bool:
    return ("预分配空区" in stop_reason) or ("pre-allocated zero" in stop_reason)


def inspect_and_preview(
    broken: str,
    reference: str,
    preview_dir: str | None = None,
    *,
    max_preview_seconds: float = 6.0,
    progress_cb: ProgressCallback | None = None,
    cancel_check: CancelCheck | None = None,
    lang: str = "zh",
) -> InspectPreviewResult:
    _check_broken_nonzero(broken, lang=lang)
    if progress_cb:
        progress_cb("analyzing", 0, 1, tr(lang, "analyzing_ref"))
    ref = load_reference(reference)
    brand = detect_brand(broken, ref)
    scanner = Scanner(ref)
    warnings = [
        tr(lang, "warn_unsupported", tid=t.track_id, codec=t.codec_fourcc,
           reason=tr(lang, "reason_varlen"))
        for t in scanner.unsupported
    ]
    scan = scanner.scan(broken, progress_cb=progress_cb, cancel_check=cancel_check, lang=lang)
    if scan.recovered_ratio < 0.95 and not _is_prealloc_stop(scan.stop_reason):
        warnings.append(tr(lang, "warn_partial", ratio=f"{scan.recovered_ratio:.1%}", reason=scan.stop_reason))

    vid_rt = next((rt for rt in scan.tracks.values() if rt.profile.kind == KIND_VIDEO), None)
    if vid_rt is None or vid_rt.sample_count == 0:
        raise ValueError(tr(lang, "err_no_video"))

    preview: PreviewArtifact | None = None
    if preview_dir:
        preview = generate_preview(
            ref, scan, preview_dir, max_seconds=max_preview_seconds,
            progress_cb=progress_cb, lang=lang,
        )
    return InspectPreviewResult(
        ref, scan, preview,
        brand.display_name(lang) if brand else None,
        brand.tips(lang) if brand else [],
        warnings,
    )


def repair(
    broken: str,
    reference: str,
    output: str | None = None,
    *,
    progress_cb: ProgressCallback | None = None,
    cancel_check: CancelCheck | None = None,
    lang: str = "zh",
) -> RepairResult:
    _check_broken_nonzero(broken, lang=lang)
    if os.path.abspath(broken) == os.path.abspath(output or ""):
        raise ValueError(tr(lang, "err_same_path"))
    if progress_cb:
        progress_cb("analyzing", 0, 1, tr(lang, "analyzing_ref"))
    ref = load_reference(reference)
    brand = detect_brand(broken, ref)
    scanner = Scanner(ref)
    warnings = [
        tr(lang, "warn_unsupported", tid=t.track_id, codec=t.codec_fourcc,
           reason=tr(lang, "reason_varlen"))
        for t in scanner.unsupported
    ]
    scan = scanner.scan(broken, progress_cb=progress_cb, cancel_check=cancel_check, lang=lang)
    out = output or default_output_path(broken, reference)
    build = build_output(ref, scan, out, progress_cb=progress_cb, cancel_check=cancel_check, lang=lang)
    if scan.recovered_ratio < 0.95 and not _is_prealloc_stop(scan.stop_reason):
        warnings.append(tr(lang, "warn_partial", ratio=f"{scan.recovered_ratio:.1%}", reason=scan.stop_reason))
    return RepairResult(ref, scan, build, brand.display_name(lang) if brand else None,
                        brand.tips(lang) if brand else [], warnings)
