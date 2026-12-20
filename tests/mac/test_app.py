import runpy
import sys
import types
from pathlib import Path

from voicetool.config import Config
from voicetool.mac import app as mac_app


def test_only_one_copy_can_run(tmp_path):
    lock = tmp_path / "voicetool.lock"
    first = mac_app.acquire_single_instance(lock)
    assert first is not None
    assert mac_app.acquire_single_instance(lock) is None
    first.close()
    assert mac_app.acquire_single_instance(lock) is not None


def test_beeps_play_system_sounds_without_waiting():
    runs = []
    mac_app.beep("start", run=runs.append)
    mac_app.beep("stop", run=runs.append)
    assert runs == [["afplay", "/System/Library/Sounds/Pop.aiff"],
                    ["afplay", "/System/Library/Sounds/Tink.aiff"]]


class Recorder:
    def __init__(self, log):
        self.log = log

    def __getattr__(self, name):
        return lambda *a, **k: self.log.append((name,) + a)


class FakeModels:
    def __init__(self, log, tick_result=True):
        self.log, self.tick_result = log, tick_result
        self.label, self.keep_loaded = "m (Apple GPU)", False
        self.is_loaded = False

    def tick(self):
        self.log.append(("tick",))
        return self.tick_result

    def unload(self):
        self.log.append(("unload",))


class FakeStore:
    def total_bytes(self):
        return 42


def _app(log, tick_result=True):
    pipeline = Recorder(log)
    pipeline.logging = True
    a = mac_app.MacApp(Config(), FakeStore(), FakeModels(log, tick_result), pipeline,
                       bar=Recorder(log), launcher=Recorder(log), listener=Recorder(log),
                       release=lambda: log.append(("release",)), run=log.append)
    return a


class SlowPipeline:
    logging = True

    def __init__(self):
        import threading
        self.finish = threading.Event()
        self.drained = False

    def drain(self, timeout):
        self.finish.wait(5)
        self.drained = True


class FakeBar:
    def __init__(self):
        self.queued, self.stopped, self.states = [], False, []

    def call_soon(self, fn):
        self.queued.append(fn)

    def set_state(self, state):
        self.states.append(state)

    def stop(self):
        self.stopped = True


def test_quit_waits_for_the_dictation_in_progress_however_long_it_takes():
    import time
    log, bar, pipeline = [], FakeBar(), SlowPipeline()
    a = mac_app.MacApp(Config(), FakeStore(), FakeModels(log), pipeline, bar=bar,
                       launcher=Recorder(log), listener=Recorder(log), release=lambda: None)
    a.quit()
    assert ("stop",) in log  # no new dictations
    time.sleep(0.1)
    assert bar.queued == [] and not bar.stopped  # still finishing: the app stays up
    pipeline.finish.set()
    for _ in range(50):
        if bar.queued:
            break
        time.sleep(0.02)
    for fn in bar.queued:
        fn()
    assert pipeline.drained and bar.stopped


def test_restart_waits_only_briefly_for_a_stuck_dictation():
    # Restart is how a frozen tool gets unstuck, so it must not wait like Quit does.
    import time
    log, bar, pipeline = [], FakeBar(), SlowPipeline()
    waits = []
    pipeline.drain = lambda timeout: waits.append(timeout)
    a = mac_app.MacApp(Config(), FakeStore(), FakeModels(log), pipeline, bar=bar,
                       launcher=Recorder(log), listener=Recorder(log), release=lambda: None)
    assert a.restarting is False
    a.restart()
    for _ in range(50):
        if bar.queued:
            break
        time.sleep(0.02)
    for fn in bar.queued:
        fn()
    assert a.restarting and ("stop",) in log
    assert waits == [mac_app.RESTART_WAIT_S] and mac_app.RESTART_WAIT_S <= 15


def test_a_second_launch_says_it_is_already_running(tmp_path, monkeypatch):
    runs = []
    monkeypatch.setattr(mac_app, "LOCK_PATH", tmp_path / "voicetool.lock")
    monkeypatch.setattr(mac_app, "setup_log", lambda path: None)
    held = mac_app.acquire_single_instance(tmp_path / "voicetool.lock")
    import rumps  # noqa: F401  main() imports it first
    mac_app.main(run=runs.append)
    held.close()
    assert runs and runs[0][:2] == ["osascript", "-e"] and "Already running" in runs[0][2]


def test_idle_unload_also_frees_mlx_memory():
    log = []
    _app(log).tick()
    assert log == [("tick",), ("release",), ("check",)]


def test_no_release_when_nothing_was_unloaded():
    log = []
    _app(log, tick_result=False).tick()
    assert log == [("tick",), ("check",)]


def test_unload_now_frees_mlx_memory_off_the_main_thread():
    log = []
    _app(log).unload(wait=True)
    assert log == [("unload",), ("release",)]


def test_menu_actions():
    log = []
    a = _app(log)
    a.open_data()
    a.open_corrections()
    a.toggle_logging()
    a.toggle_keep_loaded()
    assert log[:2] == [["open", str(a.data_dir)], ("open",)]  # Finder, then the window
    assert a.pipeline.logging is False and a.models.keep_loaded is True
    assert a.status() == {"model": "m (Apple GPU)", "bytes": 42, "logging": False,
                          "keep_loaded": True, "dark_icon": False}


def test_python_m_voicetool_starts_the_mac_app(monkeypatch):
    started = []
    fake = types.ModuleType("voicetool.mac.app")
    fake.main = lambda: started.append("mac")
    monkeypatch.setitem(sys.modules, "voicetool.mac.app", fake)
    monkeypatch.setattr(sys, "platform", "darwin")
    runpy.run_module("voicetool", run_name="__main__")
    assert started == ["mac"]


def test_memory_is_not_freed_if_a_dictation_reloaded_the_model_meanwhile():
    log = []
    a = _app(log)
    a.models.is_loaded = True
    a.tick()
    assert log == [("tick",), ("check",)]


def test_every_tick_checks_for_a_stuck_talk_key():
    log = []
    _app(log, tick_result=False).tick()
    assert ("check",) in log


def test_correction_window_starts_from_the_repo_folder(monkeypatch):
    from voicetool.mac import corrections
    calls = []
    monkeypatch.setattr(corrections.subprocess, "Popen", lambda args, **kw: calls.append(kw))
    corrections._spawn()
    assert calls[0]["cwd"] == str(corrections.REPO)


class NoteBar:
    def __init__(self):
        self.notes = []

    def notify(self, msg):
        self.notes.append(msg)


def _icon_app(tmp_path, monkeypatch, applied, path="/x/Voice Tool.app"):
    cfg_file = tmp_path / "c.toml"
    cfg_file.write_text('[appearance]\nicon = "indigo"\n')
    monkeypatch.setattr(mac_app.app_icon, "installed_app_path", lambda: path and Path(path))
    monkeypatch.setattr(mac_app.app_icon, "apply_app_icon", lambda p, t: applied.append((str(p), t)) or True)
    a = _app([])
    a.bar = NoteBar()
    a.config_path = cfg_file
    return a, cfg_file


def test_dark_icon_toggle_saves_applies_and_flips_back(tmp_path, monkeypatch):
    applied = []
    a, cfg_file = _icon_app(tmp_path, monkeypatch, applied)
    a.toggle_dark_icon()
    assert a.status()["dark_icon"] is True and 'icon = "dark"' in cfg_file.read_text()
    a.toggle_dark_icon()
    assert a.status()["dark_icon"] is False and 'icon = "indigo"' in cfg_file.read_text()
    assert applied == [("/x/Voice Tool.app", "dark"), ("/x/Voice Tool.app", "indigo")]
    assert a.bar.notes == []


def test_dark_icon_without_an_installed_app_says_to_rebuild(tmp_path, monkeypatch):
    a, _ = _icon_app(tmp_path, monkeypatch, [], path=None)
    a.toggle_dark_icon()
    assert "make-mac-app.sh" in a.bar.notes[0]


def test_dark_icon_when_config_cannot_be_saved(tmp_path, monkeypatch):
    applied = []
    a, cfg_file = _icon_app(tmp_path, monkeypatch, applied)
    a.config_path = tmp_path / "no-such-dir" / "c.toml"
    a.toggle_dark_icon()
    assert a.bar.notes == ["Could not save the setting; the icon changes for this session only."]
    assert applied == [("/x/Voice Tool.app", "dark")]


def test_dashboard_opens_the_page_in_the_browser(tmp_path, monkeypatch):
    log = []
    monkeypatch.setattr(mac_app.dashboard, "open_dashboard",
                        lambda cfg, opener, data_dir: opener("/p/dashboard.html"))
    a = _app(log)
    a.open_dashboard(wait=True)
    assert log == [["open", "/p/dashboard.html"]]


def test_dashboard_errors_are_reported_not_raised(monkeypatch):
    import sqlite3
    a = _app([])
    a.bar = NoteBar()
    def busy(*args):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(mac_app.dashboard, "open_dashboard", busy)
    a.open_dashboard(wait=True)
    monkeypatch.setattr(mac_app.dashboard, "open_dashboard", lambda *a: 1 / 0)
    a.open_dashboard(wait=True)
    assert a.bar.notes[0] == "Dashboard: database busy, try again."
    assert a.bar.notes[1].startswith("Dashboard failed")


def test_reopen_handler_calls_back_and_registers_with_appkit():
    calls = []
    handler = mac_app.install_reopen_handler(lambda: calls.append("reopen"))
    handler.handle_withReply_(None, None)
    assert calls == ["reopen"]


def test_restart_relaunches_itself_and_frees_the_lock_first():
    # rumps quit exits the process, so the relaunch must happen in the restart path itself.
    import time
    log, bar = [], FakeBar()
    a = mac_app.MacApp(Config(), FakeStore(), FakeModels(log), SlowPipeline(), bar=bar,
                       launcher=Recorder(log), listener=Recorder(log), release=lambda: None)
    class Lock:
        def close(self): log.append("lock closed")
    a.lock = Lock()
    a.relaunch = lambda: log.append("relaunch")
    a.pipeline.drain = lambda t: None
    a.restart()
    for _ in range(50):
        if bar.queued:
            break
        time.sleep(0.02)
    for fn in bar.queued:
        fn()
    assert log[-2:] == ["lock closed", "relaunch"] and not bar.stopped
