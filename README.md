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
  <a href="https://ko-fi.com/simonzhangfilm"><img src="https://img.shields.io/badge/Ko--fi-Support-FF5E5B?style=flat-square&logo=ko-fi&logoColor=white" alt="Ko-fi"/></a>
  <a href="https://ifdian.net/a/simonzhangfilm"><img src="https://img.shields.io/badge/Sponsor-%E7%88%B1%E5%8F%91%E7%94%B5-946CE6?style=flat-square" alt="爱发电"/></a>
</p>

<p align="center">
&nbsp;&nbsp;🍎 <a href="https://github.com/simonzhang-film/footage-rescue/releases/tag/v0.4.0">下载 macOS 安装包 (v0.4.0)</a>&nbsp;&nbsp; | &nbsp;&nbsp;🏗️ <a href="docs/ARCHITECTURE.md">架构设计</a>&nbsp;&nbsp; | &nbsp;&nbsp;🗺️ <a href="docs/ROADMAP.md">路线图</a>&nbsp;&nbsp; | &nbsp;&nbsp;🛡️ <a href="docs/CLEANROOM.md">净室开发规范</a>&nbsp;&nbsp;
<br>
📖 <a href="#快速开始">快速开始</a>&nbsp;&nbsp; | &nbsp;&nbsp;📊 <a href="#真机实测与验证">真机实测</a>&nbsp;&nbsp; | &nbsp;&nbsp;🌐 <a href="https://www.filmgearmedia.com/">FilmGear Media</a>&nbsp;&nbsp; | &nbsp;&nbsp;🇨🇳 <b>简体中文</b>&nbsp;&nbsp; | &nbsp;&nbsp;🇺🇸 <a href="README_EN.md">English</a>
</p>

**Footage Rescue** 是一套完全采用**净室开发（Clean-Room、零 GPL 依赖）**实现的相机断电损坏视频无损修复内核与原生 macOS 客户端，专门用于抢救索尼微单 / 电影机、松下、大疆等设备在录制中因**突然断电、电池脱落、过热关机或误拔卡**留下的 `.RSV` / `.MDT` / 截断 `.MP4` 素材。无需重编码，秒级重建缺失的 `moov` 索引，完整保留 **10-bit 4:2:2 原始画质、LPCM 原声与索尼 `rtmd` 陀螺仪防抖元数据**。

> [!IMPORTANT]
> - **原素材绝对只读**：全程仅以只读方式扫描损坏文件，永远写出到新路径，绝不改写原文件或存储卡；遇到 `0 B` 断电空文件自动触发保卡预警。
> - **先预览验货，再完整导出**：先通过同参数正常参考样片秒级生成前 **6 秒居中 20% 透明度水印预览**（支持播放与导出发客户确认），确认画面正常后再一键零重编码无损导出完整成片（无水印）。
> - **协议说明（Source-Available）**：本仓库源代码公开，采用 [PolyForm Noncommercial 1.0.0](LICENSE)（非 OSI 开源协议）——个人与非商业用途免费；商业拍摄急救、工作室商用或二次商业分发请通过 [FilmGear Media](https://www.filmgearmedia.com/) 或 [Issues](https://github.com/simonzhang-film/footage-rescue/issues) 联系授权。


## 最新动态 (News)
* **2026.12.18**：🎉🎉🎉 发布 **`v0.4.0`**！原生 macOS 客户端新增顶部 **`中 | EN`** 一键中英文实时切换（菜单栏快捷键 `⌘L`），内核新增 `--lang zh|en`，并支持前 6 秒 **20% 透明度居中双语水印预览**（`恢复预览` / `RECOVERY PREVIEW`）与一键下载验货。见 [v0.4.0 Release](https://github.com/simonzhang-film/footage-rescue/releases/tag/v0.4.0)。
* **2026.12.17**：🚀🚀🚀 发布 **`v0.3.0`**！净室引擎打通索尼 **A7S3 真实拔电池 `.RSV`**（覆盖 XAVC S / XAVC HS 10-bit 4:2:2 / XAVC S-I 500Mbps All-Intra）及 **A7R3** 实测，100% 逐帧无损保留 `rtmd` 陀螺仪轨，同步推出原生 SwiftUI 客户端与 DMG 安装包。


## 目录 <!-- omit in toc -->

- [项目总览](#项目总览)
  - [核心特性](#核心特性)
  - [系统架构](#系统架构)
  - [支持的品牌与格式](#支持的品牌与格式)
- [快速开始](#快速开始)
  - [方式一：macOS 原生客户端（推荐）](#方式一macos-原生客户端推荐)
  - [方式二：命令行与 Python 内核](#方式二命令行与-python-内核)
    - [自动诊断与匹配参考样本](#自动诊断与匹配参考样本)
    - [只读扫描与生成带水印预览](#只读扫描与生成带水印预览)
    - [无损修复并导出完整成片](#无损修复并导出完整成片)
    - [生成模拟断电样本并运行端到端测试](#生成模拟断电样本并运行端到端测试)
- [真机实测与验证](#真机实测与验证)
  - [索尼真机拔电池 `.RSV` 实测](#索尼真机拔电池-rsv-实测)
  - [端到端逐帧 MD5 回归测试](#端到端逐帧-md5-回归测试)
  - [关于 0 字节断电文件的说明](#关于-0-字节断电文件的说明)
- [目录结构](#目录结构)
- [净室开发与安全约定](#净室开发与安全约定)
- [Contributors](#contributors)


## 项目总览

### 核心特性

相机录制 MP4 / MOV（ISOBMFF）时，音视频流持续写入 `mdat` 数据区，正常按停止键时才在文件尾写入索引目录 `moov`。断电瞬间画面和声音大多已在卡内，仅缺 `moov` 索引导致无法打开。Footage Rescue 通过同参数正常参考样片学习编码与块交织结构，逐帧扫描原始码流并重建精确索引：

* **100% 底层无损，绝不重编码**：仅重建 `moov`（原生 64 位 `co64`，无惧 >4 GB 超大商拍文件）并保留索尼 XAVC 顶层 `uuid` 盒，画质、S-Log3 色彩空间与原始 LPCM 音轨零损失。

* **攻克 10-bit 4:2:2 与开放 GOP B 帧**：不靠猜测 GOP 模板——直接解析 `avcC` / `hvcC` 参数集与每帧切片头，依据 ITU-T H.264 / H.265 规范精确推导图像顺序号（POC），还原索尼 `IDR_W_RADL` 负 POC 领先 B 帧 `ctts` 时序，并自动裁剪断电尾部的孤立跨断层帧，彻底杜绝花屏与跳帧。

* **无损保住 `rtmd` 陀螺仪元数据**：完整恢复索尼每帧 29,696 字节（或三代机 1,024 字节）的 `rtmd` 实时元数据轨并与视频帧 1:1 对齐，修复后导入 Catalyst Browse / Gyroflow 依然正常增稳。

* **面向真实工作流的 macOS 原生客户端**：支持拖拽导入、同目录自动匹配最佳参考样片、`0B` 空文件保卡预警、前 6 秒居中 20% 透明度双语水印预览播放与一键保存（方便先发客户验货再无损交付）、实时进度条与随时取消。

### 系统架构

```mermaid
flowchart LR
    REF["参考样本\n(同机身同参数正常 MP4/MOV)"] --> PROFILE["profile.py\n提取轨道 / 编码 / 块交织 / uuid"]
    BROKEN["损坏素材\n(.RSV / .MDT / 截断 .MP4)"] --> MATCH["matcher.py\n0B 预警 & 自动参考匹配"]
    MATCH --> SCAN["scanner.py + nal.py\nNAL 严格自校验 & 尾零预分配识别"]
    PROFILE --> SCAN
    SCAN --> PREVIEW["preview.py\n前 6 秒无损切片 → 居中 20% 水印代理预览"]
    SCAN --> POC["poc.py\n解析切片头 POC 精确计算 B 帧 ctts"]
    POC --> BUILD["builder.py\n重建 64 位 moov & 流式无损写出"]
    BRANDS["brands.py 品牌适配层"] -.-> PROFILE
    BRANDS -.-> SCAN
```

更多底层分层、码流自校验规则与 macOS 客户端进程桥设计，请参阅 [架构说明 (docs/ARCHITECTURE.md)](docs/ARCHITECTURE.md)。

### 支持的品牌与格式

| 品牌 | 常见断电文件 | 视频编码 | 音频与元数据 | 当前状态 |
| :--- | :--- | :--- | :--- | :--- |
| **索尼 Sony** | `.RSV`（四代机） / 截断 `.MP4` | XAVC S (H.264 8/10-bit 4:2:2)、XAVC HS (H.265 10-bit 4:2:2)、XAVC S-I (All-Intra) | LPCM (`twos`/`sowt`)、**`rtmd` 陀螺仪元数据** | **真机验证通过** |
| **松下 Panasonic** | `.MDT` | H.264 / H.265 (MOV/MP4) | LPCM 音频 | **原型支持** |
| **大疆 DJI** | 无法播放的 `.MP4` / `.MOV` | H.264 / H.265 | 无音轨航拍已支持；AAC 变长音频与 `djmd` 规划中 | **部分支持** |
| **佳能 Canon** | `.DAT` / 残缺 `.MP4` | H.264 / H.265 | 块结构差异适配中 | **规划中** |


## 快速开始

### 方式一：macOS 原生客户端（推荐）

支持 **macOS 14.0+（Apple Silicon）**，界面支持随时点击左上角 **`中 | EN`** 或按 **`⌘L`** 实时切换中英文。

1. **直接安装**：从 [Releases (v0.4.0)](https://github.com/simonzhang-film/footage-rescue/releases/tag/v0.4.0) 下载 `FootageRescue-0.4.0-macOS.dmg`，双击后将 `FootageRescue.app` 拖入 `Applications` 即可。
2. **从源码一键编译打包**（需要 Xcode Command Line Tools，无需额外第三方依赖）：

```bash
git clone https://github.com/simonzhang-film/footage-rescue.git
cd footage-rescue

# 编译原生 arm64 SwiftUI 应用并内嵌修复引擎与双语水印
bash macos/build_app.sh

# 生成 macOS DMG 安装包（默认版本 0.4.0）
bash macos/build_dmg.sh 0.4.0

# 启动应用
open macos/build/FootageRescue.app
```

> **预览说明**：由于 macOS `AVFoundation` 无法直接软硬解索尼 10-bit 4:2:2 H.264，客户端的 6 秒代理预览会调用本机 `ffmpeg`（如 `brew install ffmpeg`）生成 960px 8-bit 代理片并叠加居中 20% 透明度水印；**正式导出的完整成片不依赖 `ffmpeg` 转码，100% 保持原片无损、无水印。**

### 方式二：命令行与 Python 内核

运行内核仅需 **Python 3.10+ 标准库，零第三方依赖**。建议在源码目录执行可编辑安装，或直接设置 `PYTHONPATH=src`：

```bash
pip install -e .
# 或者不安装直接运行：export PYTHONPATH=src
```

#### 自动诊断与匹配参考样本

自动检测是否为 `0B` 空文件，并试探扫描同目录正常视频以锁定最佳参考样本：

```bash
python3 -m footage_rescue auto-match /path/to/broken.RSV --lang zh
```

#### 只读扫描与生成带水印预览

零全片拷贝，仅切出前 6 秒生成带居中 20% 透明度水印（`恢复预览` / `RECOVERY PREVIEW`）的可播预览与缩略图：

```bash
python3 -m footage_rescue inspect-preview /path/to/broken.RSV \
  --ref /path/to/reference.MP4 \
  --preview-dir ./preview_out \
  --seconds 6 \
  --lang zh \
  --progress
```

#### 无损修复并导出完整成片

只读输入文件，永远写出新文件（支持 `--json` 或 `--progress` 输出 JSON-Lines 实时进度）：

```bash
# 查看参考样本轨道与块交织结构
python3 -m footage_rescue analyze /path/to/reference.MP4

# 无损重建并导出
python3 -m footage_rescue repair \
  --ref /path/to/reference.MP4 \
  /path/to/broken.RSV \
  -o repaired.MP4
```

#### 生成模拟断电样本并运行端到端测试

内置测试脚本使用 `ffmpeg` 生成多规格样片（含 10-bit 4:2:2 HEVC 分层 B 帧 + 24-bit LPCM），模拟真实断电截断后，与完整原片做**逐帧解码 MD5 + 逐字节音频比对**：

```bash
python3 tools/make_samples.py
python3 -m unittest discover -s tests -v
```


## 真机实测与验证

所有实测均以 `ffmpeg -v error -f null -` 全量解码零报错、抽帧目视确认画面正常、LPCM 音频电平与时长核验及 `rtmd` 1:1 对齐为验收标准。

### 索尼真机拔电池 `.RSV` 实测

<details open>
<summary><b>展开 / 收起：索尼 A7S3 四种真实拔电池断电 .RSV 修复实测数据</b></summary>

<br>

<table>
  <thead>
    <tr>
      <th style="text-align: left;">实测样本</th>
      <th style="text-align: left;">录制规格</th>
      <th style="text-align: center;">原始体积</th>
      <th style="text-align: center;">修复耗时</th>
      <th style="text-align: center;">数据识别率</th>
      <th style="text-align: center;">恢复帧数 / 时长</th>
      <th style="text-align: center;"><code>rtmd</code> 陀螺仪</th>
      <th style="text-align: center;">FFmpeg 全量解码</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>A7S3 断电样本 #1</td>
      <td>XAVC S-I 4K50 10-bit 4:2:2 (All-Intra)</td>
      <td style="text-align: center;">768 MiB</td>
      <td style="text-align: center;"><strong>1.71 s</strong></td>
      <td style="text-align: center;"><strong>99.88%</strong></td>
      <td style="text-align: center;">654 帧 (13.08 s)</td>
      <td style="text-align: center;">654 帧 (1:1)</td>
      <td style="text-align: center;">✅ 零报错</td>
    </tr>
    <tr>
      <td>A7S3 断电样本 #2</td>
      <td><strong>XAVC HS 4K50 10-bit 4:2:2 (HEVC)</strong></td>
      <td style="text-align: center;">256 MiB</td>
      <td style="text-align: center;"><strong>0.73 s</strong></td>
      <td style="text-align: center;"><strong>99.94%</strong></td>
      <td style="text-align: center;">960 帧 (19.20 s)</td>
      <td style="text-align: center;">960 帧 (1:1)</td>
      <td style="text-align: center;">✅ 零报错</td>
    </tr>
    <tr>
      <td>A7S3 断电样本 #3</td>
      <td>XAVC S 4K25 10-bit 4:2:2 (H.264)</td>
      <td style="text-align: center;">192 MiB</td>
      <td style="text-align: center;"><strong>0.85 s</strong></td>
      <td style="text-align: center;"><strong>99.87%</strong></td>
      <td style="text-align: center;">266 帧 (10.60 s)</td>
      <td style="text-align: center;">265 帧 (1:1)</td>
      <td style="text-align: center;">✅ 零报错</td>
    </tr>
    <tr>
      <td>A7S3 断电样本 #4</td>
      <td>XAVC S 4K25 10-bit 4:2:2 (H.264)</td>
      <td style="text-align: center;">448 MiB</td>
      <td style="text-align: center;"><strong>1.83 s</strong></td>
      <td style="text-align: center;"><strong>100.00%</strong></td>
      <td style="text-align: center;">636 帧 (25.44 s)</td>
      <td style="text-align: center;">636 帧 (1:1)</td>
      <td style="text-align: center;">✅ 零报错</td>
    </tr>
  </tbody>
</table>

> 注：以上 4 条均为真机录制中直接拔除电池产生；测试中同步验证了跨片参考（使用不同正常样片修复损坏片）与索尼 64/128 MiB 预分配尾零识别，均 100% 通过。

</details>

### 端到端逐帧 MD5 回归测试

<details>
<summary><b>展开 / 收起：自动化端到端金标准测试矩阵（4/4 通过）</b></summary>

<br>

<table>
  <thead>
    <tr>
      <th style="text-align: left;">测试用例</th>
      <th style="text-align: left;">编码与轨道组合</th>
      <th style="text-align: center;">截断比例</th>
      <th style="text-align: center;">视频逐帧 MD5</th>
      <th style="text-align: center;">音频逐字节比对</th>
      <th style="text-align: center;">状态</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><code>test_h264_noaudio_mp4</code></td>
      <td>H.264 4:2:0 无音轨 MP4（类大疆航拍）</td>
      <td style="text-align: center;">70%</td>
      <td style="text-align: center;">210/210 一致</td>
      <td style="text-align: center;">--</td>
      <td style="text-align: center;">✅ PASS</td>
    </tr>
    <tr>
      <td><code>test_h264_pcm16</code></td>
      <td>H.264 Long-GOP (B 帧) + 16-bit LPCM</td>
      <td style="text-align: center;">70%</td>
      <td style="text-align: center;">211/211 一致</td>
      <td style="text-align: center;">100% 一致</td>
      <td style="text-align: center;">✅ PASS</td>
    </tr>
    <tr>
      <td><code>test_hevc422_10bit_pcm24</code></td>
      <td>HEVC 10-bit 4:2:2 分层 B 帧 + 24-bit LPCM</td>
      <td style="text-align: center;">70%</td>
      <td style="text-align: center;">210/210 一致</td>
      <td style="text-align: center;">100% 一致</td>
      <td style="text-align: center;">✅ PASS</td>
    </tr>
    <tr>
      <td><code>test_multiple_cutoff_points_hevc422_10bit</code></td>
      <td>HEVC 10-bit 4:2:2 + 24-bit LPCM 压力测试</td>
      <td style="text-align: center;">25% / 41% / 58% / 83%</td>
      <td style="text-align: center;">全部一致</td>
      <td style="text-align: center;">全部 100% 一致</td>
      <td style="text-align: center;">✅ PASS</td>
    </tr>
  </tbody>
</table>

</details>

### 关于 0 字节断电文件的说明

实测索尼三代机（如 A7R3）或四代机录制极短时间即拔电池时，相机尚未刷新 exFAT 目录项的 `FileSize`，卡上文件会显示为 **`0 B`**。此类文件直接拷贝到电脑后不含任何画面数据，**切勿格式化原存储卡**；本应用已内置 `0 B` 自动告警，原卡底层扇区雕刻（Carving）功能已列入 [路线图 (docs/ROADMAP.md)](docs/ROADMAP.md)。


## 目录结构

<details>
<summary><b>展开 / 收起：完整仓库目录结构</b></summary>

```text
footage-rescue/
├── macos/                        # 原生 SwiftUI macOS 应用 (v0.4.0)
│   ├── Sources/
│   │   ├── Localization.swift    # 中英文双语文案与状态管理
│   │   ├── Models.swift          # JSON-Lines 协议数据模型与格式化器
│   │   ├── EngineBridge.swift    # 异步进程桥、进度流解析与取消控制
│   │   ├── ContentView.swift     # 双栏工作室界面、AVPlayer 预览与导出栏
│   │   └── FootageRescueApp.swift# 应用入口、菜单栏双语切换 (⌘L)
│   ├── make_icon.swift           # CoreGraphics 生成标准 .icns 图标
│   ├── make_watermark.swift      # CoreGraphics 生成中英文 20% 透明度水印 PNG
│   ├── build_app.sh              # 一键编译打包 FootageRescue.app
│   └── build_dmg.sh              # 生成 macOS DMG 安装包
├── src/footage_rescue/           # 净室无损修复内核（仅 Python 标准库）
│   ├── boxes.py                  # ISOBMFF 盒子解析与序列化（支持 64 位 co64）
│   ├── nal.py                    # H.264 / H.265 NAL 校验、帧边界与尾部截断帧识别
│   ├── poc.py                    # 解析 SPS/PPS/切片头推导 POC，精确重建 B 帧 ctts
│   ├── profile.py                # 参考样本分析：轨道、块交织周期与顶层 uuid 保留
│   ├── matcher.py                # 0 字节告警 + 同目录参考样本自动试探匹配
│   ├── scanner.py                # 损坏 mdat 扫描（进度回调、取消、预分配空区识别）
│   ├── builder.py                # 重建 moov、6 秒无损切片、磁盘空间预检与流式写出
│   ├── preview.py                # 双语水印 960px 代理预览与首帧缩略图生成
│   ├── brands.py                 # 品牌适配层（Sony / Panasonic / DJI / Canon / GoPro）
│   ├── i18n.py                   # 引擎双语消息表 (zh / en)
│   ├── repair.py                 # 扫描预览与完整导出双阶段流水线
│   └── cli.py                    # CLI 入口 & JSON-Lines 进程桥协议
├── tools/make_samples.py         # 生成多规格测试样片并模拟断电截断
├── tests/test_e2e.py             # 逐帧 MD5 + 逐字节音频金标准端到端测试
└── docs/                         # 架构说明、路线图、净室开发规范与 Logo 资源
```

</details>


## 净室开发与安全约定

* **严格净室开发（Clean-Room）**：核心解析与重建完全依据 ISO/IEC 14496-12/15 与 ITU-T H.264/H.265 公开标准及自测样本独立编写，**未参考或复用任何 GPL 项目（如 `untrunc` / `repair-rsv`）源码**，详见 [docs/CLEANROOM.md](docs/CLEANROOM.md)。
* **输入绝对只读**：无论是 CLI 还是 macOS 客户端，均以只读方式访问损坏素材，永远写出至新文件，并在中断或空间不足时自动清理半成品。
* **授权协议（Source-Available License）**：本项目源代码公开，采用 [PolyForm Noncommercial License 1.0.0](LICENSE)（属 **Source-Available** 非商业协议，非 OSI 开源协议）。个人学习、测试与非商业自用完全免费；商业拍摄数据急救、工作室部署或二次商业分发需另行取得作者书面授权，可通过 [FilmGear Media](https://www.filmgearmedia.com/) 或 [GitHub Issues](https://github.com/simonzhang-film/footage-rescue/issues) 联系。


## Contributors

<table>
  <tr>
    <td align="center">
      <a href="https://github.com/simonzhang-film">
        <img src="https://avatars.githubusercontent.com/u/327465042?v=4&s=80" width="64" style="border-radius:50%" alt="simonzhang-film" /><br />
        <sub><b>simonzhang-film</b></sub>
      </a><br />
      <sub>产品发起 · 真机实测与验证</sub>
    </td>
    <td align="center">
      <a href="https://github.com/google-antigravity">
        <img src="https://avatars.githubusercontent.com/u/242056456?v=4&s=80" width="64" style="border-radius:50%" alt="反重力 (Google Antigravity)" /><br />
        <sub><b>反重力 (Google Antigravity)</b></sub>
      </a><br />
      <sub>核心架构 · 净室修复引擎 · macOS 客户端</sub>
    </td>
  </tr>
</table>
