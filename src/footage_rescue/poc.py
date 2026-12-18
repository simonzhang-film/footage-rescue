"""根据码流计算图像顺序号（POC），精确重建合成时间偏移（ctts）。

含 B 帧的 Long-GOP 视频（Sony XAVC HS、大疆 H.265 等）解码顺序 ≠ 显示顺序。
断电文件没有 ctts，套用参考样本的模式在 GOP 结构变化时会出错，
因此这里直接解析 SPS / PPS / 切片头算出每帧的 POC，再按显示顺序给出时间戳。

依据：
- H.264 §7.3.2.1.1 SPS、§7.3.2.2 PPS、§7.3.3 切片头、§8.2.1.1 POC 类型 0
- H.265 §7.3.2.2 SPS、§7.3.2.3 PPS、§7.3.6.1 切片头、§8.3.1 POC 推导
- ISO/IEC 14496-15 avcC / hvcC 结构
"""

from __future__ import annotations

import mmap
from collections import Counter
from dataclasses import dataclass

from .nal import H264, HEVC


# ---------- 比特读取 ----------

def _unescape(nal: bytes) -> bytes:
    """去掉防竞争字节 0x000003 中的 03。"""
    if b"\x00\x00\x03" not in nal:
        return nal
    out = bytearray()
    zeros = 0
    for b in nal:
        if zeros >= 2 and b == 3:
            zeros = 0
            continue
        out.append(b)
        zeros = zeros + 1 if b == 0 else 0
    return bytes(out)


class BitReader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    def u(self, n: int) -> int:
        v = 0
        for _ in range(n):
            byte = self.data[self.pos >> 3]
            v = (v << 1) | ((byte >> (7 - (self.pos & 7))) & 1)
            self.pos += 1
        return v

    def skip(self, n: int) -> None:
        self.pos += n

    def ue(self) -> int:
        zeros = 0
        while self.u(1) == 0:
            zeros += 1
            if zeros > 31:
                raise ValueError("ue(v) 过长")
        return (1 << zeros) - 1 + (self.u(zeros) if zeros else 0)

    def se(self) -> int:
        k = self.ue()
        return (k + 1) // 2 if k & 1 else -(k // 2)


# ---------- 参数集 ----------

@dataclass
class H264Sps:
    log2_max_frame_num: int
    poc_type: int
    log2_max_poc_lsb: int
    frame_mbs_only: bool
    separate_colour_plane: bool


@dataclass
class H264Pps:
    sps_id: int
    bottom_field_pic_order_present: bool


@dataclass
class HevcSps:
    log2_max_poc_lsb: int
    separate_colour_plane: bool


@dataclass
class HevcPps:
    sps_id: int
    dependent_slice_segments_enabled: bool
    output_flag_present: bool
    num_extra_slice_header_bits: int


_H264_HIGH_PROFILES = {100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139, 134, 135}


def _h264_skip_scaling_list(r: BitReader, size: int) -> None:
    last, nxt = 8, 8
    for _ in range(size):
        if nxt != 0:
            nxt = (last + r.se() + 256) % 256
        last = nxt if nxt != 0 else last


def parse_h264_sps(rbsp: bytes) -> tuple[int, H264Sps]:
    r = BitReader(rbsp)
    profile = r.u(8)
    r.skip(16)  # constraint flags + level
    sps_id = r.ue()
    separate = False
    if profile in _H264_HIGH_PROFILES:
        chroma = r.ue()
        if chroma == 3:
            separate = bool(r.u(1))
        r.ue()
        r.ue()
        r.skip(1)
        if r.u(1):
            for i in range(12 if chroma == 3 else 8):
                if r.u(1):
                    _h264_skip_scaling_list(r, 16 if i < 6 else 64)
    log2_fn = r.ue() + 4
    poc_type = r.ue()
    log2_lsb = 0
    if poc_type == 0:
        log2_lsb = r.ue() + 4
    elif poc_type == 1:
        r.skip(1)
        r.se()
        r.se()
        for _ in range(r.ue()):
            r.se()
    r.ue()  # max_num_ref_frames
    r.skip(1)
    r.ue()
    r.ue()
    frame_mbs_only = bool(r.u(1))
    return sps_id, H264Sps(log2_fn, poc_type, log2_lsb, frame_mbs_only, separate)


def parse_h264_pps(rbsp: bytes) -> tuple[int, H264Pps]:
    r = BitReader(rbsp)
    pps_id = r.ue()
    sps_id = r.ue()
    r.skip(1)  # entropy_coding_mode_flag
    return pps_id, H264Pps(sps_id, bool(r.u(1)))


def _hevc_skip_ptl(r: BitReader, max_sub_layers_minus1: int) -> None:
    r.skip(96)  # general profile (88) + general_level_idc (8)
    prof_present, level_present = [], []
    for _ in range(max_sub_layers_minus1):
        prof_present.append(r.u(1))
        level_present.append(r.u(1))
    if max_sub_layers_minus1 > 0:
        r.skip(2 * (8 - max_sub_layers_minus1))
    for i in range(max_sub_layers_minus1):
        if prof_present[i]:
            r.skip(88)
        if level_present[i]:
            r.skip(8)


def parse_hevc_sps(rbsp: bytes) -> tuple[int, HevcSps]:
    r = BitReader(rbsp)
    r.skip(4)
    max_sub = r.u(3)
    r.skip(1)
    _hevc_skip_ptl(r, max_sub)
    sps_id = r.ue()
    chroma = r.ue()
    separate = bool(r.u(1)) if chroma == 3 else False
    r.ue()
    r.ue()
    if r.u(1):
        for _ in range(4):
            r.ue()
    r.ue()
    r.ue()
    log2_lsb = r.ue() + 4
    return sps_id, HevcSps(log2_lsb, separate)


def parse_hevc_pps(rbsp: bytes) -> tuple[int, HevcPps]:
    r = BitReader(rbsp)
    pps_id = r.ue()
    sps_id = r.ue()
    dep = bool(r.u(1))
    out = bool(r.u(1))
    extra = r.u(3)
    return pps_id, HevcPps(sps_id, dep, out, extra)


def param_sets_from_stsd(stsd_payload: bytes, codec: str) -> list[bytes]:
    """从 avcC / hvcC 取出带 NAL 头的参数集。"""
    out: list[bytes] = []
    if codec == H264:
        i = stsd_payload.find(b"avcC")
        if i < 0:
            return out
        p = i + 4
        p += 5
        n_sps = stsd_payload[p] & 0x1F
        p += 1
        for _ in range(n_sps):
            ln = int.from_bytes(stsd_payload[p:p + 2], "big")
            out.append(stsd_payload[p + 2:p + 2 + ln])
            p += 2 + ln
        n_pps = stsd_payload[p]
        p += 1
        for _ in range(n_pps):
            ln = int.from_bytes(stsd_payload[p:p + 2], "big")
            out.append(stsd_payload[p + 2:p + 2 + ln])
            p += 2 + ln
    else:
        i = stsd_payload.find(b"hvcC")
        if i < 0:
            return out
        p = i + 4 + 22
        n_arrays = stsd_payload[p]
        p += 1
        for _ in range(n_arrays):
            p += 1
            n = int.from_bytes(stsd_payload[p:p + 2], "big")
            p += 2
            for _ in range(n):
                ln = int.from_bytes(stsd_payload[p:p + 2], "big")
                out.append(stsd_payload[p + 2:p + 2 + ln])
                p += 2 + ln
    return out


# ---------- POC 计算 ----------

class PocCalculator:
    """逐帧输入访问单元，输出 (纪元, POC)。纪元在 POC 重置（IDR 等）时加一。"""

    def __init__(self, codec: str, length_size: int, initial_param_sets: list[bytes]):
        self.codec = codec
        self.length_size = length_size
        self.sps: dict = {}
        self.pps: dict = {}
        self.epoch = -1
        self.prev_msb = 0
        self.prev_lsb = 0
        self.first = True
        for nal in initial_param_sets:
            self._param_set(nal)

    def _param_set(self, nal: bytes) -> bool:
        try:
            if self.codec == H264:
                t = nal[0] & 0x1F
                if t == 7:
                    k, v = parse_h264_sps(_unescape(nal[1:]))
                    self.sps[k] = v
                    return True
                if t == 8:
                    k, v = parse_h264_pps(_unescape(nal[1:]))
                    self.pps[k] = v
                    return True
            else:
                t = (nal[0] >> 1) & 0x3F
                if t == 33:
                    k, v = parse_hevc_sps(_unescape(nal[2:]))
                    self.sps[k] = v
                    return True
                if t == 34:
                    k, v = parse_hevc_pps(_unescape(nal[2:]))
                    self.pps[k] = v
                    return True
        except (IndexError, ValueError):
            pass
        return False

    def frame(self, au: bytes) -> tuple[int, int]:
        p = 0
        ls = self.length_size
        result: tuple[int, int] | None = None
        while p + ls < len(au):
            n = int.from_bytes(au[p:p + ls], "big")
            nal = au[p + ls:p + ls + n]
            p += ls + n
            if self._param_set(nal):
                continue
            if result is None:
                r = self._h264_slice(nal) if self.codec == H264 else self._hevc_slice(nal)
                if r is not None:
                    result = r
        if result is None:
            raise ValueError("帧内找不到可解析的切片")
        return result

    # H.264 §8.2.1
    def _h264_slice(self, nal: bytes) -> tuple[int, int] | None:
        t = nal[0] & 0x1F
        if t not in (1, 5):
            return None
        ref_idc = (nal[0] >> 5) & 3
        r = BitReader(_unescape(nal[1:64]))
        r.ue()
        r.ue()
        pps = self.pps[r.ue()]
        sps = self.sps[pps.sps_id]
        if sps.separate_colour_plane:
            r.skip(2)
        r.skip(sps.log2_max_frame_num)
        if not sps.frame_mbs_only and r.u(1):
            r.skip(1)
        if t == 5:
            r.ue()
            self.epoch += 1
            self.prev_msb = self.prev_lsb = 0
        if sps.poc_type != 0:
            # 类型 1/2 在消费级相机里基本只用于无 B 帧的码流：显示顺序 = 解码顺序
            self.prev_lsb += 2
            return max(self.epoch, 0), self.prev_lsb
        lsb = r.u(sps.log2_max_poc_lsb)
        max_lsb = 1 << sps.log2_max_poc_lsb
        if lsb < self.prev_lsb and self.prev_lsb - lsb >= max_lsb // 2:
            msb = self.prev_msb + max_lsb
        elif lsb > self.prev_lsb and lsb - self.prev_lsb > max_lsb // 2:
            msb = self.prev_msb - max_lsb
        else:
            msb = self.prev_msb
        if ref_idc:
            self.prev_msb, self.prev_lsb = msb, lsb
        return max(self.epoch, 0), msb + lsb

    # H.265 §8.3.1
    def _hevc_slice(self, nal: bytes) -> tuple[int, int] | None:
        t = (nal[0] >> 1) & 0x3F
        if not (t <= 9 or 16 <= t <= 21):
            return None
        tid = (nal[1] & 7) - 1
        r = BitReader(_unescape(nal[2:96]))
        if not r.u(1):  # 只看图像首切片
            return None
        irap = 16 <= t <= 23
        if irap:
            r.skip(1)
        pps = self.pps[r.ue()]
        sps = self.sps[pps.sps_id]
        r.skip(pps.num_extra_slice_header_bits)
        r.ue()
        if pps.output_flag_present:
            r.skip(1)
        if sps.separate_colour_plane:
            r.skip(2)
        max_lsb = 1 << sps.log2_max_poc_lsb
        no_rasl_output = t in (16, 17, 18, 19, 20) or (t == 21 and self.first)
        self.first = False
        if t in (19, 20):
            lsb = 0
        else:
            lsb = r.u(sps.log2_max_poc_lsb)
        if irap and no_rasl_output:
            msb = 0
            self.epoch += 1
        elif lsb < self.prev_lsb and self.prev_lsb - lsb >= max_lsb // 2:
            msb = self.prev_msb + max_lsb
        elif lsb > self.prev_lsb and lsb - self.prev_lsb > max_lsb // 2:
            msb = self.prev_msb - max_lsb
        else:
            msb = self.prev_msb
        sub_layer_non_ref = t <= 14 and t % 2 == 0
        if tid == 0 and t not in (6, 7, 8, 9) and not sub_layer_non_ref:
            self.prev_msb, self.prev_lsb = msb, lsb
        return max(self.epoch, 0), msb + lsb


def compute_cts_offsets(path: str, offsets: list[int], sizes: list[int], codec: str,
                        length_size: int, stsd_payload: bytes,
                        delta: int) -> tuple[list[int] | None, int | None, int, int]:
    """根据 POC 计算时间戳并裁掉尾部跨断层的孤立参考帧。

    返回 (ctts 列表或 None, 首帧合成时间或 None, 保留的解码帧数 keep_n, 连续可显示帧数 visible_n)。
    当断电恰好发生在 P 帧写完、其前面的 B 帧尚未写入时，尾部会出现 POC 跳变；
    解码序号大于连续显示前缀所需最大解码序号的帧会被裁掉。
    """
    if not offsets:
        return None, None, 0, 0
    calc = PocCalculator(codec, length_size, param_sets_from_stsd(stsd_payload, codec))
    keys: list[tuple[int, int, int]] = []
    with open(path, "rb") as f:
        buf = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        try:
            for i, (off, sz) in enumerate(zip(offsets, sizes)):
                epoch, poc = calc.frame(buf[off:off + sz])
                keys.append((epoch, poc, i))
        finally:
            buf.close()

    order = sorted(keys)
    diffs = [
        order[j + 1][1] - order[j][1]
        for j in range(len(order) - 1)
        if order[j + 1][0] == order[j][0] and order[j + 1][1] > order[j][1]
    ]
    step = Counter(diffs).most_common(1)[0][0] if diffs else 1

    last_ep = order[-1][0]
    prefix_count = sum(1 for ep, _, _ in order if ep < last_ep)
    last_frames = [(poc, idx) for ep, poc, idx in order if ep == last_ep]

    # 索尼 XAVC S / XAVC HS 采用开放 GOP（IDR_W_RADL），每个纪元从负 POC（如 -2/-3）起步；
    # 若最后一个纪元连起始领先 B 帧都未写入就断电，整个残缺尾纪元应直接裁掉。
    prev_starts = [
        min(poc for ep, poc, _ in order if ep == e)
        for e in sorted({ep for ep, _, _ in order if ep < last_ep})
    ]
    expected_start = Counter(prev_starts).most_common(1)[0][0] if prev_starts else None

    if expected_start is not None and last_frames[0][0] > expected_start:
        valid_in_last = 0
    else:
        valid_in_last = 1
        for j in range(len(last_frames) - 1):
            if last_frames[j + 1][0] - last_frames[j][0] > step:
                break
            valid_in_last += 1

    visible_n = prefix_count + valid_in_last
    keep_n = max(idx for _, _, idx in order[:visible_n]) + 1

    kept_keys = [k for k in keys if k[2] < keep_n]
    kept_order = sorted(kept_keys)
    display_idx = [0] * keep_n
    base_poc = last_frames[0][0]
    for r_, (ep, poc, i) in enumerate(kept_order):
        if ep < last_ep or valid_in_last == 0:
            display_idx[i] = r_
        else:
            display_idx[i] = prefix_count + max(0, (poc - base_poc) // step)

    if all(display_idx[i] == i for i in range(keep_n)):
        return None, None, keep_n, visible_n
    shift = max(i - display_idx[i] for i in range(keep_n))
    cts = [(display_idx[i] - i + shift) * delta for i in range(keep_n)]
    return cts, shift * delta, keep_n, visible_n
