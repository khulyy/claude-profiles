// SPDX-License-Identifier: MIT
// tint-icon <in.icns> <out.icns> <rotation-degrees|gray>
// Recolors an .icns so each profile's Dock icon is easy to tell apart.
import AppKit
import CoreImage

let args = CommandLine.arguments
guard args.count == 4 else {
    FileHandle.standardError.write(Data("usage: tint-icon in.icns out.icns <degrees|gray>\n".utf8))
    exit(2)
}
let input = args[1], output = args[2], mode = args[3]

func run(_ tool: String, _ arguments: [String]) -> Bool {
    let p = Process()
    p.executableURL = URL(fileURLWithPath: tool)
    p.arguments = arguments
    do { try p.run() } catch { return false }
    p.waitUntilExit()
    return p.terminationStatus == 0
}

let fm = FileManager.default
let work = fm.temporaryDirectory.appendingPathComponent("tint-\(UUID().uuidString)")
let iconset = work.appendingPathComponent("in.iconset").path
let tinted = work.appendingPathComponent("out.iconset").path
defer { try? fm.removeItem(at: work) }
try fm.createDirectory(atPath: tinted, withIntermediateDirectories: true)

guard run("/usr/bin/iconutil", ["-c", "iconset", input, "-o", iconset]) else { exit(1) }

let context = CIContext()
let colorSpace = CGColorSpace(name: CGColorSpace.sRGB)!

for name in try fm.contentsOfDirectory(atPath: iconset) where name.hasSuffix(".png") {
    guard let image = CIImage(contentsOf: URL(fileURLWithPath: iconset + "/" + name)) else { exit(1) }
    var result = image
    if mode == "gray" {
        let f = CIFilter(name: "CIColorControls")!
        f.setValue(image, forKey: kCIInputImageKey)
        f.setValue(0.0, forKey: kCIInputSaturationKey)
        result = f.outputImage!
    } else {
        let degrees = Double(mode) ?? 0
        let f = CIFilter(name: "CIHueAdjust")!
        f.setValue(image, forKey: kCIInputImageKey)
        f.setValue(degrees * Double.pi / 180, forKey: kCIInputAngleKey)
        result = f.outputImage!
    }
    let dest = URL(fileURLWithPath: tinted + "/" + name)
    guard (try? context.writePNGRepresentation(of: result, to: dest, format: .RGBA8,
                                               colorSpace: colorSpace)) != nil else { exit(1) }
}

guard run("/usr/bin/iconutil", ["-c", "icns", tinted, "-o", output]) else { exit(1) }
