#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
MACOS="$ROOT/macos"
BUILD="$MACOS/build"
APP="$BUILD/FootageRescue.app"
CONTENTS="$APP/Contents"
MACOS_BIN="$CONTENTS/MacOS"
RES="$CONTENTS/Resources"

rm -rf "$APP"
mkdir -p "$MACOS_BIN" "$RES/engine"

echo "1/4 编译原生 SwiftUI 应用…"
ARCH="$(uname -m)"
SDK="$(xcrun --show-sdk-path)"
swiftc \
  -O \
  -parse-as-library \
  -swift-version 5 \
  -file-prefix-map "$ROOT=." \
  -target "${ARCH}-apple-macosx14.0" \
  -sdk "$SDK" \
  -framework AppKit \
  -framework SwiftUI \
  -framework AVFoundation \
  -framework AVKit \
  -framework UniformTypeIdentifiers \
  "$MACOS/Sources/Localization.swift" \
  "$MACOS/Sources/Models.swift" \
  "$MACOS/Sources/EngineBridge.swift" \
  "$MACOS/Sources/ContentView.swift" \
  "$MACOS/Sources/FootageRescueApp.swift" \
  -o "$MACOS_BIN/FootageRescue"

echo "2/4 生成中英文水印资源并嵌入本地修复内核…"
swift "$MACOS/make_watermark.swift" "$ROOT/src/footage_rescue/assets/watermark_preview.png" "恢复预览" >/dev/null
swift "$MACOS/make_watermark.swift" "$ROOT/src/footage_rescue/assets/watermark_preview_en.png" "RECOVERY PREVIEW" >/dev/null
cp -R "$ROOT/src/footage_rescue" "$RES/engine/"
find "$RES/engine" -name "__pycache__" -type d -exec rm -rf {} +

echo "3/4 生成 macOS 图标与 Info.plist…"
rm -rf "$BUILD/AppIcon.iconset"
swift "$MACOS/make_icon.swift" "$RES/AppIcon.icns"

cat > "$CONTENTS/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key>
  <string>zh_CN</string>
  <key>CFBundleDisplayName</key>
  <string>Footage Rescue</string>
  <key>CFBundleExecutable</key>
  <string>FootageRescue</string>
  <key>CFBundleIconFile</key>
  <string>AppIcon</string>
  <key>CFBundleIdentifier</key>
  <string>com.footagerescue.app</string>
  <key>CFBundleInfoDictionaryVersion</key>
  <string>6.0</string>
  <key>CFBundleName</key>
  <string>Footage Rescue</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleShortVersionString</key>
  <string>0.4.0</string>
  <key>CFBundleVersion</key>
  <string>4</string>
  <key>LSMinimumSystemVersion</key>
  <string>14.0</string>
  <key>NSHighResolutionCapable</key>
  <true/>
  <key>NSPrincipalClass</key>
  <string>NSApplication</string>
</dict>
</plist>
PLIST

echo "4/4 本地签名…"
codesign --force --deep --sign - "$APP" >/dev/null 2>&1 || true

echo "构建完成：$APP"
ls -lh "$MACOS_BIN/FootageRescue" "$RES/AppIcon.icns"
