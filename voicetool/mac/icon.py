"""The app icon: a white microphone on a red rounded square, drawn with AppKit (the Mac setup has
no Pillow), saved as PNGs and packed into an .icns by macOS's iconutil."""
import subprocess
import tempfile
from pathlib import Path

import AppKit

RED = (220 / 255, 38 / 255, 38 / 255)
SIZES = [16, 32, 64, 128, 256, 512, 1024]


def png(size: int) -> bytes:
    rep = AppKit.NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
        None, size, size, 8, 4, True, False, AppKit.NSDeviceRGBColorSpace, 0, 0)
    AppKit.NSGraphicsContext.saveGraphicsState()
    AppKit.NSGraphicsContext.setCurrentContext_(
        AppKit.NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep))
    s = size / 1024

    def r(x0, y0, x1, y1):  # top-left based, like the Windows drawing; AppKit counts from bottom
        return AppKit.NSMakeRect(x0 * s, (1024 - y1) * s, (x1 - x0) * s, (y1 - y0) * s)

    AppKit.NSColor.colorWithDeviceRed_green_blue_alpha_(*RED, 1).set()
    AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
        r(64, 64, 960, 960), 200 * s, 200 * s).fill()
    AppKit.NSColor.whiteColor().set()
    AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
        r(392, 200, 632, 600), 120 * s, 120 * s).fill()
    stand = AppKit.NSBezierPath.bezierPath()
    stand.setLineWidth_(44 * s)
    stand.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_(
        AppKit.NSMakePoint(512 * s, (1024 - 530) * s), 210 * s, 180, 360, False)
    stand.moveToPoint_(AppKit.NSMakePoint(512 * s, (1024 - 740) * s))
    stand.lineToPoint_(AppKit.NSMakePoint(512 * s, (1024 - 830) * s))
    stand.moveToPoint_(AppKit.NSMakePoint(392 * s, (1024 - 830) * s))
    stand.lineToPoint_(AppKit.NSMakePoint(632 * s, (1024 - 830) * s))
    stand.stroke()
    AppKit.NSGraphicsContext.restoreGraphicsState()
    return bytes(rep.representationUsingType_properties_(AppKit.NSBitmapImageFileTypePNG, {}))


def save_icns(path: str) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "VoiceTool.iconset"
        iconset.mkdir()
        for size in SIZES[:-1]:
            (iconset / f"icon_{size}x{size}.png").write_bytes(png(size))
            (iconset / f"icon_{size}x{size}@2x.png").write_bytes(png(size * 2))
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", path], check=True)
