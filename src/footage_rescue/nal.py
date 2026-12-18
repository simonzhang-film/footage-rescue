"""H.264 / H.265 NAL 单元校验与访问单元（帧）边界识别。

MP4 中视频样本的存储格式为若干个 [N 字节大端长度][NAL 单元]（N 通常为 4，
取自 avcC / hvcC 的 lengthSizeMinusOne）。本模块在损坏的 mdat 中，
从给定位置尝试切出“恰好一帧”的数据。

依据：
- H.264 §7.3.1 NAL 头：forbidden_zero_bit(1) nal_ref_idc(2) nal_unit_type(5)
- H.264 §7.3.3 切片头首字段 first_mb_in_slice ue(v)：首位为 1 即值为 0
- H.265 §7.3.1.2 NAL 头：forbidden(1) type(6) layer_id(6) temporal_id_plus1(3)
- H.265 §7.3.6.1 切片头首位 first_slice_segment_in_pic_flag
"""

from __future__ import annotations

from dataclasses import dataclass

H264 = "h264"
HEVC = "hevc"

# H.264：必须 nal_ref_idc != 0 的类型 / 必须 == 0 的类型
_H264_REF_REQUIRED = {5, 7, 8}
_H264_REF_FORBIDDEN = {6, 9, 10, 11, 12}
_H264_VCL = {1, 2, 3, 4, 5}
_H264_AU_DELIMS = {6, 7, 8, 9, 13, 14, 15}  # 出现在 VCL 之后时意味着新帧开始
_H264_TRAILING_NON_VCL = {10, 11, 12}  # EOS / EOB / 填充数据

_HEVC_VCL = set(range(0, 10)) | set(range(16, 22))
_HEVC_IRAP = set(range(16, 22))
_HEVC_AU_DELIMS = {32, 33, 34, 35, 39}  # VPS SPS PPS AUD 前缀SEI
_HEVC_TRAILING_NON_VCL = {36, 37, 38, 40}  # EOS / EOB / 填充数据 / 后缀SEI


@dataclass
class NalInfo:
    nal_type: int
    is_vcl: bool
    first_in_picture: bool  # VCL：是否为该图像的第一个切片
    is_key: bool


def parse_nal_header(codec: str, nal: bytes) -> NalInfo | None:
    """校验 NAL 头。不合法返回 None。nal 至少需要包含头 + 1 字节切片头。"""
    if codec == H264:
        if len(nal) < 2:
            return None
        b0 = nal[0]
        if b0 & 0x80:
            return None
        ref_idc = (b0 >> 5) & 0x3
        t = b0 & 0x1F
        if t == 0 or t > 21 or t in (16, 17, 18):
            return None
        if t in _H264_REF_REQUIRED and ref_idc == 0:
            return None
        if t in _H264_REF_FORBIDDEN and ref_idc != 0:
            return None
        vcl = t in _H264_VCL
        first = vcl and bool(nal[1] & 0x80)
        return NalInfo(t, vcl, first, t == 5)

    if codec == HEVC:
        if len(nal) < 3:
            return None
        b0, b1 = nal[0], nal[1]
        if b0 & 0x80:
            return None
        t = (b0 >> 1) & 0x3F
        layer = ((b0 & 1) << 5) | (b1 >> 3)
        tid1 = b1 & 0x7
        if layer != 0 or tid1 == 0:
            return None
        if t > 40 or (10 <= t <= 15) or (22 <= t <= 31):
            return None
        vcl = t in _HEVC_VCL
        first = vcl and bool(nal[2] & 0x80)
        return NalInfo(t, vcl, first, t in _HEVC_IRAP)

    raise ValueError(f"不支持的视频编码：{codec}")


def _starts_new_au(codec: str, info: NalInfo, seen_vcl: bool) -> bool:
    if not seen_vcl:
        return False
    if info.is_vcl:
        return info.first_in_picture
    delims = _H264_AU_DELIMS if codec == H264 else _HEVC_AU_DELIMS
    return info.nal_type in delims


@dataclass
class AccessUnit:
    size: int
    is_key: bool
    nal_count: int


def read_access_unit(
    buf: bytes,
    pos: int,
    end: int,
    codec: str,
    length_size: int = 4,
    max_size: int = 64 * 1024 * 1024,
) -> AccessUnit | None:
    """从 buf[pos:end] 尝试读取恰好一帧。

    返回 None 表示该位置不是一个合法的视频帧起点（可能是音频/元数据，或数据被截断）。
    buf 是从文件读出的窗口，end 是窗口内有效数据的末尾。
    """
    p = pos
    seen_vcl = False
    vcl_hdr: bytes | None = None
    hdr_len = 1 if codec == H264 else 2
    trailing_ok = _H264_TRAILING_NON_VCL if codec == H264 else _HEVC_TRAILING_NON_VCL
    is_key = False
    count = 0
    while True:
        if p + length_size + 3 > end:
            # 数据不足以判断下一个 NAL：若已经有完整 VCL，则当前帧在此结束
            break
        n = int.from_bytes(buf[p:p + length_size], "big")
        if n < 2 or n > max_size:
            break
        nal_head = buf[p + length_size:p + length_size + 3]
        info = parse_nal_header(codec, nal_head)
        if info is None:
            break
        if _starts_new_au(codec, info, seen_vcl):
            break
        if seen_vcl:
            # 依据 H.264 §7.4.1.2.4 / H.265 §7.4.2.4.4：同帧续切片的 NAL 头必须与首切片一致，
            # 防止紧随帧后的 PCM 音频字节偶然通过宽松校验被误吞为续切片。
            if info.is_vcl:
                if nal_head[:hdr_len] != vcl_hdr:
                    break
            elif info.nal_type not in trailing_ok:
                break
        if p + length_size + n > end:
            # NAL 跨越数据末尾：断电截断的最后一帧，整帧丢弃
            return None
        p += length_size + n
        count += 1
        if info.is_vcl:
            # 第一个 VCL 必须是图像的首切片，否则说明不是从帧起点开始
            if not seen_vcl and not info.first_in_picture:
                return None
            if not seen_vcl:
                vcl_hdr = nal_head[:hdr_len]
            seen_vcl = True
        is_key = is_key or info.is_key
        if p - pos > max_size:
            return None
    if not seen_vcl:
        return None
    return AccessUnit(p - pos, is_key, count)


# 帧起始处常见的 NAL 类型（避免把随机音频字节误判为截断帧头）
_H264_LEADING_TYPES = {1, 5, 6, 7, 8, 9}
_HEVC_LEADING_TYPES = set(range(0, 10)) | set(range(16, 22)) | {32, 33, 34, 35, 39}


def looks_like_truncated_au(
    buf: bytes,
    pos: int,
    end: int,
    codec: str,
    length_size: int = 4,
    max_nal_size: int = 4 * 1024 * 1024,
) -> bool:
    """判断 buf[pos:end] 是否像“在文件末尾被断电截断的一帧视频开头”。

    仅在文件尾部、已经找不到完整视频帧时用于定界定长轨的最后一块。
    """
    p = pos
    seen_vcl = False
    count = 0
    leading = _H264_LEADING_TYPES if codec == H264 else _HEVC_LEADING_TYPES
    while True:
        if p + length_size + 3 > end:
            return count > 0
        n = int.from_bytes(buf[p:p + length_size], "big")
        if n < 2 or n > max_nal_size:
            return False
        info = parse_nal_header(codec, buf[p + length_size:p + length_size + 3])
        if info is None:
            return False
        if count == 0 and info.nal_type not in leading:
            return False
        if info.is_vcl and not seen_vcl and not info.first_in_picture:
            return False
        if _starts_new_au(codec, info, seen_vcl):
            return False
        if p + length_size + n > end:
            return True
        p += length_size + n
        count += 1
        if info.is_vcl:
            seen_vcl = True

