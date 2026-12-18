"""品牌适配层（支持中英文名称与提示）。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .i18n import norm_lang
from .profile import ReferenceProfile


@dataclass(frozen=True)
class Brand:
    key: str
    name_zh: str
    name_en: str
    broken_exts: tuple[str, ...]
    ftyp_brands: tuple[str, ...]
    metadata_codecs: tuple[str, ...]
    tips_zh: tuple[str, ...]
    tips_en: tuple[str, ...]

    def display_name(self, lang: str = "zh") -> str:
        return self.name_en if norm_lang(lang) == "en" else self.name_zh

    def tips(self, lang: str = "zh") -> list[str]:
        return list(self.tips_en if norm_lang(lang) == "en" else self.tips_zh)


BRANDS: tuple[Brand, ...] = (
    Brand(
        "sony", "索尼 Sony", "Sony", (".rsv",), ("XAVC",), ("rtmd",),
        (
            "先把卡插回原机身开机进入回放，部分机型会自动恢复；无效再用本工具。",
            "参考样本须与损坏素材同机身、同分辨率、同帧率、同编码（XAVC S / HS / S-I）。",
        ),
        (
            "Try inserting the card back into the original Sony body in Playback mode first; use this tool if in-camera recovery fails.",
            "The reference clip must match the same camera, resolution, frame rate, and codec (XAVC S / HS / S-I).",
        ),
    ),
    Brand(
        "panasonic", "松下 Panasonic", "Panasonic", (".mdt",), ("pana",), (),
        ("LPCM 录制的 .MDT 可先试官方 LUMIX Repair Tool。",),
        ("For LPCM .MDT files, Panasonic also offers the official LUMIX Repair Tool.",),
    ),
    Brand(
        "canon", "佳能 Canon", "Canon", (".dat",), ("CAEP",), (),
        ("佳能 .DAT 的块结构因产品线而异，目前属于实验性支持。",),
        ("Canon .DAT chunk layouts vary by body line and are currently experimental.",),
    ),
    Brand(
        "dji", "大疆 DJI", "DJI", (), (), ("djmd", "dbgi"),
        ("大疆断电文件通常仍是 .MP4/.MOV 扩展名；参考样本请用同一台机器同一档位。",),
        ("Truncated DJI files usually keep the .MP4/.MOV extension; use a reference clip recorded with identical settings.",),
    ),
    Brand("gopro", "GoPro", "GoPro", (), (), ("gpmd",), (), ()),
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
