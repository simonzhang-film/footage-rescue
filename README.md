# Footage Rescue（断电素材急救）

修复相机/无人机在录制中**突然断电、电池脱落、拔卡**后留下的无法播放的视频文件：

| 品牌 | 典型损坏文件 | 状态 |
| :--- | :--- | :--- |
| 索尼 Sony | `.RSV` | 原型已支持（H.264 / H.265，含 10-bit 4:2:2，LPCM） |
| 大疆 DJI | 无法打开的 `.MP4` / `.MOV` | 视频已支持；AAC 音频在路线图中 |
| 松下 Panasonic | `.MDT` | 原型已支持（LPCM） |
| 佳能 Canon | `.DAT` / 残缺 `.MP4` | 规划中 |

## 原理（一句话）

录制时音视频数据持续写入 `mdat`，正常停止时才写入索引 `moov`。断电后数据还在、索引丢失。
本工具读取**同机身、同参数**的一段正常视频（参考样本），学习轨道结构与编码参数，
再逐帧扫描损坏文件中的原始码流，**无损重建 `moov` 索引**（不重新编码）。

## 快速开始

```bash
# 无需第三方依赖，Python 3.10+
cd footage-rescue

# 1. 分析一个参考样本（看看轨道、编码、交织结构）
python3 -m footage_rescue analyze samples/ref.mov

# 2. 修复
python3 -m footage_rescue repair --ref samples/ref.mov samples/broken.RSV -o repaired.mov

# 3. 生成模拟断电样本并跑端到端测试（需要 ffmpeg）
python3 tools/make_samples.py
python3 -m unittest discover -s tests -v
```

> 运行前把 `src` 加入路径：`export PYTHONPATH=src`，或执行 `pip install -e .`。

## macOS 原生客户端

项目已包含原生 SwiftUI macOS 应用（支持**中英文一键切换 `中 | EN` / `⌘L`**、拖拽文件、自动匹配同目录参考样片、0 字节文件保卡告警、前 6 秒 20% 透明度居中水印预览与下载、实时进度与一键无损导出）：

```bash
cd footage-rescue
bash macos/build_app.sh          # 编译 FootageRescue.app (v0.4.0)
bash macos/build_dmg.sh 0.4.0    # 打包 macOS DMG 安装包
open macos/build/FootageRescue.app
```

## 目录结构

```
footage-rescue/
├── macos/                        # 原生 SwiftUI macOS App
│   ├── Sources/                  # Localization / Models / EngineBridge / ContentView / App
│   ├── make_icon.swift           # CoreGraphics 生成标准 .icns 图标
│   └── build_app.sh              # 一键编译打包 FootageRescue.app
├── src/footage_rescue/
│   ├── boxes.py                  # MP4/ISOBMFF 盒子解析与序列化（支持 64 位 co64 / >4GB）
│   ├── nal.py                    # H.264 / H.265 NAL 单元校验、帧边界与尾部截断帧识别
│   ├── poc.py                    # 解析 SPS/PPS/切片头推导 POC，精确重建 B 帧 ctts 并裁剪尾部断层帧
│   ├── profile.py                # 参考样本分析：轨道、编码、交织模式与顶层 uuid 保留
│   ├── matcher.py                # 0 字节文件告警 + 同目录参考样本自动试探匹配
│   ├── scanner.py                # 损坏文件 mdat 扫描（带进度回调、取消、尾零预分配识别）
│   ├── builder.py                # 重建 moov、前 6 秒无损切片、磁盘空间预检与流式写盘
│   ├── preview.py                # macOS 原生可播 8-bit 代理预览与缩略图生成
│   ├── brands.py                 # 品牌适配层（识别与提示，后续承载私有元数据规则）
│   ├── repair.py                 # 扫描预览与完整导出双阶段流水线
│   └── cli.py                    # CLI 入口 & JSON-Lines 进程桥协议
├── tools/make_samples.py         # 用 ffmpeg 生成样片并模拟断电截断
├── tests/                        # 端到端测试：逐帧 MD5 对比原片
└── docs/                         # 架构、路线图、净室开发规范
```

## 重要约定

- **净室开发**：不参考、不复制任何 GPL 项目源码（如 untrunc），见 [docs/CLEANROOM.md](docs/CLEANROOM.md)。
- **先备份再修复**：工具只读输入文件，永远写出新文件。

## Contributors

<table>
  <tr>
    <td align="center">
      <a href="https://github.com/zjc1991218-bot">
        <img src="https://avatars.githubusercontent.com/u/327465042?v=4&s=80" width="64" style="border-radius:50%" alt="zjc1991218-bot" /><br />
        <sub><b>zjc1991218-bot</b></sub>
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

