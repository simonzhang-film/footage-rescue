# 路线图

## Phase 1 · 算法原型（当前）
- [x] ISOBMFF 盒子读写，支持 >4GB 文件
- [x] 参考样本分析（轨道、编码、交织、GOP 模式）
- [x] H.264 / H.265 帧边界识别（含 10-bit 4:2:2 Long-GOP）
- [x] 解析 SPS / PPS / 切片头 POC，精确重建 B 帧 `ctts` 并自动处理尾部断层
- [x] LPCM 等定长轨按交织模式与尾部截断帧边界精确恢复
- [x] moov 重建 + 输出新文件
- [x] ffmpeg 模拟断电样本 + 逐帧 MD5 对比的端到端测试

## Phase 2 · 真机覆盖（目标：热门机型 90%+ 成功率）
- [ ] 采集真机样本库：Sony FX3 / FX30 / A7S3 / A7M4 / ZV-E1，DJI Mavic / Avata / Osmo，Canon R5 / R6，Panasonic S5 / GH6
- [ ] Sony `rtmd` 实时元数据轨无损保留（陀螺仪防抖可继续用于 Catalyst / Gyroflow）
- [ ] DJI `djmd` / GoPro `gpmd` 元数据轨
- [ ] AAC 变长音频帧识别（大疆、GoPro、手机）
- [ ] 免参考样本模式：从码流内 SPS/VPS/PPS 自动生成 stsd
- [ ] 断电同时文件系统损坏：按扇区扫描 `ftyp`/`mdat` 特征雕刻（carving）

## Phase 3 · 产品化
- [x] macOS 原生 SwiftUI 客户端（`FootageRescue.app` + DMG 安装包，自动匹配参考样本、0 字节预警、前 6 秒 20% 透明度居中“恢复预览”水印预览与下载）
- [ ] Rust 重写内核（`rescue-core` crate），Python 原型作为对照测试
- [ ] 跨平台桌面端（Windows 支持）与扫码 / Stripe 按条解锁导出
- [ ] 批量修复、团队年卡授权与 0 字节原卡底层扇区雕刻（Carving）

## Phase 4 · 增长
- [ ] 按品牌 / 机型的 SEO 落地页（中英文）
- [ ] 小红书 / B 站 / YouTube 急救教程
- [ ] DIT 素材拷贝校验工具，接入高频工作流
