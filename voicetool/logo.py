"""Logo geometry and colours, shared by the Mac (AppKit) and Windows (Pillow) renderers.
Coordinates are on a 512 canvas with the origin at the top-left (Pillow's convention);
AppKit callers flip with y' = 512 - y."""

CANVAS = 512
BG_RECT = (24, 24, 488, 488)  # x0, y0, x1, y1
BG_RADIUS = 104
GRADIENT_ANGLE = -60  # degrees, AppKit's NSGradient convention (y up)

THEMES: dict[str, dict] = {
    "indigo": {"bg": ("#4F46E5", "#9333EA"), "design": "wave", "fg": "#FFFFFF", "accent": "#FDE68A"},
    "dark": {"bg": ("#111827", "#1F2937"), "design": "wave", "fg": "#F9FAFB", "accent": "#FB7185"},
    "teal": {"bg": ("#0D9488", "#22D3EE"), "design": "bubble", "fg": "#FFFFFF", "accent": "#0F766E"},
}

BUBBLE_BODY = (96, 122, 416, 362)  # x0, y0, x1, y1
BUBBLE_RADIUS = 80
BUBBLE_TAIL = [(150, 342), (118, 416), (230, 352)]

_WAVE_H = [60, 120, 200, 140, 90, 50]
_BUBBLE_H = [40, 90, 140, 90, 40]


def bars(design: str) -> list[tuple[float, float, float, float]]:
    """Rounded bars as (cx, cy, w, h); the corner radius is w / 2."""
    if design == "wave":
        return [(130 + 44 * i, 256, 26, h) for i, h in enumerate(_WAVE_H)]
    return [(176 + 40 * i, 242, 24, h) for i, h in enumerate(_BUBBLE_H)]


def cursor(design: str) -> list[tuple[float, float, float, float]]:
    """The text cursor (I-beam) of the 'wave' design; the bubble has none."""
    if design != "wave":
        return []
    return [(400, 256, 18, 240), (400, 136, 60, 14), (400, 376, 60, 14)]


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
