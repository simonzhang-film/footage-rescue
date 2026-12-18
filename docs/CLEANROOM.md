# 净室开发规范（Clean-Room Policy）

目标：保证本项目代码版权完全归属自己，可闭源商用，规避 GPL 传染风险。

## 允许参考的资料

- ISO/IEC 14496-12（ISO 基础媒体文件格式，MP4/MOV 盒子结构）
- ISO/IEC 14496-15（AVC / HEVC 在 MP4 中的封装，avcC / hvcC）
- ITU-T H.264、ITU-T H.265 规范（NAL 单元头、切片头语法）
- Apple QuickTime File Format 公开文档
- 自己用真机录制的样本，以及用 ffprobe / 十六进制工具观察到的结果
- 各厂商公开的用户文档（如 LUMIX Repair Tool 的使用说明）

## 禁止

- 阅读、复制、翻译、改写 `untrunc`（GPL-2.0）、`repair-rsv`（GPL-3.0）等 GPL 项目源码
- 把 GPL 程序作为子进程打包进发行版
- 使用来源不明的反编译代码

## 流程要求

1. 参与开发的人在提交前确认未查看上述项目的源码（只看过 README 级别的介绍不算）。
2. 设计决策写进 `docs/ARCHITECTURE.md`，注明依据的规范条目或自测样本。
3. 第三方依赖只允许 MIT / BSD / Apache-2.0 / Zlib 等宽松许可证；新增依赖需记录在本文件。

## 当前第三方依赖

- 运行时：无（仅 Python 标准库）
- 测试时：ffmpeg（仅作为外部工具生成样本与校验，不随产品分发）
