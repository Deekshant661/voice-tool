import json
import os
import re
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import pytest

from voicetool import dashboard
from voicetool.config import Config, load_config, set_icon_theme
from tests.test_dashboard import NOW, ROWS, good, make_store

ROOT = Path(__file__).resolve().parent.parent


def test_wrong_version_and_bad_json_are_skipped_not_fatal(tmp_path):
    for name, body in {"v2": json.dumps({**good("v2"), "version": 2}), "nul": "null", "list": "[1]",
                       "deep": "[" * 50000, "bool": json.dumps({**good("b"), "seconds": True}),
                       "badday": json.dumps({**good("bd"), "per_day": {"nope": 5}})}.items():
        (tmp_path / f"{name}.json").write_text(body)
    got, warns = dashboard.read_sync_folder(str(tmp_path), "me")
    assert [g["device"] for g in got] == ["bd"] and got[0]["per_day"] == {}  # bad day key dropped
    text = " ".join(warns)
    for name in ("v2", "nul", "list", "deep", "bool"):
        assert f"Skipped {name}.json" in text


def test_two_other_devices_with_same_name_second_is_skipped(tmp_path):
    (tmp_path / "a.json").write_text(json.dumps(good("pc")))
    (tmp_path / "b.json").write_text(json.dumps(good("pc")))
    got, warns = dashboard.read_sync_folder(str(tmp_path), "me")
    assert len(got) == 1 and "b.json: duplicate device name" in warns[0]


def test_sync_path_is_a_file_and_too_many_files(tmp_path):
    f = tmp_path / "f"
    f.write_text("x")
    assert "not a folder" in dashboard.read_sync_folder(str(f), "me")[1][0]
    for i in range(dashboard.MAX_FILES + 5):
        (tmp_path / f"d{i:03}.json").write_text("{")
    (tmp_path / "f").unlink()
    _, warns = dashboard.read_sync_folder(str(tmp_path), "me")
    assert "only the first 200" in warns[0]


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="POSIX permissions")
def test_unreadable_sync_folder_warns(tmp_path):
    d = tmp_path / "sync"
    d.mkdir()
    (d / "x.json").write_text(json.dumps(good("x")))
    d.chmod(0o000)
    try:
        got, warns = dashboard.read_sync_folder(str(d), "me")
        assert got == [] and warns
    finally:
        d.chmod(0o700)


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="POSIX permissions")
def test_unwritable_sync_folder_warns_and_page_still_builds(tmp_path):
    d = tmp_path / "sync"
    d.mkdir()
    d.chmod(0o500)  # readable, not writable
    try:
        m = dashboard.build(Config(sync_folder=str(d)), tmp_path / "data", NOW)
        assert any("Could not write" in w for w in m["warnings"]) and len(m["devices"]) == 1
    finally:
        d.chmod(0o700)


def test_device_name_is_sanitised(monkeypatch):
    monkeypatch.setattr(dashboard.socket, "gethostname", lambda: "Dee's Mac <1>.local")
    assert dashboard.device_name() == "Dee_s_Mac__1_"
    monkeypatch.setattr(dashboard.socket, "gethostname", lambda: "")
    assert dashboard.device_name() == "device"


def test_own_device_name_collision_never_overwrites_foreign_data(tmp_path):
    (tmp_path / "d").mkdir()
    make_store(tmp_path / "d", ROWS)
    sync = tmp_path / "s"
    sync.mkdir()
    me = dashboard.device_name()
    (sync / "other.json").write_text(json.dumps(good(me, 999)))  # foreign file claiming our name
    m = dashboard.build(Config(sync_folder=str(sync)), tmp_path / "d", NOW)
    assert len(m["devices"]) == 1 and m["total"]["seconds"] == 7300
    assert any("duplicate device name" in w for w in m["warnings"])


def test_numbers_match_sqlite_directly(tmp_path):
    make_store(tmp_path, ROWS)
    n, secs, corr = sqlite3.connect(tmp_path / "dictations.db").execute(
        "SELECT COUNT(*), SUM(duration_s), SUM(corrected_text IS NOT NULL AND corrected_text != '')"
        " FROM dictations").fetchone()
    page = dashboard.render(dashboard.build(Config(), tmp_path, NOW))
    assert f'data-stat="dictations">{n}<' in page and f'data-stat="seconds">{secs:.1f}<' in page
    assert f'data-stat="corrected">{corr}<' in page


def test_page_has_no_external_urls_and_escapes_device_names(tmp_path):
    sync = tmp_path / "s"
    sync.mkdir()
    (sync / "e.json").write_text(json.dumps(good('"><img src=x onerror=alert(1)>')))
    (tmp_path / "d").mkdir()
    out = tmp_path / "o.html"
    dashboard.open_dashboard(Config(sync_folder=str(sync), target_hours=1), lambda p: None, tmp_path / "d", out, NOW)
    page = out.read_text()
    assert not re.search(r"https?://", page)
    assert "<img" not in page and "&lt;img" in page
    assert "<script" not in page and "src=" not in page.replace("src=x", "")


def test_progress_bar_caps_at_100_when_target_exceeded(tmp_path):
    make_store(tmp_path, ROWS)  # ~2 h
    page = dashboard.render(dashboard.build(Config(target_hours=1), tmp_path, NOW))
    assert "width:100.0%" in page and "100%" in page


def test_missing_audio_is_reported_on_the_page(tmp_path):
    make_store(tmp_path, ROWS)
    assert "1 audio file(s) are missing" in dashboard.render(dashboard.build(Config(), tmp_path, NOW))


@pytest.mark.parametrize("name", ["config.toml", "config.mac.toml"])
def test_shipped_config_roundtrip_keeps_every_other_line(tmp_path, name):
    p = tmp_path / name
    shutil.copy(ROOT / name, p)
    before = p.read_bytes()
    nl = b"\r\n" if b"\r\n" in before else b"\n"
    set_icon_theme("dark", p)
    assert load_config(p).icon_theme == "dark"
    after = p.read_bytes()
    assert after.count(b"\n") == after.count(nl) == before.count(b"\n")
    set_icon_theme("indigo", p)
    assert p.read_bytes() == before  # toggle round trip is byte-identical


def test_nonfinite_and_huge_numbers_are_skipped_with_a_warning(tmp_path):
    (tmp_path / "a.json").write_text(json.dumps(good("a")).replace('"seconds": ', '"seconds": 1e999, "x": '))
    bad = good("b")
    (tmp_path / "b.json").write_text(json.dumps(bad).replace(str(bad["dictations"]), "1" + "0" * 400, 1))
    (tmp_path / "c.json").write_text(json.dumps(good("c")))
    got, warns = dashboard.read_sync_folder(str(tmp_path), "me")
    assert [s["device"] for s in got] == ["c"]
    assert len(warns) == 2


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX fifo")
def test_fifo_named_json_is_skipped_not_read(tmp_path):
    os.mkfifo(tmp_path / "f.json")
    (tmp_path / "c.json").write_text(json.dumps(good("c")))
    got, _ = dashboard.read_sync_folder(str(tmp_path), "me")
    assert [s["device"] for s in got] == ["c"]
