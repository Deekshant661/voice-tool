"""The app icon, drawn with AppKit (the Mac setup has no Pillow) from the shared geometry in
voicetool/logo.py, saved as PNGs and packed into an .icns by macOS's iconutil. Also switches the
icon Finder shows for the installed app."""
import logging
import subprocess
import tempfile
from pathlib import Path

import AppKit

from voicetool import logo

SIZES = [16, 32, 64, 128, 256, 512, 1024]
APP_PATH = Path.home() / "Applications" / "Voice Tool.app"
log = logging.getLogger("voicetool")


def _color(h: str):
    r, g, b = logo.hex_rgb(h)
    return AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(r / 255, g / 255, b / 255, 1)


def png(size: int, theme: str = "indigo") -> bytes:
    t = logo.THEMES[theme]
    rep = AppKit.NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
        None, size, size, 8, 4, True, False, AppKit.NSDeviceRGBColorSpace, 0, 0)
    AppKit.NSGraphicsContext.saveGraphicsState()
    AppKit.NSGraphicsContext.setCurrentContext_(
        AppKit.NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep))
    s = size / logo.CANVAS

    def box(x0, y0, x1, y1):  # top-left based, as in logo.py; AppKit counts from the bottom
        return AppKit.NSMakeRect(x0 * s, (logo.CANVAS - y1) * s, (x1 - x0) * s, (y1 - y0) * s)

    def pill(cx, cy, w, h, color):
        _color(color).set()
        AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            box(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), w / 2 * s, w / 2 * s).fill()

    path = AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
        box(*logo.BG_RECT), logo.BG_RADIUS * s, logo.BG_RADIUS * s)
    AppKit.NSGradient.alloc().initWithStartingColor_endingColor_(
        _color(t["bg"][0]), _color(t["bg"][1])).drawInBezierPath_angle_(path, logo.GRADIENT_ANGLE)
    design = t["design"]
    if design == "bubble":
        _color(t["fg"]).set()
        AppKit.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            box(*logo.BUBBLE_BODY), logo.BUBBLE_RADIUS * s, logo.BUBBLE_RADIUS * s).fill()
        tail = AppKit.NSBezierPath.bezierPath()
        pts = [AppKit.NSMakePoint(x * s, (logo.CANVAS - y) * s) for x, y in logo.BUBBLE_TAIL]
        tail.moveToPoint_(pts[0])
        for p in pts[1:]:
            tail.lineToPoint_(p)
        tail.closePath()
        tail.fill()
        bar_color = t["accent"]
    else:
        bar_color = t["fg"]
    for cx, cy, w, h in logo.bars(design):
        pill(cx, cy, w, h, bar_color)
    for cx, cy, w, h in logo.cursor(design):
        pill(cx, cy, w, h, t["accent"])
    AppKit.NSGraphicsContext.restoreGraphicsState()
    return bytes(rep.representationUsingType_properties_(AppKit.NSBitmapImageFileTypePNG, {}))


def save_icns(path: str, theme: str = "indigo") -> None:
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "VoiceTool.iconset"
        iconset.mkdir()
        for size in SIZES[:-1]:
            (iconset / f"icon_{size}x{size}.png").write_bytes(png(size, theme))
            (iconset / f"icon_{size}x{size}@2x.png").write_bytes(png(size * 2, theme))
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", path], check=True)


def apply_app_icon(app_path: Path, theme: str) -> bool:
    """Gives the app a Finder custom icon. The icon is stored outside Contents/, so the code
    signature (and the permissions tied to it) is untouched."""
    if not Path(app_path).exists():
        log.warning("icon: %s not found", app_path)
        return False
    raw = png(1024, theme)
    data = AppKit.NSData.dataWithBytes_length_(raw, len(raw))
    ok = AppKit.NSWorkspace.sharedWorkspace().setIcon_forFile_options_(
        AppKit.NSImage.alloc().initWithData_(data), str(app_path), 0)
    if not ok:
        log.warning("icon: macOS refused to set the icon on %s", app_path)
    return bool(ok)


def installed_app_path() -> Path | None:
    """The bundle we are running from, else the usual install location if it exists."""
    bundle = str(AppKit.NSBundle.mainBundle().bundlePath())
    if bundle.endswith(".app") and not bundle.endswith("Python.app"):
        return Path(bundle)
    return APP_PATH if APP_PATH.exists() else None
