import pytest

from voicetool.config import load_config, set_icon_theme

BASE = '[hotkeys]\ntalk = "ctrl_r"\n\n[appearance]\nicon = "indigo"\n# keep me\n\n[data]\nlogging = true\n'


def _file(tmp_path, text, nl):
    p = tmp_path / "c.toml"
    p.write_bytes(text.replace("\n", nl).encode())
    return p


@pytest.mark.parametrize("nl", ["\n", "\r\n"])
def test_changes_only_the_icon_line_and_keeps_line_endings(tmp_path, nl):
    p = _file(tmp_path, BASE, nl)
    set_icon_theme("dark", p)
    assert p.read_bytes().decode() == BASE.replace('"indigo"', '"dark"').replace("\n", nl)
    assert load_config(p).icon_theme == "dark"
    set_icon_theme("indigo", p)
    assert p.read_bytes().decode() == BASE.replace("\n", nl)
    assert not p.with_suffix(".tmp").exists()


@pytest.mark.parametrize("nl", ["\n", "\r\n"])
def test_section_without_icon_line_and_missing_section(tmp_path, nl):
    p = _file(tmp_path, "[appearance]\n[data]\nlogging = false\n", nl)
    set_icon_theme("dark", p)
    assert load_config(p).icon_theme == "dark" and load_config(p).logging is False
    assert p.read_bytes().count(b"\n") == p.read_bytes().count(nl.encode())
    q = _file(tmp_path, '[data]\nlogging = false\n', nl)
    set_icon_theme("dark", q)
    assert load_config(q).icon_theme == "dark" and load_config(q).logging is False


def test_bad_theme_raises_and_unknown_value_falls_back(tmp_path):
    p = _file(tmp_path, BASE, "\n")
    with pytest.raises(ValueError):
        set_icon_theme("neon", p)
    p.write_text('[appearance]\nicon = "neon"\n')
    assert load_config(p).icon_theme == "indigo"


def test_dashboard_settings_default_and_override(tmp_path):
    p = _file(tmp_path, "", "\n")
    c = load_config(p)
    assert c.target_hours == 10 and c.sync_folder == ""
    p.write_text('[dashboard]\ntarget_hours = 20\nsync_folder = "/x"\n')
    c = load_config(p)
    assert c.target_hours == 20 and c.sync_folder == "/x"
