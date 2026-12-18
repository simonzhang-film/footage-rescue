"""ISO 基础媒体文件格式（MP4 / MOV）盒子读写。

依据：ISO/IEC 14496-12 §4.2（Box 结构），Apple QuickTime File Format。
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import BinaryIO, Iterator

# 只含子盒子、不含自身字段的容器类型
CONTAINER_TYPES = {
    b"moov", b"trak", b"mdia", b"minf", b"stbl", b"dinf", b"edts", b"udta", b"mvex",
    b"tref",
}


@dataclass
class Box:
    """内存中的盒子树节点。容器盒子用 children，叶子盒子用 payload（不含 8 字节头）。"""

    type: bytes
    payload: bytes = b""
    children: list["Box"] | None = None

    # ---- 查询 ----
    def find(self, *path: bytes) -> "Box | None":
        node: Box | None = self
        for t in path:
            if node is None or node.children is None:
                return None
            node = next((c for c in node.children if c.type == t), None)
        return node

    def find_all(self, t: bytes) -> list["Box"]:
        return [c for c in (self.children or []) if c.type == t]

    def remove(self, t: bytes) -> None:
        if self.children is not None:
            self.children = [c for c in self.children if c.type != t]

    def replace_or_append(self, box: "Box") -> None:
        assert self.children is not None
        for i, c in enumerate(self.children):
            if c.type == box.type:
                self.children[i] = box
                return
        self.children.append(box)

    # ---- 序列化 ----
    def serialize(self) -> bytes:
        if self.children is not None:
            body = b"".join(c.serialize() for c in self.children)
        else:
            body = self.payload
        size = 8 + len(body)
        if size > 0xFFFFFFFF:
            return struct.pack(">I4sQ", 1, self.type, size + 8) + body
        return struct.pack(">I4s", size, self.type) + body


def parse_boxes(data: bytes, start: int = 0, end: int | None = None) -> list[Box]:
    """把一段内存解析为盒子列表（用于 moov 这类较小的结构）。"""
    end = len(data) if end is None else end
    out: list[Box] = []
    pos = start
    while pos + 8 <= end:
        size, typ = struct.unpack_from(">I4s", data, pos)
        header = 8
        if size == 1:
            size = struct.unpack_from(">Q", data, pos + 8)[0]
            header = 16
        elif size == 0:
            size = end - pos
        if size < header or pos + size > end:
            break  # 结构损坏，停止解析
        body_start, body_end = pos + header, pos + size
        if typ in CONTAINER_TYPES:
            out.append(Box(typ, children=parse_boxes(data, body_start, body_end)))
        else:
            # 其余（含 meta 这类 FullBox）一律原样保存为叶子
            out.append(Box(typ, payload=data[body_start:body_end]))
        pos += size
    return out


@dataclass
class TopLevelBox:
    """文件顶层盒子的位置信息（不读取内容，便于处理数 GB 的 mdat）。"""

    type: bytes
    offset: int
    header_size: int
    size: int  # 声明的总大小（已处理 size=0 / largesize）
    truncated: bool = False  # 声明大小超过文件末尾

    @property
    def data_start(self) -> int:
        return self.offset + self.header_size

    @property
    def data_end(self) -> int:
        return self.offset + self.size


def iter_top_level(f: BinaryIO, file_size: int) -> Iterator[TopLevelBox]:
    """遍历文件顶层盒子。对 size=0 或越界的盒子视为延伸到文件末尾。"""
    pos = 0
    while pos + 8 <= file_size:
        f.seek(pos)
        hdr = f.read(16)
        size, typ = struct.unpack_from(">I4s", hdr, 0)
        header = 8
        if size == 1:
            if len(hdr) < 16:
                return
            size = struct.unpack_from(">Q", hdr, 8)[0]
            header = 16
        if not _is_printable_type(typ):
            return
        truncated = False
        if size == 0 or pos + size > file_size:
            truncated = size != 0 and pos + size > file_size
            size = file_size - pos
        if size < header:
            return
        yield TopLevelBox(typ, pos, header, size, truncated)
        pos += size


def _is_printable_type(t: bytes) -> bool:
    return all(32 <= b < 127 for b in t)


def read_box(f: BinaryIO, tl: TopLevelBox) -> Box:
    f.seek(tl.offset)
    raw = f.read(tl.size)
    boxes = parse_boxes(raw)
    if not boxes:
        raise ValueError(f"无法解析盒子 {tl.type!r}")
    return boxes[0]


# ---- FullBox 字段工具 ----

def full_box_version(payload: bytes) -> int:
    return payload[0]


def u32(b: bytes, off: int) -> int:
    return struct.unpack_from(">I", b, off)[0]


def u64(b: bytes, off: int) -> int:
    return struct.unpack_from(">Q", b, off)[0]


@dataclass
class SampleTable:
    """从 stbl 展开的逐样本信息。"""

    sizes: list[int] = field(default_factory=list)
    offsets: list[int] = field(default_factory=list)
    deltas: list[int] = field(default_factory=list)
    cts_offsets: list[int] | None = None
    sync: set[int] | None = None  # 关键帧下标（0 起）；None 表示全部是关键帧
    chunk_of_sample: list[int] = field(default_factory=list)
    chunk_offsets: list[int] = field(default_factory=list)
    constant_size: int = 0  # stsz 中声明的统一样本大小（0 表示逐个给出）


def expand_sample_table(stbl: Box) -> SampleTable:
    st = SampleTable()

    stsz = stbl.find(b"stsz")
    if stsz is not None:
        p = stsz.payload
        sample_size, count = u32(p, 4), u32(p, 8)
        st.constant_size = sample_size
        if sample_size:
            st.sizes = [sample_size] * count
        else:
            st.sizes = list(struct.unpack_from(f">{count}I", p, 12))

    co = stbl.find(b"stco") or stbl.find(b"co64")
    if co is not None:
        p = co.payload
        n = u32(p, 4)
        fmt = "I" if co.type == b"stco" else "Q"
        st.chunk_offsets = list(struct.unpack_from(f">{n}{fmt}", p, 8))

    stsc = stbl.find(b"stsc")
    entries: list[tuple[int, int]] = []
    if stsc is not None:
        p = stsc.payload
        n = u32(p, 4)
        for i in range(n):
            first, spc, _desc = struct.unpack_from(">III", p, 8 + 12 * i)
            entries.append((first, spc))

    # 计算每个样本的文件偏移与所在块
    nchunks = len(st.chunk_offsets)
    sample_idx = 0
    for ei, (first, spc) in enumerate(entries):
        last = entries[ei + 1][0] - 1 if ei + 1 < len(entries) else nchunks
        for chunk in range(first, last + 1):
            if chunk - 1 >= nchunks:
                break
            off = st.chunk_offsets[chunk - 1]
            for _ in range(spc):
                if sample_idx >= len(st.sizes):
                    break
                st.offsets.append(off)
                st.chunk_of_sample.append(chunk - 1)
                off += st.sizes[sample_idx]
                sample_idx += 1

    stts = stbl.find(b"stts")
    if stts is not None:
        p = stts.payload
        n = u32(p, 4)
        for i in range(n):
            cnt, delta = struct.unpack_from(">II", p, 8 + 8 * i)
            st.deltas.extend([delta] * cnt)

    ctts = stbl.find(b"ctts")
    if ctts is not None:
        p = ctts.payload
        ver = p[0]
        n = u32(p, 4)
        vals: list[int] = []
        for i in range(n):
            cnt = u32(p, 8 + 8 * i)
            raw = p[12 + 8 * i:16 + 8 * i]
            off = struct.unpack(">i" if ver == 1 else ">I", raw)[0]
            vals.extend([off] * cnt)
        st.cts_offsets = vals

    stss = stbl.find(b"stss")
    if stss is not None:
        p = stss.payload
        n = u32(p, 4)
        st.sync = {v - 1 for v in struct.unpack_from(f">{n}I", p, 8)}

    return st
