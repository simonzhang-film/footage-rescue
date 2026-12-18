"""用 ffmpeg 生成测试样片，并模拟“录制中突然断电”。

每个用例生成三份文件（位于 samples/<用例名>/）：
- ref.<ext>     参考样本：同编码参数的一段正常短视频
- full.<ext>    完整原片：用于逐帧对比修复结果
- broken.<ext>  模拟断电：截掉 moov 并在 mdat 中途截断，mdat 长度字段清零

用法：python3 tools/make_samples.py [用例名 ...]
"""

from __future__ import annotations

import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"

# 每个用例：(容器扩展名, 损坏文件扩展名, 视频参数, 音频参数)
CASES: dict[str, dict] = {
    # 类索尼 XAVC S：H.264 8-bit 4:2:0，带 B 帧，LPCM 16-bit
    "h264_pcm16": {
        "ext": "mov",
        "broken_ext": "RSV",
        "video": ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-bf", "2", "-g", "25",
                  "-b:v", "8M"],
        "audio": ["-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2"],
    },
    # 类索尼 XAVC HS 10-bit 4:2:2：H.265 Main 4:2:2 10，B 帧，LPCM 24-bit
    "hevc422_10bit_pcm24": {
        "ext": "mov",
        "broken_ext": "RSV",
        "video": ["-c:v", "libx265", "-pix_fmt", "yuv422p10le", "-tag:v", "hvc1",
                  "-x265-params", "bframes=3:keyint=25:min-keyint=25:log-level=error",
                  "-b:v", "10M"],
        "audio": ["-c:a", "pcm_s24le", "-ar", "48000", "-ac", "2"],
    },
    # 类大疆：H.264 MP4，无音频（大疆航拍多数场景）
    "h264_noaudio_mp4": {
        "ext": "mp4",
        "broken_ext": "MP4",
        "video": ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-bf", "0", "-g", "30",
                  "-b:v", "6M"],
        "audio": None,
    },
}

FPS = 25
SIZE = "1280x720"


def ffmpeg(args: list[str]) -> None:
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args]
    subprocess.run(cmd, check=True)


def encode(out: Path, case: dict, seconds: int, pattern: str) -> None:
    args = ["-f", "lavfi", "-i", f"{pattern}=size={SIZE}:rate={FPS}:duration={seconds}"]
    if case["audio"]:
        args += ["-f", "lavfi", "-i",
                 f"sine=frequency=440:beep_factor=4:sample_rate=48000:duration={seconds}"]
    args += case["video"]
    args += case["audio"] if case["audio"] else ["-an"]
    # 不加 +faststart：保持 moov 在文件尾，与相机写入顺序一致
    args += [str(out)]
    ffmpeg(args)


def simulate_power_loss(full: Path, broken: Path, keep_ratio: float = 0.7) -> None:
    """截断：保留 mdat 之前的盒子 + mdat 数据的前 keep_ratio，并把 mdat 长度清零。"""
    data = full.read_bytes()
    pos = 0
    while pos + 8 <= len(data):
        size, typ = struct.unpack(">I4s", data[pos:pos + 8])
        header = 8
        if size == 1:
            size = struct.unpack(">Q", data[pos + 8:pos + 16])[0]
            header = 16
        if typ == b"mdat":
            payload = size - header
            cut = pos + header + int(payload * keep_ratio)
            out = bytearray(data[:cut])
            # 相机断电时 mdat 长度通常还没回填，这里置 0 模拟
            out[pos:pos + 4] = b"\x00\x00\x00\x00"
            if header == 16:
                out[pos + 8:pos + 16] = b"\x00" * 8
                out[pos:pos + 4] = struct.pack(">I", 1)
            broken.write_bytes(bytes(out))
            return
        pos += size
    raise RuntimeError(f"{full} 中找不到 mdat")


def make_case(name: str) -> Path:
    case = CASES[name]
    d = SAMPLES / name
    d.mkdir(parents=True, exist_ok=True)
    ref = d / f"ref.{case['ext']}"
    full = d / f"full.{case['ext']}"
    broken = d / f"broken.{case['broken_ext']}"
    encode(ref, case, seconds=2, pattern="testsrc")
    encode(full, case, seconds=12, pattern="testsrc2")
    simulate_power_loss(full, broken)
    print(f"[OK] {name}: ref={ref.stat().st_size}B full={full.stat().st_size}B "
          f"broken={broken.stat().st_size}B")
    return d


def main(argv: list[str]) -> int:
    names = argv or list(CASES)
    for n in names:
        if n not in CASES:
            print(f"未知用例：{n}，可选：{', '.join(CASES)}")
            return 2
        make_case(n)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
