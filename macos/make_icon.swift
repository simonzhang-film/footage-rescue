import AppKit
import CoreGraphics
import Foundation

// 直接输出标准 Apple .icns 容器（内嵌 PNG 块，不依赖 iconutil）
let outIcns = URL(fileURLWithPath: CommandLine.arguments[1])
try FileManager.default.createDirectory(at: outIcns.deletingLastPathComponent(), withIntermediateDirectories: true)

func renderIcon(px: Int) -> Data {
    let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px,
        bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
        colorSpaceName: .calibratedRGB, bytesPerRow: px * 4, bitsPerPixel: 32
    )!
    rep.size = NSSize(width: px, height: px)
    let ctx = NSGraphicsContext(bitmapImageRep: rep)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = ctx
    let cg = ctx.cgContext
    let scale = CGFloat(px) / 1024.0
    cg.scaleBy(x: scale, y: scale)

    let rect = CGRect(x: 64, y: 64, width: 896, height: 896)
    let bgPath = NSBezierPath(roundedRect: rect, xRadius: 200, yRadius: 200)
    bgPath.addClip()

    let space = CGColorSpaceCreateDeviceRGB()
    let colors = [
        CGColor(red: 0.08, green: 0.14, blue: 0.30, alpha: 1),
        CGColor(red: 0.12, green: 0.44, blue: 0.88, alpha: 1),
        CGColor(red: 0.36, green: 0.24, blue: 0.86, alpha: 1),
    ] as CFArray
    let grad = CGGradient(colorsSpace: space, colors: colors, locations: [0, 0.55, 1])!
    cg.drawLinearGradient(grad, start: CGPoint(x: 120, y: 920), end: CGPoint(x: 900, y: 100), options: [])

    let frameRect = CGRect(x: 230, y: 290, width: 564, height: 420)
    let framePath = NSBezierPath(roundedRect: frameRect, xRadius: 56, yRadius: 56)
    NSColor.white.withAlphaComponent(0.16).setFill()
    framePath.fill()
    NSColor.white.withAlphaComponent(0.92).setStroke()
    framePath.lineWidth = 28
    framePath.stroke()

    let tri = NSBezierPath()
    tri.move(to: CGPoint(x: 450, y: 390))
    tri.line(to: CGPoint(x: 450, y: 610))
    tri.line(to: CGPoint(x: 635, y: 500))
    tri.close()
    NSColor.white.setFill()
    tri.fill()

    let badge = NSBezierPath(ovalIn: CGRect(x: 650, y: 610, width: 170, height: 170))
    NSColor(red: 0.16, green: 0.82, blue: 0.48, alpha: 1).setFill()
    badge.fill()

    let check = NSBezierPath()
    check.move(to: CGPoint(x: 696, y: 694))
    check.line(to: CGPoint(x: 726, y: 662))
    check.line(to: CGPoint(x: 778, y: 726))
    NSColor.white.setStroke()
    check.lineWidth = 24
    check.lineCapStyle = .round
    check.lineJoinStyle = .round
    check.stroke()

    NSGraphicsContext.restoreGraphicsState()
    return rep.representation(using: .png, properties: [:])!
}

func u32be(_ v: UInt32) -> Data {
    var be = v.bigEndian
    return Data(bytes: &be, count: 4)
}

let entries: [(String, Int)] = [
    ("icp4", 16), ("icp5", 32), ("ic11", 32), ("icp6", 64), ("ic12", 64),
    ("ic07", 128), ("ic13", 256), ("ic08", 256), ("ic14", 512), ("ic09", 512), ("ic10", 1024),
]
var cache: [Int: Data] = [:]
var body = Data()
for (fourcc, px) in entries {
    let png = cache[px] ?? { let d = renderIcon(px: px); cache[px] = d; return d }()
    body.append(fourcc.data(using: .ascii)!)
    body.append(u32be(UInt32(8 + png.count)))
    body.append(png)
}
var icns = Data("icns".utf8)
icns.append(u32be(UInt32(8 + body.count)))
icns.append(body)
try icns.write(to: outIcns)
