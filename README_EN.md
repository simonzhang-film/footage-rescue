# Footage Rescue

<br>

<p align="center">
    <img src="docs/assets/logo.svg" width="460" alt="Footage Rescue Logo"/>
</p>

<p align="center">
  <a href="https://github.com/simonzhang-film/footage-rescue/releases/tag/v0.4.0"><img src="https://img.shields.io/badge/macOS_DMG-v0.4.0-0071E3?style=flat-square&logo=apple&logoColor=white" alt="macOS DMG v0.4.0"/></a>
  <img src="https://img.shields.io/badge/Platform-macOS_14%2B_(Apple_Silicon)_%7C_CLI-333333?style=flat-square" alt="Platform"/>
  <a href="LICENSE"><img src="https://img.shields.io/badge/Source--Available-PolyForm_NC_1.0-E67E22?style=flat-square" alt="Source-Available PolyForm NC 1.0"/></a>
  <img src="https://img.shields.io/badge/Source_Media-100%25_Read--Only-2DA44E?style=flat-square" alt="100% Read-Only"/>
  <a href="https://ko-fi.com/simonzhangfilm"><img src="https://img.shields.io/badge/Ko--fi-Support-FF5E5B?style=flat-square&logo=ko-fi&logoColor=white" alt="Support on Ko-fi"/></a>
  <a href="https://ifdian.net/a/simonzhangfilm"><img src="https://img.shields.io/badge/Sponsor-Afdian-946CE6?style=flat-square" alt="Sponsor on Afdian"/></a>
</p>

<p align="center">
&nbsp;&nbsp;🍎 <a href="https://github.com/simonzhang-film/footage-rescue/releases/tag/v0.4.0">Download macOS App (v0.4.0)</a>&nbsp;&nbsp; | &nbsp;&nbsp;🏗️ <a href="docs/ARCHITECTURE.md">Architecture</a>&nbsp;&nbsp; | &nbsp;&nbsp;🗺️ <a href="docs/ROADMAP.md">Roadmap</a>&nbsp;&nbsp; | &nbsp;&nbsp;🛡️ <a href="docs/CLEANROOM.md">Clean-Room Policy</a>&nbsp;&nbsp;
<br>
📖 <a href="#quickstart">Quickstart</a>&nbsp;&nbsp; | &nbsp;&nbsp;📊 <a href="#real-camera-benchmarks">Benchmarks</a>&nbsp;&nbsp; | &nbsp;&nbsp;🌐 <a href="https://www.filmgearmedia.com/">FilmGear Media</a>&nbsp;&nbsp; | &nbsp;&nbsp;🇨🇳 <a href="README.md">简体中文</a>&nbsp;&nbsp; | &nbsp;&nbsp;🇺🇸 <b>English</b>
</p>

**Footage Rescue** is a **clean-room (zero-GPL)** lossless video recovery engine and native macOS app designed to rescue corrupted `.RSV`, `.MDT`, and truncated `.MP4`/`.MOV` clips left behind when Sony mirrorless/cinema cameras, Panasonic Lumix bodies, or DJI drones suffer sudden power loss, battery ejection, overheating, or card removal mid-recording. Without re-encoding, it reconstructs the missing `moov` index in seconds while preserving **10-bit 4:2:2 image quality, uncompressed LPCM audio, and Sony `rtmd` gyro stabilization metadata**.

> [!IMPORTANT]
> - **100% Read-Only on Original Media**: Corrupted files and camera cards are opened strictly read-only and never modified; repaired output is always written to a new path, with automatic card-protection alerts for `0 B` files.
> - **Preview First, Export Losslessly**: Generate a 6-second centered 20%-opacity watermarked preview in seconds to verify recoverability (or share with clients), then export the complete full-length clip losslessly with zero re-encoding and no watermark.
> - **Source-Available License**: Source code is public under [PolyForm Noncommercial 1.0.0](LICENSE) (*source-available, not an OSI-approved open source license*). Free for personal & noncommercial use; for commercial recovery services, studio deployment, or commercial redistribution, please inquire via [FilmGear Media](https://www.filmgearmedia.com/) or [GitHub Issues](https://github.com/simonzhang-film/footage-rescue/issues).


## News
* **2026.12.18**: 🎉🎉🎉 Released **`v0.4.0`**! Added instant **Chinese / English UI switching (`中 | EN` / `⌘L`)** in the native macOS app, `--lang zh|en` in the engine CLI, and bilingual centered 20%-opacity watermark previews (`恢复预览` / `RECOVERY PREVIEW`) with one-click preview download. Download from [v0.4.0 Release](https://github.com/simonzhang-film/footage-rescue/releases/tag/v0.4.0).
* **2026.12.17**: 🚀🚀🚀 Released **`v0.3.0`**! Verified on real battery-pulled Sony **A7S III `.RSV`** recordings (XAVC S, XAVC HS 10-bit 4:2:2, XAVC S-I 500 Mbps All-Intra) and **A7R III** clips with 1:1 `rtmd` metadata preservation, alongside the native SwiftUI macOS app and DMG installer.


## Contents <!-- omit in toc -->

- [Overview](#overview)
  - [Key Highlights](#key-highlights)
  - [Architecture](#architecture)
  - [Supported Cameras & Formats](#supported-cameras--formats)
- [Quickstart](#quickstart)
  - [macOS Native App (Recommended)](#macos-native-app-recommended)
  - [CLI & Python Engine](#cli--python-engine)
- [Real-Camera Benchmarks](#real-camera-benchmarks)
- [Clean-Room & Safety](#clean-room--safety)
- [Contributors](#contributors)


## Overview

### Key Highlights

When cameras record MP4 / MOV (ISOBMFF), media frames stream continuously into the `mdat` box while the `moov` index is written only when recording stops gracefully. Power loss leaves raw frames intact without an index. Footage Rescue learns track layouts from a matching healthy clip and rebuilds the exact container index:

* **Zero Re-Encoding Lossless Recovery**: Rebuilds 64-bit `co64` `moov` indices (supporting >4 GB commercial clips) and preserves Sony top-level XAVC `uuid` boxes, keeping 10-bit 4:2:2 S-Log3 color and LPCM audio bit-exact.

* **10-bit 4:2:2 & Open-GOP Precision**: Parses `avcC` / `hvcC` parameter sets and slice headers directly per ITU-T H.264 / H.265 to compute Picture Order Count (POC), accurately reconstructing Sony `IDR_W_RADL` negative-POC leading B-frames (`ctts` / `elst`) and cleanly trimming orphaned trailing frames.

* **1:1 `rtmd` Gyro Metadata Preservation**: Recovers fixed-size Sony `rtmd` real-time metadata tracks (29,696 B/frame on A7S III; 1,024 B/frame on A7R III) aligned 1:1 with video frames so Catalyst Browse and Gyroflow stabilization keep working.

* **Native Bilingual macOS Workflow**: Drag-and-drop SwiftUI studio UI with instant `中 | EN` toggle (`⌘L`), automatic sibling reference matching, 0-byte card-protection alerts, 6-second watermarked preview playback & download, live progress streaming, and disk space pre-checks.

### Architecture

```mermaid
flowchart LR
    REF["Reference Clip\n(Same Camera & Settings)"] --> PROFILE["profile.py\nTracks / Codecs / Interleaving / uuid"]
    BROKEN["Corrupted File\n(.RSV / .MDT / Truncated .MP4)"] --> MATCH["matcher.py\n0B Guard & Auto Reference Match"]
    MATCH --> SCAN["scanner.py + nal.py\nStrict NAL Validation & Pre-Alloc Zero Detection"]
    PROFILE --> SCAN
    SCAN --> PREVIEW["preview.py\n6s Lossless Slice → 20% Watermarked Preview"]
    SCAN --> POC["poc.py\nSlice-Header POC → Exact B-Frame ctts"]
    POC --> BUILD["builder.py\n64-bit moov Rebuild & Streaming Lossless Export"]
    BRANDS["brands.py Brand Profiles"] -.-> PROFILE
    BRANDS -.-> SCAN
```

### Supported Cameras & Formats

| Brand | Typical Corrupted File | Video Codecs | Audio & Metadata | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Sony** | `.RSV` / truncated `.MP4` | XAVC S (H.264 8/10-bit 4:2:2), XAVC HS (H.265 10-bit 4:2:2), XAVC S-I (All-Intra) | LPCM (`twos`/`sowt`), **`rtmd` Gyro Metadata** | **Verified on Real Bodies** |
| **Panasonic** | `.MDT` | H.264 / H.265 (MOV/MP4) | LPCM Audio | **Prototype Supported** |
| **DJI** | Unplayable `.MP4` / `.MOV` | H.264 / H.265 | Video-only supported; AAC & `djmd` on roadmap | **Partial Support** |
| **Canon** | `.DAT` / partial `.MP4` | H.264 / H.265 | Body-specific chunk layouts in progress | **Planned** |


## Quickstart

### macOS Native App (Recommended)

Requires **macOS 14.0+ (Apple Silicon)**. Switch between Chinese and English anytime via **`中 | EN`** in the header or **`⌘L`**.

1. Download `FootageRescue-0.4.0-macOS.dmg` from [Releases (v0.4.0)](https://github.com/simonzhang-film/footage-rescue/releases/tag/v0.4.0) and drag `FootageRescue.app` into `Applications`.
2. Or build from source with Xcode Command Line Tools:

```bash
git clone https://github.com/simonzhang-film/footage-rescue.git
cd footage-rescue
bash macos/build_app.sh
bash macos/build_dmg.sh 0.4.0
open macos/build/FootageRescue.app
```

### CLI & Python Engine

Requires only **Python 3.10+ standard library** (zero third-party runtime dependencies):

```bash
pip install -e .

# Auto-detect 0-byte files and match the best reference clip in the same folder
python3 -m footage_rescue auto-match /path/to/broken.RSV --lang en

# Read-only scan + generate 6s centered watermarked preview ("RECOVERY PREVIEW")
python3 -m footage_rescue inspect-preview /path/to/broken.RSV \
  --ref /path/to/reference.MP4 --preview-dir ./preview_out --lang en --progress

# Export full lossless clip (no re-encoding, no watermark)
python3 -m footage_rescue repair --ref /path/to/reference.MP4 /path/to/broken.RSV -o repaired.MP4 --lang en

# Generate synthetic power-loss test clips and run frame-by-frame MD5 E2E tests
python3 tools/make_samples.py
python3 -m unittest discover -s tests -v
```


## Real-Camera Benchmarks

<details open>
<summary><b>Show / Hide: Real Battery-Pulled Sony A7S III .RSV Recovery Benchmarks</b></summary>

<br>

<table>
  <thead>
    <tr>
      <th style="text-align: left;">Sample</th>
      <th style="text-align: left;">Format</th>
      <th style="text-align: center;">Raw Size</th>
      <th style="text-align: center;">Time</th>
      <th style="text-align: center;">Data Recovered</th>
      <th style="text-align: center;">Frames / Duration</th>
      <th style="text-align: center;"><code>rtmd</code> Gyro</th>
      <th style="text-align: center;">FFmpeg Decode</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>A7S III Clip #1</td>
      <td>XAVC S-I 4K50 10-bit 4:2:2 (All-Intra)</td>
      <td style="text-align: center;">768 MiB</td>
      <td style="text-align: center;"><strong>1.71 s</strong></td>
      <td style="text-align: center;"><strong>99.88%</strong></td>
      <td style="text-align: center;">654 frames (13.08 s)</td>
      <td style="text-align: center;">654 (1:1)</td>
      <td style="text-align: center;">✅ 0 errors</td>
    </tr>
    <tr>
      <td>A7S III Clip #2</td>
      <td><strong>XAVC HS 4K50 10-bit 4:2:2 (HEVC)</strong></td>
      <td style="text-align: center;">256 MiB</td>
      <td style="text-align: center;"><strong>0.73 s</strong></td>
      <td style="text-align: center;"><strong>99.94%</strong></td>
      <td style="text-align: center;">960 frames (19.20 s)</td>
      <td style="text-align: center;">960 (1:1)</td>
      <td style="text-align: center;">✅ 0 errors</td>
    </tr>
    <tr>
      <td>A7S III Clip #3</td>
      <td>XAVC S 4K25 10-bit 4:2:2 (H.264)</td>
      <td style="text-align: center;">192 MiB</td>
      <td style="text-align: center;"><strong>0.85 s</strong></td>
      <td style="text-align: center;"><strong>99.87%</strong></td>
      <td style="text-align: center;">266 frames (10.60 s)</td>
      <td style="text-align: center;">265 (1:1)</td>
      <td style="text-align: center;">✅ 0 errors</td>
    </tr>
    <tr>
      <td>A7S III Clip #4</td>
      <td>XAVC S 4K25 10-bit 4:2:2 (H.264)</td>
      <td style="text-align: center;">448 MiB</td>
      <td style="text-align: center;"><strong>1.83 s</strong></td>
      <td style="text-align: center;"><strong>100.00%</strong></td>
      <td style="text-align: center;">636 frames (25.44 s)</td>
      <td style="text-align: center;">636 (1:1)</td>
      <td style="text-align: center;">✅ 0 errors</td>
    </tr>
  </tbody>
</table>

</details>


## Clean-Room & Safety

* **Strict Clean-Room Implementation**: Written purely from ISO/IEC 14496-12/15, ITU-T H.264/H.265 specs, and our own camera samples—no GPL code (`untrunc`, `repair-rsv`, etc.) was copied or referenced. See [docs/CLEANROOM.md](docs/CLEANROOM.md).
* **Read-Only Inputs**: Damaged files are never modified; output is always written to a new file and cleaned up automatically on cancellation or insufficient disk space.
* **Source-Available License**: Released under [PolyForm Noncommercial License 1.0.0](LICENSE) (*source-available, not an OSI-approved open source license*). Free for personal, research, and noncommercial use; commercial recovery services, studio deployment, or commercial redistribution require separate written authorization — contact via [FilmGear Media](https://www.filmgearmedia.com/) or [GitHub Issues](https://github.com/simonzhang-film/footage-rescue/issues).


## Contributors

<table>
  <tr>
    <td align="center">
      <a href="https://github.com/simonzhang-film">
        <img src="https://avatars.githubusercontent.com/u/327465042?v=4&s=80" width="64" style="border-radius:50%" alt="simonzhang-film" /><br />
        <sub><b>simonzhang-film</b></sub>
      </a><br />
      <sub>Creator · Real-Camera Testing & Verification</sub>
    </td>
    <td align="center">
      <a href="https://github.com/google-antigravity">
        <img src="https://avatars.githubusercontent.com/u/242056456?v=4&s=80" width="64" style="border-radius:50%" alt="Google Antigravity" /><br />
        <sub><b>反重力 (Google Antigravity)</b></sub>
      </a><br />
      <sub>Core Architecture · Clean-Room Engine · macOS App</sub>
    </td>
  </tr>
</table>
