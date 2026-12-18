"""品牌适配层。

当前职责：根据损坏文件扩展名、ftyp 品牌与参考样本特征识别品牌，给出针对性提示。
后续职责（路线图 Phase 2）：承载各家私有元数据轨的识别规则，例如
Sony `rtmd`、DJI `djmd`、GoPro `gpmd`，以及佳能 `.DAT` 的块结构差异。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .profile import ReferenceProfile


@dataclass(frozen=True)
class Brand:
    key: str
    name: str
    broken_exts: tuple[str, ...]
    ftyp_brands: tuple[str, ...]
    metadata_codecs: tuple[str, ...]
    tips: tuple[str, ...]


BRANDS: tuple[Brand, ...] = (
    Brand("sony", "索尼 Sony", (".rsv",), ("XAVC",), ("rtmd",), (
        "先把卡插回原机身开机进入回放，部分机型会自动恢复；无效再用本工具。",
        "参考样本须与损坏素材同机身、同分辨率、同帧率、同编码（XAVC S / HS / S-I）。",
    )),
    Brand("panasonic", "松下 Panasonic", (".mdt",), ("pana",), (), (
        "LPCM 录制的 .MDT 可先试官方 LUMIX Repair Tool。",
    )),
    Brand("canon", "佳能 Canon", (".dat",), ("CAEP",), (), (
        "佳能 .DAT 的块结构因产品线而异，目前属于实验性支持。",
    )),
    Brand("dji", "大疆 DJI", (), (), ("djmd", "dbgi"), (
        "大疆断电文件通常仍是 .MP4/.MOV 扩展名；参考样本请用同一台机器同一档位。",
    )),
    Brand("gopro", "GoPro", (), (), ("gpmd",), ()),
)


def detect_brand(broken_path: str, ref: ReferenceProfile | None = None) -> Brand | None:
    ext = Path(broken_path).suffix.lower()
    for b in BRANDS:
        if ext in b.broken_exts:
            return b
    if ref is not None:
        for b in BRANDS:
            if ref.major_brand.strip() in b.ftyp_brands:
                return b
            codecs = {t.codec_fourcc for t in ref.tracks}
            if codecs & set(b.metadata_codecs):
                return b
    return None
