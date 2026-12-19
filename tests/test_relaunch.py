import sys

from voicetool import relaunch


def test_command_starts_the_same_python_with_the_module():
    assert relaunch.command() == [sys.executable, "-m", "voicetool"]


def test_mac_replaces_this_process_so_it_keeps_its_permissions():
    calls = []
    relaunch.relaunch(platform="darwin", execv=lambda exe, args: calls.append(("exec", exe, args)),
                      popen=lambda *a, **k: calls.append(("popen",)),
                      chdir=lambda d: calls.append(("cd", d)))
    assert calls == [("cd", relaunch.REPO), ("exec", sys.executable, relaunch.command())]


def test_windows_starts_a_detached_copy_from_the_repo():
    calls = []
    relaunch.relaunch(platform="win32", execv=lambda *a: calls.append(("exec",)),
                      popen=lambda args, **k: calls.append((args, k)), chdir=lambda d: None)
    assert calls == [(relaunch.command(), {"cwd": relaunch.REPO,
                                           "creationflags": relaunch.DETACHED})]


def test_repo_is_the_folder_holding_the_package():
    assert (relaunch.REPO / "voicetool" / "__main__.py").is_file()
