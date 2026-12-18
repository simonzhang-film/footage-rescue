import AppKit
import CoreGraphics
import Foundation

// 生成高分辨率透明背景中文水印 PNG：“恢复预览”（20% 透明度，居中略大）
let outPath = CommandLine.arguments[1]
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

let font = NSFont(name: "PingFangSC-Semibold", size: 220)
    ?? NSFont(name: "STHeitiSC-Medium", size: 220)
    ?? NSFont.systemFont(ofSize: 220, weight: .bold)

let text = "恢复预览" as NSString
let shadow = NSShadow()
shadow.shadowColor = NSColor.black.withAlphaComponent(0.18)
shadow.shadowBlurRadius = 8
shadow.shadowOffset = NSSize(width: 0, height: -2)

let attrs: [NSAttributedString.Key: Any] = [
    .font: font,
    .foregroundColor: NSColor.white.withAlphaComponent(0.20),
    .kern: 26.0,
    .shadow: shadow,
]

let textSize = text.size(withAttributes: attrs)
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
print("Watermark written:", outPath, png.count, "bytes")
