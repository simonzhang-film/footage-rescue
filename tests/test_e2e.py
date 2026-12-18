"""端到端测试：模拟断电 → 修复 → 与完整原片逐帧比对。

判定标准（不重编码修复的“金标准”）：
1. 修复文件用 ffmpeg 完整解码无任何错误；
2. 修复后每一帧视频的解码 MD5 与原片对应帧完全一致；
3. LPCM 音频字节与原片前缀完全一致。

依赖 ffmpeg；样本由 tools/make_samples.py 生成（测试会在缺失时自动生成）。
"""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import make_samples  # noqa: E402
from footage_rescue.repair import repair  # noqa: E402


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, check=False)


def video_md5s(path: Path) -> list[str]:
    r = run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0",
             "-fps_mode", "passthrough", "-f", "framemd5", "-"])
    lines = r.stdout.decode().splitlines()
    return [ln.rsplit(",", 1)[-1].strip() for ln in lines if ln and not ln.startswith("#")]


def audio_bytes(path: Path) -> bytes:
    r = run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0", "-c", "copy",
             "-f", "data", "-"])
    return r.stdout


def decode_errors(path: Path) -> str:
    r = run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"])
    return r.stderr.decode().strip()


class RepairE2E(unittest.TestCase):
    def _case(self, name: str, has_audio: bool) -> None:
        case = make_samples.CASES[name]
        d = make_samples.SAMPLES / name
        ref = d / f"ref.{case['ext']}"
        full = d / f"full.{case['ext']}"
        broken = d / f"broken.{case['broken_ext']}"
        if not (ref.exists() and full.exists() and broken.exists()):
            make_samples.make_case(name)
        out = d / f"out.{case['ext']}"

        result = repair(str(broken), str(ref), str(out))
        s = result.summary()
        self.assertGreater(s["recovered_ratio"], 0.99, s)

        self.assertEqual(decode_errors(out), "", "修复文件解码出错")

        got, want = video_md5s(out), video_md5s(full)
        self.assertGreater(len(got), 0)
        self.assertEqual(got, want[:len(got)], "视频帧与原片不一致")
        # 截断保留了约 70% 数据，恢复帧数应接近原片的 70%
        self.assertGreater(len(got) / len(want), 0.6)

        if has_audio:
            a_got, a_want = audio_bytes(out), audio_bytes(full)
            self.assertGreater(len(a_got), 0)
            self.assertEqual(a_got, a_want[:len(a_got)], "音频与原片不一致")
        print(f"\n[{name}] 帧 {len(got)}/{len(want)}，时长 {s['duration_seconds']}s，"
              f"识别率 {s['recovered_ratio']:.2%}")

    def test_h264_pcm16(self):
        self._case("h264_pcm16", has_audio=True)

    def test_hevc422_10bit_pcm24(self):
        self._case("hevc422_10bit_pcm24", has_audio=True)

    def test_h264_noaudio_mp4(self):
        self._case("h264_noaudio_mp4", has_audio=False)

    def test_multiple_cutoff_points_hevc422_10bit(self):
        """在不同截断位置（帧中、音频块中、B 帧金字塔中途）压力测试 10-bit 4:2:2 HEVC。"""
        name = "hevc422_10bit_pcm24"
        case = make_samples.CASES[name]
        d = make_samples.SAMPLES / name
        ref = d / f"ref.{case['ext']}"
        full = d / f"full.{case['ext']}"
        if not (ref.exists() and full.exists()):
            make_samples.make_case(name)
        want_v = video_md5s(full)
        want_a = audio_bytes(full)

        for ratio in (0.25, 0.41, 0.58, 0.83):
            broken = d / f"broken_{int(ratio * 100)}.RSV"
            out = d / f"out_{int(ratio * 100)}.mov"
            make_samples.simulate_power_loss(full, broken, keep_ratio=ratio)
            res = repair(str(broken), str(ref), str(out))
            self.assertGreater(res.summary()["recovered_ratio"], 0.95)
            self.assertEqual(decode_errors(out), "", f"ratio={ratio} 解码出错")
            got_v = video_md5s(out)
            # 若截断落在分层 B 帧金字塔内部，容器通过 elst 截断到连续显示帧数；
            # passthrough 模式下只校验连续显示区间内的帧全部与原片逐帧一致
            visible = round(res.build.duration_seconds * make_samples.FPS)
            check_n = min(len(got_v), visible)
            self.assertGreater(check_n, 20)
            self.assertEqual(got_v[:check_n], want_v[:check_n], f"ratio={ratio} 视频帧不一致")
            got_a = audio_bytes(out)
            self.assertEqual(got_a, want_a[:len(got_a)], f"ratio={ratio} 音频不一致")
            broken.unlink(missing_ok=True)
            out.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
