"""参考样本分析：从一段正常视频里学习“这台相机是怎么写文件的”。

学习内容：
- 每条轨道的编码、时间刻度、样本描述（stsd，原样复用）
- 视频：NAL 长度字段字节数、最大帧大小、帧时长、GOP 内合成时间偏移模式
- 定长轨（LPCM 音频、Sony rtmd 等）：每样本字节数、每块样本数
- 块交织顺序：例如 V A V A ... 或 V A M V A M ...
"""

from __future__ import annotations

import os
from collections import Counter
from dataclasses import dataclass, field

from .boxes import Box, SampleTable, expand_sample_table, iter_top_level, read_box, u32
from .nal import H264, HEVC

VIDEO_CODECS = {b"avc1": H264, b"avc3": H264, b"hvc1": HEVC, b"hev1": HEVC}

KIND_VIDEO = "video"
KIND_FIXED = "fixed"  # 定长样本轨：可按块恢复
KIND_UNSUPPORTED = "unsupported"


@dataclass
class TrackProfile:
    track_id: int
    handler: str
    codec_fourcc: str
    timescale: int
    trak: Box
    table: SampleTable
    kind: str
    video_codec: str | None = None
    nal_length_size: int = 4
    max_sample_size: int = 0
    sample_delta: int = 0
    fixed_sample_size: int = 0
    samples_per_chunk: int = 0
    chunk_size_consistent: bool = False
    gop_cts_pattern: list[int] | None = None
    reason: str = ""

    def summary(self) -> dict:
        d = {
            "track_id": self.track_id,
            "handler": self.handler,
            "codec": self.codec_fourcc,
            "kind": self.kind,
            "timescale": self.timescale,
            "samples": len(self.table.sizes),
            "sample_delta": self.sample_delta,
            "samples_per_chunk": self.samples_per_chunk,
            "chunk_size_consistent": self.chunk_size_consistent,
        }
        if self.kind == KIND_VIDEO:
            d.update(video_codec=self.video_codec, nal_length_size=self.nal_length_size,
                     max_sample_size=self.max_sample_size,
                     has_bframes=self.gop_cts_pattern is not None,
                     gop_length=len(self.gop_cts_pattern or []) or None)
        if self.kind == KIND_FIXED:
            d["fixed_sample_size"] = self.fixed_sample_size
        if self.reason:
            d["reason"] = self.reason
        return d


@dataclass
class ReferenceProfile:
    path: str
    ftyp: bytes  # 原始 ftyp 盒子（含头）
    major_brand: str
    moov: Box
    movie_timescale: int
    prefix_boxes: bytes = b""  # ftyp 之后、mdat 之前的非 free 顶层元数据盒子（如索尼 XAVC uuid）
    tracks: list[TrackProfile] = field(default_factory=list)
    chunk_order: list[int] = field(default_factory=list)  # 交织周期中的 track_id 顺序

    @property
    def video(self) -> TrackProfile | None:
        return next((t for t in self.tracks if t.kind == KIND_VIDEO), None)

    def track(self, track_id: int) -> TrackProfile:
        return next(t for t in self.tracks if t.track_id == track_id)

    def summary(self) -> dict:
        return {
            "path": self.path,
            "major_brand": self.major_brand,
            "movie_timescale": self.movie_timescale,
            "chunk_order": self.chunk_order,
            "tracks": [t.summary() for t in self.tracks],
        }


def _mode(values: list[int]) -> int:
    return Counter(values).most_common(1)[0][0] if values else 0


def _nal_length_size(stsd_payload: bytes) -> int:
    for tag in (b"avcC", b"hvcC"):
        i = stsd_payload.find(tag)
        if i >= 0:
            cfg = i + 4
            byte = stsd_payload[cfg + 4] if tag == b"avcC" else stsd_payload[cfg + 21]
            return (byte & 0x3) + 1
    return 4


def _analyze_track(trak: Box) -> TrackProfile:
    tkhd = trak.find(b"tkhd")
    assert tkhd is not None
    p = tkhd.payload
    track_id = u32(p, 20) if p[0] == 1 else u32(p, 12)

    mdhd = trak.find(b"mdia", b"mdhd")
    hdlr = trak.find(b"mdia", b"hdlr")
    stbl = trak.find(b"mdia", b"minf", b"stbl")
    assert mdhd is not None and hdlr is not None and stbl is not None
    timescale = u32(mdhd.payload, 20) if mdhd.payload[0] == 1 else u32(mdhd.payload, 12)
    handler = hdlr.payload[8:12].decode("latin-1")

    stsd = stbl.find(b"stsd")
    fourcc = stsd.payload[12:16] if stsd is not None and len(stsd.payload) >= 16 else b"????"
    table = expand_sample_table(stbl)

    tp = TrackProfile(track_id, handler, fourcc.decode("latin-1"), timescale, trak, table,
                      KIND_UNSUPPORTED)
    tp.sample_delta = _mode(table.deltas)

    # 每块样本数统计（不计最后一块，最后一块常常不满）
    per_chunk = Counter(table.chunk_of_sample)
    counts = [per_chunk[c] for c in sorted(per_chunk)]
    body = counts[:-1] if len(counts) > 1 else counts
    tp.samples_per_chunk = _mode(body)
    tp.chunk_size_consistent = bool(body) and (
        sum(1 for c in body if c == tp.samples_per_chunk) / len(body) >= 0.9)

    if fourcc in VIDEO_CODECS:
        tp.kind = KIND_VIDEO
        tp.video_codec = VIDEO_CODECS[fourcc]
        tp.nal_length_size = _nal_length_size(stsd.payload)
        tp.max_sample_size = max(table.sizes) if table.sizes else 0
        tp.gop_cts_pattern = _gop_cts_pattern(table)
    elif table.sizes and len(set(table.sizes)) == 1:
        tp.kind = KIND_FIXED
        tp.fixed_sample_size = table.sizes[0]
    else:
        tp.reason = "变长样本（如 AAC 音频）暂不支持按块恢复"
    return tp


def _gop_cts_pattern(table: SampleTable) -> list[int] | None:
    """取第一个完整 GOP（关键帧到下一个关键帧之间）的合成时间偏移，作为模式。"""
    if not table.cts_offsets or not any(table.cts_offsets):
        return None
    n = len(table.cts_offsets)
    keys = sorted(table.sync) if table.sync is not None else list(range(n))
    if len(keys) >= 2:
        start, stop = keys[0], keys[1]
    else:
        start, stop = (keys[0] if keys else 0), n
    return table.cts_offsets[start:stop]


def _chunk_order(tracks: list[TrackProfile]) -> list[int]:
    """按文件偏移排序所有块，提取一个交织周期内的轨道顺序。"""
    chunks: list[tuple[int, int]] = []
    for t in tracks:
        for off in t.table.chunk_offsets:
            chunks.append((off, t.track_id))
    chunks.sort()
    seq = [tid for _, tid in chunks]
    # 合并连续相同的轨道
    merged: list[int] = []
    for tid in seq:
        if not merged or merged[-1] != tid:
            merged.append(tid)
    if not merged:
        return []
    # 寻找最短重复周期
    for period in range(1, len(merged) + 1):
        cyc = merged[:period]
        if len(set(cyc)) != len(cyc):
            continue
        ok = all(merged[i] == cyc[i % period] for i in range(len(merged)))
        if ok:
            return cyc
    # 没有严格周期时，用首次出现顺序
    order: list[int] = []
    for tid in merged:
        if tid not in order:
            order.append(tid)
    return order


def load_reference(path: str) -> ReferenceProfile:
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        tops = list(iter_top_level(f, size))
        ftyp_tl = next((t for t in tops if t.type == b"ftyp"), None)
        moov_tl = next((t for t in tops if t.type == b"moov"), None)
        if moov_tl is None:
            raise ValueError("参考样本中没有 moov：请提供一段能正常播放的视频")
        f.seek(ftyp_tl.offset if ftyp_tl else 0)
        ftyp = f.read(ftyp_tl.size) if ftyp_tl else b""
        # 保留 ftyp 与 mdat 之间的 uuid 等顶层声明盒（索尼 Catalyst Browse 识别 XAVC 需要）
        prefix = bytearray()
        for tl in tops:
            if tl.type == b"mdat":
                break
            if tl.type in (b"uuid",):
                f.seek(tl.offset)
                prefix.extend(f.read(tl.size))
        moov = read_box(f, moov_tl)

    mvhd = moov.find(b"mvhd")
    assert mvhd is not None
    movie_ts = u32(mvhd.payload, 20) if mvhd.payload[0] == 1 else u32(mvhd.payload, 12)
    major = ftyp[8:12].decode("latin-1") if len(ftyp) >= 12 else ""

    prof = ReferenceProfile(path, ftyp, major, moov, movie_ts, prefix_boxes=bytes(prefix))
    prof.tracks = [_analyze_track(t) for t in moov.find_all(b"trak")]
    # 只有 0~1 个块的轨道（如时间码轨 tmcd）不参与交织周期
    interleaved = [t for t in prof.tracks if len(t.table.chunk_offsets) > 1]
    if not interleaved:
        interleaved = [t for t in prof.tracks if t.table.sizes]
    prof.chunk_order = _chunk_order(interleaved)
    return prof
