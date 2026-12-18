import AppKit
import CoreGraphics
import Foundation

// 生成高分辨率透明背景水印 PNG（20% 透明度，居中略大，自动适配中英文宽度）
// 用法：swift make_watermark.swift <输出路径> [水印文字，默认"恢复预览"]
let outPath = CommandLine.arguments[1]
let watermarkText = CommandLine.arguments.count > 2 ? CommandLine.arguments[2] : "恢复预览"
let isASCII = watermarkText.unicodeScalars.allSatisfy { $0.isASCII }

let outURL = URL(fileURLWithPath: outPath)
try FileManager.default.createDirectory(at: outURL.deletingLastPathComponent(), withIntermediateDirectories: true)

let width = 1280
let height = 340
let rep = NSBitmapImageRep(
    bitmapDataPlanes: nil, pixelsWide: width, pixelsHigh: height,
    bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
    colorSpaceName: .calibratedRGB, bytesPerRow: width * 4, bitsPerPixel: 32
)!
rep.size = NSSize(width: width, height: height)

let ctx = NSGraphicsContext(bitmapImageRep: rep)!
NSGraphicsContext.saveGraphicsState()
NSGraphicsContext.current = ctx
NSColor.clear.setFill()
NSRect(x: 0, y: 0, width: width, height: height).fill()

func makeAttrs(size: CGFloat) -> [NSAttributedString.Key: Any] {
    let font: NSFont
    if isASCII {
        font = NSFont.systemFont(ofSize: size, weight: .bold)
    } else {
        font = NSFont(name: "PingFangSC-Semibold", size: size)
            ?? NSFont(name: "STHeitiSC-Medium", size: size)
            ?? NSFont.systemFont(ofSize: size, weight: .bold)
    }
    let shadow = NSShadow()
    shadow.shadowColor = NSColor.black.withAlphaComponent(0.18)
    shadow.shadowBlurRadius = 8
    shadow.shadowOffset = NSSize(width: 0, height: -2)
    return [
        .font: font,
        .foregroundColor: NSColor.white.withAlphaComponent(0.20),
        .kern: isASCII ? size * 0.08 : 26.0,
        .shadow: shadow,
    ]
}

// 自动适配字体大小，避免英文长文案裁边
var fontSize: CGFloat = isASCII ? 136 : 220
let text = watermarkText as NSString
var attrs = makeAttrs(size: fontSize)
var textSize = text.size(withAttributes: attrs)
while textSize.width > CGFloat(width - 60) && fontSize > 48 {
    fontSize -= 4
    attrs = makeAttrs(size: fontSize)
    textSize = text.size(withAttributes: attrs)
}

let drawRect = NSRect(
    x: (CGFloat(width) - textSize.width) / 2.0,
    y: (CGFloat(height) - textSize.height) / 2.0,
    width: textSize.width,
    height: textSize.height
)
text.draw(in: drawRect, withAttributes: attrs)

NSGraphicsContext.restoreGraphicsState()
let png = rep.representation(using: .png, properties: [:])!
try png.write(to: outURL)
print("Watermark written:", outPath, "text=\(watermarkText)", "font=\(Int(fontSize))", png.count, "bytes")
