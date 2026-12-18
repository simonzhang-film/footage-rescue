#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BUILD="$ROOT/macos/build"
APP="$BUILD/FootageRescue.app"
VERSION="${1:-0.4.0}"
STAGE="$BUILD/dmg_stage"
DMG="$BUILD/FootageRescue-${VERSION}-macOS.dmg"

if [ ! -d "$APP" ]; then
  echo "找不到 $APP，请先运行 bash macos/build_app.sh" >&2
  exit 1
fi

rm -rf "$STAGE" "$DMG"
mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"

cat > "$STAGE/安装说明.txt" <<'TXT'
Footage Rescue (macOS) 安装说明
==============================

1. 将 FootageRescue.app 拖入右侧的 Applications（应用程序）文件夹即可完成安装。
2. 首次打开若系统提示“无法验证开发者”，请在“访达”中右键点击 FootageRescue.app 选择“打开”，
   或在“系统设置 → 隐私与安全性”底部点击“仍要打开”。
3. 使用流程：
   - 拖入断电损坏的素材（如索尼 .RSV / 松下 .MDT / 截断 .MP4）；
   - 软件会自动匹配同目录下的同参数参考样片；
   - 点击右上角「中 | EN」或按 ⌘L 可随时切换中英文界面与双语水印（恢复预览 / RECOVERY PREVIEW）；
   - 点击“扫描并生成免费预览”查看画面，可点“下载预览…”保存带居中 20% 透明度水印的片段发给客户验货；
   - 确认无误后点击“导出完整无损成片…”，零重编码还原 10-bit 4:2:2 原画质与 rtmd 陀螺仪元数据。
TXT

hdiutil create \
  -volname "Footage Rescue ${VERSION}" \
  -srcfolder "$STAGE" \
  -ov \
  -format UDZO \
  "$DMG"

rm -rf "$STAGE"
echo "DMG 安装包已生成：$DMG"
ls -lh "$DMG"
