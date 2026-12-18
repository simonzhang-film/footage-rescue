"""损坏文件扫描：在没有索引的 mdat 中切分出每条轨道的样本。

策略：
1. 每个位置优先尝试“读一帧视频”（码流可自校验，可靠）。
2. 读不出视频时，按参考样本学到的交织顺序，判定为下一个定长轨的块。
   - 定长轨后面紧跟视频时：在“量子”整数倍的候选边界上寻找下一个合法视频帧，
     以此确定块长度（兼容块大小不固定的写法）。
   - 否则使用参考样本中的每块样本数众数。
3. 遇到无法识别的数据或文件末尾时停止，最后一个不完整的样本丢弃。
"""

from __future__ import annotations

import math
import mmap
import os
from dataclasses import dataclass, field
from functools import reduce

from typing import Callable

from .boxes import iter_top_level
from .i18n import tr
from .nal import looks_like_truncated_au, read_access_unit
from .profile import KIND_FIXED, KIND_VIDEO, ReferenceProfile, TrackProfile

ProgressCallback = Callable[[str, int, int, str], None]
CancelCheck = Callable[[], bool]


class CancelledError(RuntimeError):
    """用户主动取消任务。"""


@dataclass
class RecoveredTrack:
    profile: TrackProfile
    sample_offsets: list[int] = field(default_factory=list)  # 仅视频轨
    sample_sizes: list[int] = field(default_factory=list)  # 仅视频轨
    key_samples: list[int] = field(default_factory=list)  # 0 起下标
    chunks: list[tuple[int, int]] = field(default_factory=list)  # (文件偏移, 样本数)

    @property
    def is_fixed(self) -> bool:
        return self.profile.kind == KIND_FIXED

    @property
    def sample_count(self) -> int:
        # 定长轨不逐样本存储（一小时 LPCM 有上亿个样本），按块累加
        if self.is_fixed:
            return sum(n for _, n in self.chunks)
        return len(self.sample_sizes)


@dataclass
class ScanResult:
    source: str
    mdat_start: int
    mdat_end: int
    stopped_at: int
    tracks: dict[int, RecoveredTrack]
    stop_reason: str

    @property
    def recovered_ratio(self) -> float:
        span = self.mdat_end - self.mdat_start
        return (self.stopped_at - self.mdat_start) / span if span else 0.0


def locate_mdat(path: str) -> tuple[int, int]:
    """返回损坏文件中 mdat 数据区的 [起点, 终点)。找不到 mdat 时把整个文件当作数据。"""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        for tl in iter_top_level(f, size):
            if tl.type == b"mdat":
                return tl.data_start, min(tl.data_end, size)
    return 0, size


class Scanner:
    def __init__(self, ref: ReferenceProfile):
        self.ref = ref
        self.video = ref.video
        if self.video is None:
            raise ValueError("参考样本中没有可识别的 H.264 / H.265 视频轨")
        unsupported = [t for t in ref.tracks
                       if t.kind not in (KIND_VIDEO, KIND_FIXED) and t.track_id in ref.chunk_order]
        self.unsupported = unsupported
        self.order = [tid for tid in ref.chunk_order
                      if ref.track(tid).kind in (KIND_VIDEO, KIND_FIXED)]
        # 视频帧大小保护上限：参考最大帧的 16 倍，至少 16MB
        self.max_video = max(self.video.max_sample_size * 16, 16 * 1024 * 1024)
        self.quantum = {t.track_id: self._quantum(t) for t in ref.tracks if t.kind == KIND_FIXED}
        self.max_chunk = {t.track_id: self._max_chunk(t) for t in ref.tracks
                          if t.kind == KIND_FIXED}

    @staticmethod
    def _chunk_counts(t: TrackProfile) -> list[int]:
        counts: dict[int, int] = {}
        for c in t.table.chunk_of_sample:
            counts[c] = counts.get(c, 0) + 1
        return [counts[c] for c in sorted(counts)]

    def _quantum(self, t: TrackProfile) -> int:
        counts = self._chunk_counts(t)
        body = counts[:-1] if len(counts) > 1 else counts
        return reduce(math.gcd, body) if body else 1

    def _max_chunk(self, t: TrackProfile) -> int:
        counts = self._chunk_counts(t)
        return max(counts) if counts else 1

    # ---- 核心 ----
    def _video_at(self, buf, pos: int, end: int):
        v = self.video
        return read_access_unit(buf, pos, end, v.video_codec, v.nal_length_size, self.max_video)

    def _truncated_video_at(self, buf, pos: int, end: int) -> bool:
        v = self.video
        max_nal = max(v.max_sample_size * 4, 2 * 1024 * 1024)
        return looks_like_truncated_au(buf, pos, end, v.video_codec, v.nal_length_size, max_nal)

    def _next_in_order(self, tid: int | None) -> int | None:
        if not self.order:
            return None
        if tid is None or tid not in self.order:
            return self.order[0]
        return self.order[(self.order.index(tid) + 1) % len(self.order)]

    def _next_fixed_after(self, tid: int | None) -> TrackProfile | None:
        """交织顺序中，tid 之后的第一个定长轨。"""
        cur = tid
        for _ in range(len(self.order)):
            cur = self._next_in_order(cur)
            if cur is None:
                return None
            t = self.ref.track(cur)
            if t.kind == KIND_FIXED:
                return t
        return None

    def _fixed_chunk_samples(self, buf, t: TrackProfile, pos: int, end: int) -> int:
        size = t.fixed_sample_size
        avail = (end - pos) // size
        if avail <= 0:
            return 0
        nxt = self._next_in_order(t.track_id)
        if nxt == self.video.track_id:
            q = self.quantum[t.track_id]
            max_c = self.max_chunk[t.track_id]
            limit = max_c * 4
            # 第一遍：寻找后面紧跟“完整视频帧”的精确边界
            k = 1
            while k * q <= limit and k * q < avail:
                n = k * q
                if self._video_at(buf, pos + n * size, end) is not None:
                    return n
                k += 1
            # 第二遍（仅在文件末尾会走到）：后面紧跟被断电截断的半截视频帧
            k = 1
            while k * q <= max_c and k * q < avail:
                n = k * q
                if self._truncated_video_at(buf, pos + n * size, end):
                    return n
                k += 1
            # 文件在当前定长块内部断电结束
            if avail <= max_c:
                return avail
            return 0  # 找不到下一帧视频：数据无法识别
        n = t.samples_per_chunk or 1
        return min(n, avail)

    def scan(
        self,
        path: str,
        *,
        max_bytes: int | None = None,
        progress_cb: ProgressCallback | None = None,
        cancel_check: CancelCheck | None = None,
        lang: str = "zh",
    ) -> ScanResult:
        start, end = locate_mdat(path)
        if max_bytes is not None:
            end = min(end, start + max_bytes)
        total = max(end - start, 1)
        tracks = {t.track_id: RecoveredTrack(t) for t in self.ref.tracks
                  if t.kind in (KIND_VIDEO, KIND_FIXED)}
        vid = self.video.track_id
        reason = tr(lang, "stop_eof")
        last_report_pos = start
        report_step = max(total // 100, 2 * 1024 * 1024)
        if progress_cb:
            progress_cb("scanning", 0, total, tr(lang, "scanning_start"))
        with open(path, "rb") as f:
            if end - start <= 0:
                return ScanResult(path, start, end, start, tracks, tr(lang, "mdat_empty"))
            buf = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            try:
                pos = start
                last: int | None = None
                while pos < end:
                    if cancel_check and cancel_check():
                        raise CancelledError(tr(lang, "err_cancelled_scan"))
                    if progress_cb and pos - last_report_pos >= report_step:
                        vcount = tracks[vid].sample_count
                        progress_cb("scanning", pos - start, total, tr(lang, "scanning_frames", n=vcount))
                        last_report_pos = pos
                    au = self._video_at(buf, pos, end)
                    if au is not None:
                        rt = tracks[vid]
                        if last != vid:
                            rt.chunks.append((pos, 0))
                        off, n = rt.chunks[-1]
                        rt.chunks[-1] = (off, n + 1)
                        if au.is_key:
                            rt.key_samples.append(rt.sample_count)
                        rt.sample_offsets.append(pos)
                        rt.sample_sizes.append(au.size)
                        pos += au.size
                        last = vid
                        continue
                    if self._truncated_video_at(buf, pos, end):
                        reason = tr(lang, "stop_tail_frame")
                        break
                    t = self._next_fixed_after(last)
                    if t is None:
                        if end - pos <= self.video.max_sample_size * 4:
                            reason = tr(lang, "stop_tail_frame")
                        else:
                            reason = tr(lang, "stop_unknown_no_fixed")
                        break
                    n = self._fixed_chunk_samples(buf, t, pos, end)
                    if n == 0:
                        if end - pos < t.fixed_sample_size or end - pos < 1024 * 1024:
                            reason = tr(lang, "stop_tail_data")
                        elif buf[pos:pos + min(4096, end - pos)] == b"\x00" * min(4096, end - pos):
                            reason = tr(lang, "stop_prealloc")
                        else:
                            reason = tr(lang, "stop_offset", pos=pos)
                        break
                    rt = tracks[t.track_id]
                    rt.chunks.append((pos, n))
                    pos += n * t.fixed_sample_size
                    last = t.track_id
            finally:
                buf.close()
        if progress_cb:
            vcount = tracks[vid].sample_count
            progress_cb("scanning", total, total, tr(lang, "scanning_done", n=vcount))
        return ScanResult(path, start, end, pos, tracks, reason)
