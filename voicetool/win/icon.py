"""The Windows shortcut icon: a white microphone on a red rounded square (same as the Mac app)."""
from PIL import Image, ImageDraw


def draw(size: int = 1024) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size / 1024
    d.rounded_rectangle((64 * s, 64 * s, 960 * s, 960 * s), radius=200 * s, fill=(220, 38, 38))
    white, w = (255, 255, 255), int(44 * s)
    d.rounded_rectangle((392 * s, 200 * s, 632 * s, 600 * s), radius=120 * s, fill=white)
    d.arc((302 * s, 330 * s, 722 * s, 730 * s), start=0, end=180, fill=white, width=w)
    d.line((512 * s, 730 * s, 512 * s, 830 * s), fill=white, width=w)
    d.line((392 * s, 830 * s, 632 * s, 830 * s), fill=white, width=w)
    return img


def save_ico(path: str) -> None:
    draw(256).save(path, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
