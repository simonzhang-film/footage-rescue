"""重建 moov，并输出可播放的新文件。

输出布局：ftyp（取自参考样本） + mdat（64 位长度头，复制可恢复的数据区） + moov。
每条轨道复用参考样本的 trak 骨架（stsd 等编码描述原样保留），只替换样本表与时长。
"""

from __future__ import annotations

import os
import shutil
import struct
from dataclasses import dataclass

from .boxes import Box, parse_boxes, u32
from .i18n import tr
from .poc import compute_cts_offsets
from .profile import KIND_VIDEO, ReferenceProfile, TrackProfile
from .scanner import CancelCheck, CancelledError, ProgressCallback, RecoveredTrack, ScanResult

COPY_BUF = 8 * 1024 * 1024


@dataclass
class BuildReport:
    output: str
    tracks: list[dict]
    duration_seconds: float
    bytes_written: int


# ---------- 样本表盒子 ----------

def _full(t: bytes, version: int, body: bytes) -> Box:
    return Box(t, payload=struct.pack(">I", version << 24) + body)


def _stts(count: int, delta: int) -> Box:
    entries = [(count, delta)] if count else []
    body = struct.pack(">I", len(entries)) + b"".join(struct.pack(">II", c, d) for c, d in entries)
    return _full(b"stts", 0, body)


def _rle(values: list[int]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for v in values:
        if out and out[-1][1] == v:
            out[-1] = (out[-1][0] + 1, v)
        else:
            out.append((1, v))
    return out


def _ctts(offsets: list[int]) -> Box:
    entries = _rle(offsets)
    version = 1 if any(v < 0 for v in offsets) else 0
    fmt = ">Ii" if version == 1 else ">II"
    body = struct.pack(">I", len(entries)) + b"".join(struct.pack(fmt, c, v) for c, v in entries)
    return _full(b"ctts", version, body)


def _stss(keys: list[int]) -> Box:
    body = struct.pack(">I", len(keys)) + b"".join(struct.pack(">I", k + 1) for k in keys)
    return _full(b"stss", 0, body)


def _stsc(chunks: list[tuple[int, int]]) -> Box:
    entries: list[tuple[int, int]] = []
    for i, (_, n) in enumerate(chunks):
        if not entries or entries[-1][1] != n:
            entries.append((i + 1, n))
    body = struct.pack(">I", len(entries)) + b"".join(
        struct.pack(">III", first, n, 1) for first, n in entries)
    return _full(b"stsc", 0, body)


def _stsz(sizes: list[int] | None, constant: int = 0, count: int = 0) -> Box:
    if sizes is None:
        return _full(b"stsz", 0, struct.pack(">II", constant, count))
    return _full(b"stsz", 0, struct.pack(">II", 0, len(sizes)) +
                 struct.pack(f">{len(sizes)}I", *sizes))


def _co64(offsets: list[int]) -> Box:
    return _full(b"co64", 0, struct.pack(">I", len(offsets)) +
                 struct.pack(f">{len(offsets)}Q", *offsets))


# ---------- 时长字段 ----------

def _set_duration(box: Box, value: int, v0_off: int, v1_off: int) -> None:
    p = bytearray(box.payload)
    if p[0] == 1:
        struct.pack_into(">Q", p, v1_off, value)
    else:
        struct.pack_into(">I", p, v0_off, min(value, 0xFFFFFFFF))
    box.payload = bytes(p)


def _patch_elst(trak: Box, track_duration_movie: int, media_time: int | None) -> None:
    """修正编辑列表。media_time 不为 None 时同时改写播放段的起始媒体时间。"""
    elst = trak.find(b"edts", b"elst")
    if elst is None:
        if not media_time:
            return
        elst = Box(b"elst", payload=struct.pack(">IIIiI", 0, 1, 0, 0, 0x10000))
        edts = Box(b"edts", children=[elst])
        idx = next(i for i, c in enumerate(trak.children) if c.type == b"tkhd") + 1
        trak.children.insert(idx, edts)
    p = elst.payload
    ver = p[0]
    n = u32(p, 4)
    entries = []
    for i in range(n):
        if ver == 1:
            seg, media, rate = struct.unpack_from(">QqI", p, 8 + 20 * i)
        else:
            seg, media, rate = struct.unpack_from(">IiI", p, 8 + 12 * i)
        entries.append([seg, media, rate])
    # 只修正“正常播放段”（media_time != -1）的时长，空白段保持
    for e in entries:
        if e[1] != -1:
            e[0] = track_duration_movie
            if media_time is not None:
                e[1] = media_time
    fmt = ">QqI" if ver == 1 else ">IiI"
    body = struct.pack(">I", len(entries)) + b"".join(struct.pack(fmt, *e) for e in entries)
    elst.payload = p[:4] + body


# ---------- 时间戳 ----------

def _gop_patterns(tp: TrackProfile) -> dict[int, list[int]]:
    """参考样本中按 GOP 长度归类的合成时间偏移模式。"""
    t = tp.table
    if not t.cts_offsets or not any(t.cts_offsets):
        return {}
    n = len(t.cts_offsets)
    keys = sorted(t.sync) if t.sync is not None else list(range(n))
    out: dict[int, list[int]] = {}
    for i, k in enumerate(keys):
        stop = keys[i + 1] if i + 1 < len(keys) else None
        if stop is None:
            continue  # 最后一个 GOP 可能不完整，不作为模式
        out.setdefault(stop - k, t.cts_offsets[k:stop])
    if not out and tp.gop_cts_pattern:
        out[len(tp.gop_cts_pattern)] = tp.gop_cts_pattern
    return out


def _video_cts(rt: RecoveredTrack) -> list[int] | None:
    patterns = _gop_patterns(rt.profile)
    if not patterns:
        return None
    # 未见过的 GOP 长度：用最长的模式（覆盖帧数最多）
    fallback = patterns[max(patterns)]
    n = rt.sample_count
    keys = rt.key_samples or [0]
    if keys[0] != 0:
        keys = [0] + keys
    out: list[int] = []
    for i, k in enumerate(keys):
        stop = keys[i + 1] if i + 1 < len(keys) else n
        length = stop - k
        pat = patterns.get(length, fallback)
        for j in range(length):
            out.append(pat[j] if j < len(pat) else pat[-1])
    return out


# ---------- trak / moov ----------

def _trim_video_samples(rt: RecoveredTrack, keep_n: int) -> None:
    """把视频轨裁剪到前 keep_n 个解码样本。"""
    if keep_n >= rt.sample_count:
        return
    rt.sample_offsets = rt.sample_offsets[:keep_n]
    rt.sample_sizes = rt.sample_sizes[:keep_n]
    rt.key_samples = [k for k in rt.key_samples if k < keep_n]
    trimmed: list[tuple[int, int]] = []
    rem = keep_n
    for off, cnt in rt.chunks:
        if rem <= 0:
            break
        take = min(cnt, rem)
        trimmed.append((off, take))
        rem -= take
    rt.chunks = trimmed


def _video_timing(rt: RecoveredTrack, source: str, stsd_payload: bytes,
                  delta: int) -> tuple[list[int] | None, int | None, int, str]:
    """优先用码流 POC 精确计算；解析失败时退回参考样本 GOP 模式。"""
    tp = rt.profile
    try:
        cts, first_cts, keep_n, visible_n = compute_cts_offsets(
            source, rt.sample_offsets, rt.sample_sizes, tp.video_codec,
            tp.nal_length_size, stsd_payload, delta,
        )
        _trim_video_samples(rt, keep_n)
        tag = "poc（无重排）" if cts is None else "poc"
        return cts, first_cts, visible_n, tag
    except (KeyError, IndexError, ValueError):
        cts = _video_cts(rt)
        return cts, (cts[0] if cts else None), rt.sample_count, "gop-pattern（POC 解析失败，退回模式套用）"


def _clone(box: Box) -> Box:
    return parse_boxes(box.serialize())[0]


def _trim_fixed_samples(rt: RecoveredTrack, max_n: int) -> None:
    """把定长元数据轨（如索尼 rtmd）裁剪到不超过视频可见帧数，避免成片末尾多出定格尾巴。"""
    if rt.sample_count <= max_n:
        return
    trimmed: list[tuple[int, int]] = []
    rem = max_n
    for off, cnt in rt.chunks:
        if rem <= 0:
            break
        take = min(cnt, rem)
        trimmed.append((off, take))
        rem -= take
    rt.chunks = trimmed


def _build_trak(rt: RecoveredTrack, shift: int, movie_ts: int,
                source: str, max_meta_samples: int | None = None) -> tuple[Box, float, int, str]:
    tp = rt.profile
    trak = _clone(tp.trak)
    stbl = trak.find(b"mdia", b"minf", b"stbl")
    assert stbl is not None
    stsd = stbl.find(b"stsd")
    assert stsd is not None

    delta = tp.sample_delta or 1
    media_time: int | None = None
    timing = ""
    if tp.kind == KIND_VIDEO:
        cts, media_time, visible_n, timing = _video_timing(rt, source, stsd.payload, delta)
        n = rt.sample_count
        children: list[Box] = [stsd, _stts(n, delta)]
        if cts is not None:
            children.append(_ctts(cts))
        if len(rt.key_samples) < n:
            children.append(_stss(rt.key_samples))
        children.append(_stsc(rt.chunks))
        children.append(_stsz(rt.sample_sizes))
    else:
        if tp.handler == "meta" and max_meta_samples is not None:
            _trim_fixed_samples(rt, max_meta_samples)
        n = rt.sample_count
        visible_n = n
        children = [stsd, _stts(n, delta), _stsc(rt.chunks), _stsz(None, tp.fixed_sample_size, n)]
    children.append(_co64([off + shift for off, _ in rt.chunks]))
    stbl.children = children

    media_dur = n * delta
    visible_dur = visible_n * delta
    movie_dur = visible_dur * movie_ts // tp.timescale
    mdhd = trak.find(b"mdia", b"mdhd")
    tkhd = trak.find(b"tkhd")
    _set_duration(mdhd, media_dur, 16, 24)
    _set_duration(tkhd, movie_dur, 20, 28)
    _patch_elst(trak, movie_dur, media_time)
    trak.remove(b"tref")  # 可能引用未恢复的轨道（如时间码轨）
    return trak, visible_dur / tp.timescale, visible_n, timing


def _clone_recovered(rt: RecoveredTrack) -> RecoveredTrack:
    return RecoveredTrack(
        profile=rt.profile,
        sample_offsets=list(rt.sample_offsets),
        sample_sizes=list(rt.sample_sizes),
        key_samples=list(rt.key_samples),
        chunks=list(rt.chunks),
    )


def slice_scan(scan: ScanResult, max_seconds: float = 6.0) -> ScanResult:
    """无副作用地截取扫描结果的前 max_seconds 秒（按完整 GOP 对齐），用于极速预览。"""
    vid_rt = next((rt for rt in scan.tracks.values() if rt.profile.kind == KIND_VIDEO), None)
    if vid_rt is None or vid_rt.sample_count == 0:
        return scan
    vp = vid_rt.profile
    delta = vp.sample_delta or 1
    target_frames = max(1, int(max_seconds * vp.timescale / delta))
    if vid_rt.sample_count <= target_frames:
        return scan

    # 取 >= target_frames 的第一个关键帧作为切点，确保前段 GOP 完整（无残缺 B 帧）
    cut_frames = next((k for k in vid_rt.key_samples if k >= target_frames), vid_rt.sample_count)
    cut_end = vid_rt.sample_offsets[cut_frames - 1] + vid_rt.sample_sizes[cut_frames - 1]

    sliced_tracks: dict[int, RecoveredTrack] = {}
    for tid, rt in scan.tracks.items():
        cr = _clone_recovered(rt)
        if rt.profile.kind == KIND_VIDEO:
            _trim_video_samples(cr, cut_frames)
        else:
            # 保留起点不超过 cut_end 的音频/元数据块
            fsize = rt.profile.fixed_sample_size or 1
            kept_chunks: list[tuple[int, int]] = []
            for off, cnt in cr.chunks:
                if off >= cut_end:
                    break
                end_off = off + cnt * fsize
                if end_off > cut_end:
                    cut_end = end_off
                kept_chunks.append((off, cnt))
            cr.chunks = kept_chunks
        sliced_tracks[tid] = cr

    return ScanResult(
        source=scan.source,
        mdat_start=scan.mdat_start,
        mdat_end=min(scan.mdat_end, cut_end),
        stopped_at=min(scan.stopped_at, cut_end),
        tracks=sliced_tracks,
        stop_reason=scan.stop_reason,
    )


def _check_disk_space(out_path: str, needed_bytes: int, lang: str = "zh") -> None:
    parent = os.path.dirname(os.path.abspath(out_path)) or "."
    if os.path.exists(parent):
        free = shutil.disk_usage(parent).free
        # 额外预留 64 MB 缓冲，避免写盘时系统卡死
        if free < needed_bytes + 64 * 1024 * 1024:
            need_gb = needed_bytes / (1024 ** 3)
            free_gb = free / (1024 ** 3)
            raise OSError(tr(lang, "err_disk_space", need=need_gb, free=free_gb))


def build_output(
    ref: ReferenceProfile,
    scan: ScanResult,
    out_path: str,
    *,
    progress_cb: ProgressCallback | None = None,
    cancel_check: CancelCheck | None = None,
    lang: str = "zh",
) -> BuildReport:
    kept = [_clone_recovered(rt) for rt in scan.tracks.values() if rt.sample_count > 0]
    if not any(rt.profile.kind == KIND_VIDEO for rt in kept):
        raise ValueError(tr(lang, "err_no_video"))

    data_len = scan.stopped_at - scan.mdat_start
    _check_disk_space(out_path, data_len + 16 * 1024 * 1024, lang=lang)

    if progress_cb:
        progress_cb("building", 0, 1, tr(lang, "building_index"))

    ftyp = ref.ftyp or Box(b"ftyp", payload=b"isom\x00\x00\x02\x00isomiso2mp41").serialize()
    prefix = ref.prefix_boxes
    mdat_header = struct.pack(">I4sQ", 1, b"mdat", 16 + data_len)
    new_data_start = len(ftyp) + len(prefix) + len(mdat_header)
    shift = new_data_start - scan.mdat_start

    moov = _clone(ref.moov)
    moov.remove(b"trak")
    reports: list[dict] = []
    longest_movie = 0
    # 先处理视频轨以得到准确可见帧数，用于对齐每帧一条的 meta（如索尼 rtmd）轨
    ordered = sorted(kept, key=lambda r: (0 if r.profile.kind == KIND_VIDEO else 1, r.profile.track_id))
    video_visible: int | None = None
    built: list[tuple[int, Box, dict, float]] = []
    for rt in ordered:
        if cancel_check and cancel_check():
            raise CancelledError(tr(lang, "err_cancelled_export"))
        trak, seconds, vis_n, timing = _build_trak(rt, shift, ref.movie_timescale, scan.source,
                                                   max_meta_samples=video_visible)
        if rt.profile.kind == KIND_VIDEO:
            video_visible = vis_n
        rep = {"track_id": rt.profile.track_id, "handler": rt.profile.handler,
               "codec": rt.profile.codec_fourcc, "samples": rt.sample_count,
               "keyframes": len(rt.key_samples) if rt.profile.kind == KIND_VIDEO else None,
               "seconds": round(seconds, 3)}
        if timing:
            rep["timing"] = timing
        built.append((rt.profile.track_id, trak, rep, seconds))
    for _, trak, rep, seconds in sorted(built, key=lambda x: x[0]):
        moov.children.append(trak)
        longest_movie = max(longest_movie, int(seconds * ref.movie_timescale))
        reports.append(rep)
    mvhd = moov.find(b"mvhd")
    _set_duration(mvhd, longest_movie, 16, 24)
    moov_bytes = moov.serialize()

    total_write = max(data_len, 1)
    copied = 0
    last_report = 0
    report_step = max(total_write // 100, 4 * 1024 * 1024)
    if progress_cb:
        progress_cb("writing", 0, total_write, tr(lang, "writing_start"))

    try:
        with open(scan.source, "rb") as src, open(out_path, "wb") as dst:
            dst.write(ftyp)
            if prefix:
                dst.write(prefix)
            dst.write(mdat_header)
            src.seek(scan.mdat_start)
            remaining = data_len
            while remaining > 0:
                if cancel_check and cancel_check():
                    raise CancelledError(tr(lang, "err_cancelled_export"))
                chunk = src.read(min(COPY_BUF, remaining))
                if not chunk:
                    break
                dst.write(chunk)
                copied += len(chunk)
                remaining -= len(chunk)
                if progress_cb and copied - last_report >= report_step:
                    mb = copied / (1024 * 1024)
                    tot_mb = data_len / (1024 * 1024)
                    progress_cb("writing", copied, total_write, tr(lang, "writing_progress", mb=mb, tot_mb=tot_mb))
                    last_report = copied
            dst.write(moov_bytes)
            written = dst.tell()
    except BaseException:
        # 取消或写入异常时清理半成品，避免留垃圾文件
        try:
            if os.path.exists(out_path):
                os.unlink(out_path)
        except OSError:
            pass
        raise

    if progress_cb:
        progress_cb("writing", total_write, total_write, tr(lang, "writing_done"))
    return BuildReport(out_path, reports, longest_movie / ref.movie_timescale, written)
