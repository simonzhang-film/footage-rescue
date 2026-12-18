"""自动诊断损坏文件与同目录参考样本匹配。

解决真实摄影师工作流中的两个高频痛点：
1. 拖入 0 字节损坏文件（如索尼 A7R3 断电 .MP4 或短录 A7S3 0B .RSV）时立即识别并给出保卡提示；
2. 自动扫描同目录下的正常 .MP4/.MOV 文件，按修改时间相邻优先，通过试探扫描前 32 MB
   验证“哪一段参考样片的参数与损坏文件真正匹配”，省去手动找样片的麻烦。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .brands import detect_brand
from .profile import load_reference
from .scanner import Scanner

REF_EXTS = {".mp4", ".mov", ".m4v"}
PROBE_BYTES = 36 * 1024 * 1024  # 足以覆盖高码率 4K50 All-Intra 的前 1 个完整块


@dataclass
class MatchCandidate:
    path: str
    name: str
    codec: str
    score: float
    frames_probed: int
    time_diff_seconds: float

    def to_dict(self) -> dict:
        return {
            "path": self.path,
            "name": self.name,
            "codec": self.codec,
            "score": round(self.score, 4),
            "frames_probed": self.frames_probed,
            "time_diff_seconds": round(self.time_diff_seconds, 1),
        }


def auto_match(broken_path: str, search_dir: str | None = None) -> dict:
    p = Path(broken_path)
    if not p.exists():
        raise FileNotFoundError(f"找不到文件：{broken_path}")

    size = p.stat().st_size
    brand = detect_brand(broken_path, None)
    result: dict = {
        "broken": str(p),
        "size_bytes": size,
        "is_zero_byte": size == 0,
        "brand": brand.name if brand else None,
        "best_ref": None,
        "candidates": [],
        "notice": "",
    }

    if size == 0:
        result["notice"] = (
            "这是一个 0 字节空文件：相机断电前尚未把 exFAT 目录项的文件大小刷盘"
            "（常见于索尼三代机如 A7R3/A7M3，或四代机录制极短时间断电）。"
            "直接从电脑拷贝出的 0 字节文件不含任何画面数据；请立刻停止使用原存储卡、"
            "不要格式化，后续需要通过专业底层扇区扫描（Carving）从原卡恢复。"
        )
        return result

    folder = Path(search_dir) if search_dir else p.parent
    if not folder.is_dir():
        return result

    broken_abs = os.path.abspath(broken_path)
    broken_mtime = p.stat().st_mtime

    raw_files: list[tuple[float, Path]] = []
    for entry in folder.iterdir():
        if not entry.is_file():
            continue
        if entry.name.startswith(".") or ".repaired." in entry.name.lower():
            continue
        if entry.suffix.lower() not in REF_EXTS:
            continue
        if os.path.abspath(str(entry)) == broken_abs:
            continue
        try:
            st = entry.stat()
            if st.st_size < 64 * 1024:
                continue
            raw_files.append((abs(st.st_mtime - broken_mtime), entry))
        except OSError:
            continue

    # 优先检验修改时间最接近的前 8 个正常视频，避免目录里有上百条素材时耗时过长
    raw_files.sort(key=lambda x: x[0])
    candidates: list[MatchCandidate] = []
    for dt, cand in raw_files[:8]:
        try:
            ref = load_reference(str(cand))
            if ref.video is None:
                continue
            sc = Scanner(ref)
            probe = sc.scan(str(p), max_bytes=PROBE_BYTES)
            vt = probe.tracks[ref.video.track_id]
            frames = vt.sample_count
            if frames <= 0:
                continue
            # 综合识别率与识别帧数打分：完整匹配前 36MB 时接近 1.0
            score = probe.recovered_ratio
            candidates.append(MatchCandidate(
                path=str(cand),
                name=cand.name,
                codec=f"{ref.video.codec_fourcc} ({ref.video.video_codec.upper()})",
                score=score,
                frames_probed=frames,
                time_diff_seconds=dt,
            ))
            # 已经命中极高置信度且拍摄时间紧邻，直接结束试探
            if score >= 0.90 and frames >= 12 and dt < 600:
                break
        except Exception:
            continue

    candidates.sort(key=lambda c: (-c.score, -c.frames_probed, c.time_diff_seconds))
    result["candidates"] = [c.to_dict() for c in candidates]
    if candidates and candidates[0].score >= 0.5:
        result["best_ref"] = candidates[0].path
        if result["brand"] is None:
            try:
                ref_brand = detect_brand(broken_path, load_reference(candidates[0].path))
                if ref_brand:
                    result["brand"] = ref_brand.name
            except Exception:
                pass
    else:
        result["notice"] = "同目录未自动匹配到参数一致的参考样本，请手动选择一段同机身同参数拍摄的正常视频。"
    return result
