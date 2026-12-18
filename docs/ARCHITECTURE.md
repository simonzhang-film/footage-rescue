# 架构说明

```mermaid
flowchart LR
    REF["参考样本 (正常 MP4/MOV)"] --> PROFILE["profile.py 学习轨道/编码/交织/GOP"]
    BROKEN["损坏文件 (.RSV/.MDT/.MP4)"] --> LOCATE["定位 mdat 数据区"]
    PROFILE --> SCAN["scanner.py 逐帧扫描"]
    LOCATE --> SCAN
    SCAN --> BUILD["builder.py 重建 moov"]
    PROFILE --> BUILD
    BUILD --> OUT["可播放的新文件"]
    BRANDS["brands.py 品牌适配层"] -.-> PROFILE
    BRANDS -.-> SCAN
```

## 分层

| 层 | 职责 | 品牌相关？ |
| :--- | :--- | :--- |
| 容器层 `boxes.py` | ISOBMFF 盒子读写，支持 64 位 largesize、size=0（到文件尾） | 否 |
| 码流层 `nal.py` | H.264 / H.265 NAL 头合法性校验、访问单元（帧）边界、关键帧与尾部截断帧识别 | 否 |
| 时序层 `poc.py` | 解析 SPS / PPS / 切片头推导 POC，精确生成 `ctts` 并裁掉尾部跨断层的孤立参考帧 | 否 |
| 模型层 `profile.py` | 从参考样本提取：每轨编码、stsd、定长样本大小、每块样本数、块交织顺序、GOP 时间戳偏移模式 | 否 |
| 扫描层 `scanner.py` | 在损坏数据中按“视频帧优先、定长轨按交织顺序”切分样本 | 部分（规则可由品牌层覆盖） |
| 封装层 `builder.py` | 复制参考 trak 骨架，替换 stts/ctts/stss/stsc/stsz/co64，更新时长 | 否 |
| 品牌层 `brands.py` | 识别品牌与损坏文件类型，后续承载私有元数据（Sony `rtmd`、DJI `djmd`、GoPro `gpmd`）规则 | 是 |

## 关键设计决策

1. **视频轨靠码流自识别**：每个样本由若干 `[长度][NAL]` 组成。用 NAL 头禁止位、类型取值、
   `nal_ref_idc` 一致性（H.264）、`layer_id=0 / temporal_id>=1`（H.265）层层校验，
   用切片头首位（`first_mb_in_slice==0` / `first_slice_segment_in_pic_flag`）判断新帧开始。
   依据：H.264 §7.3.1 / §7.4.1，H.265 §7.3.1.2 / §7.3.6.1。
2. **非视频轨按“定长样本 + 交织顺序”切分**：LPCM 音频、Sony `rtmd` 等每样本字节数固定，
   参考样本里能学到每块样本数与轨道交织顺序。变长音频（AAC）暂不支持。
3. **时间戳（`poc.py`）**：直接从 `avcC`/`hvcC` 及码流内 SPS/PPS 与每帧首切片头解析出图像顺序号（POC），
   按显示顺序精确生成 `ctts` 与 `elst` 起始媒体时间；若断电恰好截在参考帧写完、其前面的 B 帧尚未写入的位置，
   自动检测尾部 POC 断层并裁剪，避免末尾跳帧或解码器时间戳报错。仅在非标参数集解析失败时退回参考样本 GOP 模式。
   依据：H.264 §8.2.1.1，H.265 §8.3.1。
4. **不重编码**：只重写索引，画质、色彩（S-Log3 / 10-bit 4:2:2）完全保持原样。
5. **只读输入**：修复始终输出新文件。

## macOS 客户端架构（v0.2 调整）

针对真实摄影师在 macOS 上的使用场景，在原 CLI 原型基础上做了 5 项核心架构调整：

1. **两阶段流水线解耦（`inspect_and_preview` 与 `repair`）**：拖入大素材后先只读扫描并生成前 6 秒预览（零全片拷贝），确认画面与 `rtmd` 正常后再执行大文件流式写出，也天然预留了“先预览、后付费/授权导出”的商业化卡口。
2. **macOS 10-bit 4:2:2 预览兼容（`preview.py`）**：实测 Apple `AVFoundation` 无法直接解码索尼 10-bit 4:2:2 XAVC 原始码流；因此先用 `slice_scan` 在百毫秒内无损切出前 6 秒，再转为 960px 8-bit H.264 + AAC 轻量代理片供 `AVPlayer` 原生播放（正式商用打包时内嵌 LGPL 编译版 FFmpeg 解码 + 苹果 `h264_videotoolbox` 硬件编码，零 GPL 污染）；正式导出成片仍 100% 零重编码。
3. **同目录自动参考匹配与 0 字节预警（`matcher.py`）**：按修改时间优先试探扫描前 36 MB 自动锁定最佳参考样本；遇到索尼 A7R3 `0B .MP4` 或短录 A7S3 `0B .RSV` 立即给出原卡保护提示。
4. **进度流、可取消与磁盘空间预检**：`scanner.py` / `builder.py` 支持进度回调、用户中断自动清理半成品、导出前校验目标磁盘剩余空间。
5. **原生 SwiftUI 壳 + 协议解耦（`macos/`）**：macOS 端先用原生 SwiftUI + `AVKit` 壳通过 JSON-Lines 进程桥调用内置引擎，后续将内核移植为 Rust/Swift 静态二进制时只需替换 `EngineBridge.swift` 一处，UI 零改动。

## 为什么当前内核用 Python

开发机暂未安装 Rust 工具链；Python 标准库已完成全部算法验证并打通索尼 A7S3 / A7R3 真机素材，模块边界与 Rust 版一一对应。算法稳定后按 `docs/ROADMAP.md` Phase 3 将引擎替换为 Rust/Swift 二进制即可。
