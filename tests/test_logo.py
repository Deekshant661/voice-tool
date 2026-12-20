from voicetool import logo


def test_every_theme_is_complete_and_inside_the_canvas():
    for name, t in logo.THEMES.items():
        assert {"bg", "design", "fg", "accent"} <= set(t), name
        for cx, cy, w, h in logo.bars(t["design"]) + logo.cursor(t["design"]):
            assert 0 <= cx - w / 2 and cx + w / 2 <= logo.CANVAS, name
            assert 0 <= cy - h / 2 and cy + h / 2 <= logo.CANVAS, name


def test_bubble_has_no_cursor_and_wave_has_three_parts():
    assert logo.cursor("bubble") == [] and len(logo.cursor("wave")) == 3


def test_hex_rgb():
    assert logo.hex_rgb("#FDE68A") == (253, 230, 138)
