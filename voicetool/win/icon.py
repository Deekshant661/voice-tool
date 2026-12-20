"""The Windows shortcut icon, drawn with Pillow from the shared geometry in voicetool/logo.py
(the Mac app draws the same logo with AppKit)."""
import logging
import os
import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from voicetool import logo

ICO_PATH = Path.home() / ".voice-tool" / "VoiceTool.ico"
log = logging.getLogger("voicetool")


def _gradient(size: int, c1, c2) -> Image.Image:
    """Linear blend from c1 to c2 along logo.GRADIENT_ANGLE across the background rectangle."""
    s = size / logo.CANVAS
    x0, y0, x1, y1 = (v * s for v in logo.BG_RECT)
    a = math.radians(logo.GRADIENT_ANGLE)
    dx, dy = math.cos(a), -math.sin(a)  # the angle is y-up; the image is y-down
    half = (abs(x1 - x0) * abs(dx) + abs(y1 - y0) * abs(dy)) / 2
    ys, xs = np.mgrid[0:size, 0:size]
    t = np.clip(0.5 + ((xs + 0.5 - (x0 + x1) / 2) * dx + (ys + 0.5 - (y0 + y1) / 2) * dy) / (2 * half),
                0, 1)[..., None]
    rgb = np.array(c1) * (1 - t) + np.array(c2) * t
    return Image.fromarray(np.dstack([rgb, np.full((size, size), 255.0)]).round().astype("uint8"), "RGBA")


def draw(size: int = 1024, theme: str = "indigo") -> Image.Image:
    t = logo.THEMES[theme]
    big = size * 2  # drawn at twice the size, then shrunk: Pillow shapes have no anti-aliasing
    s = big / logo.CANVAS
    mask = Image.new("L", (big, big), 0)
    x0, y0, x1, y1 = (v * s for v in logo.BG_RECT)
    ImageDraw.Draw(mask).rounded_rectangle((x0, y0, x1, y1), radius=logo.BG_RADIUS * s, fill=255)
    img = _gradient(big, logo.hex_rgb(t["bg"][0]), logo.hex_rgb(t["bg"][1]))
    img.putalpha(mask)
    d = ImageDraw.Draw(img)

    def pill(cx, cy, w, h, color):
        d.rounded_rectangle(((cx - w / 2) * s, (cy - h / 2) * s, (cx + w / 2) * s, (cy + h / 2) * s),
                            radius=min(w, h) / 2 * s, fill=logo.hex_rgb(color))

    design = t["design"]
    if design == "bubble":
        bx0, by0, bx1, by1 = (v * s for v in logo.BUBBLE_BODY)
        d.rounded_rectangle((bx0, by0, bx1, by1), radius=logo.BUBBLE_RADIUS * s,
                            fill=logo.hex_rgb(t["fg"]))
        d.polygon([(x * s, y * s) for x, y in logo.BUBBLE_TAIL], fill=logo.hex_rgb(t["fg"]))
        bar_color = t["accent"]
    else:
        bar_color = t["fg"]
    for cx, cy, w, h in logo.bars(design):
        pill(cx, cy, w, h, bar_color)
    for cx, cy, w, h in logo.cursor(design):
        pill(cx, cy, w, h, t["accent"])
    return img.resize((size, size), Image.LANCZOS)


def save_ico(path: str, theme: str = "indigo") -> None:
    draw(256, theme).save(path, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])


def refresh_shortcut_icons(run=subprocess.run) -> None:
    """After save_ico(ICO_PATH): drops Explorer's icon cache so the .lnk files (which point at
    ICO_PATH) show the new icon. Best effort: a failure only means it updates after Explorer
    restarts."""
    try:
        exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "ie4uinit.exe")
        run([exe, "-show"], check=False)
    except Exception:
        log.exception("could not refresh the shortcut icons")
