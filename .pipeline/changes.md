# Changes: branch `dashboard-and-logo` (from main, not pushed)

## Commits (oldest first)
- Ignore .pipeline
- New wave-and-cursor logo with indigo and dark themes; config for icon, target hours, sync folder
- Add offline dashboard: stats from SQLite, sync-folder totals, static HTML
- Mac launcher embeds Python so macOS sees Voice Tool; restart goes back through the app
- Mac menu: Dark icon and Dashboard items; reopen opens Recent Dictations
- Windows tray: Dark icon and Dashboard items; second launch opens Recent Dictations
- README: logo, Dark icon, Dashboard, sync folder, reopen, permissions after rebuild

## Files
- voicetool/logo.py (new): shared geometry/colours. voicetool/assets/logo_{indigo,dark,teal}.png (new): reference renders.
- voicetool/mac/icon.py: AppKit drawing from logo.py; save_icns(theme); apply_app_icon; installed_app_path.
- voicetool/win/icon.py: Pillow drawing (numpy gradient, 2x supersample); save_ico(theme); refresh_shortcut_icons.
- voicetool/config.py (CRLF kept): icon_theme/target_hours/sync_folder, set_icon_theme, unknown icon -> indigo.
- config.toml (CRLF kept), config.mac.toml: [appearance], [dashboard].
- voicetool/dashboard.py (new): everything in the spec; stdlib only.
- voicetool/relaunch.py: on Mac, restart execs the bundle launcher when running from a .app.
- scripts/make-mac-app.sh: embedded-Python launcher, venv self-check, icon theme, NSHighResolutionCapable.
- voicetool/mac/menubar.py, mac/app.py: Dark icon + Dashboard, status dark_icon, install_reopen_handler.
- voicetool/win/tray.py, app.py (CRLF kept): same items; REOPEN_EVENT, signal_running_instance, listen_for_reopen.
- scripts/install-shortcut.ps1: ico drawn in configured theme.
- README.md: docs. Tests: new test_logo/test_dashboard/test_appearance; updated test_shortcut, test_tray, test_app (CRLF kept), test_relaunch, mac/test_app, mac/test_menubar, mac/test_app_bundle.

## Results
`pytest -q`: 182 passed, 4 skipped. `pytest -q -m mac`: 5 passed. CRLF verified with `file` on app.py, test_app.py, config.py, config.toml.
Not runnable on this Mac (conftest skips them): tests/test_tray.py, tests/test_app.py incl. the `win`-marked reopen test, tests/test_shortcut.py via pytest. I ran the Pillow icon test body by hand (Pillow in a scratch dir) and it passed; the tray/app Windows edits are unexecuted, review them on the Windows box.

## Deviations from the spec (please read)
1. **Executable is named `Voice Tool`, not `voicetool`** (Contents/MacOS/Voice Tool, CFBundleExecutable "Voice Tool"). Measured: with `voicetool`, System Events lists the process as "voicetool" (LaunchServices already says "Voice Tool"); renaming makes `osascript ... name of every process` return "Voice Tool", which is done-criterion 3. The e2e greps for `MacOS/voicetool` must become `MacOS/Voice Tool`. Bundle id, signature flow and TCC identity logic are unchanged.
2. Launcher passes extra argv straight to Python (`"Voice Tool" -c ...`), and only redirects output to launcher.log when run with no arguments. Needed for the build's venv self-check and tests (spec's check command assumed this).
3. `data-stat="seconds"` is formatted `%.1f` (matches `round(sum,1)` from sqlite), not full float precision. Extra stat `data-stat="storage"`.
4. e2e step 7 "`grep -c http dashboard.html` -> 0" cannot be 0: the mandated CSP meta contains `http-equiv`. There are no external URLs; grep for `https\?://` instead (0).
5. `relaunch()` takes an optional `bundle=` argument (test injection). `open_dashboard()` takes optional `data_dir`, `path`, `now`. `read_sync_folder` also warns when the folder is missing. `install_reopen_handler` passes the selector as bytes (PyObjC requirement).
6. Old test `test_macos_really_opens_the_app_and_it_starts_the_tool` (fake python script as the interpreter) cannot work with an embedded launcher; replaced with a mac test that opens a built app via LaunchServices (`open -n --args -c`) and asserts the main bundle is Voice Tool.app.
7. Windows `refresh_shortcut_icons` only runs `ie4uinit.exe -show` (toggle code calls save_ico first, as in the spec's toggle block).

## Verified by hand (scratch copies only; installed app and running tool untouched)
- Built app in a scratch dir: codesign OK, launcher prints venv prefix; LaunchServices lists it as "Voice Tool" with bundle id com.deekshant661.voicetool; System Events name "Voice Tool".
- Real reopen: scratch app running `install_reopen_handler`, then `open` on it again -> handler fired once, still one process.
- Dashboard rendered from the real DB into a scratch file: 706 / 5604.2 / 43 equals the sqlite3 query.
- Windows renders of indigo/dark/teal icons checked visually (Pillow).

## Left for the e2e step
Install/rebuild the real app, re-grant 3 permissions, Dark icon via Finder custom icon on the real bundle, real dictation after rebuild, double-click reopen on the installed app, Windows items.

## Round 2 (review + security fixes)
- review #1: `read_sync_folder` lists with `os.scandir`, so PermissionError now warns; strict xfail removed.
- security M1: `_num` rejects non-finite values; OverflowError added to the skip tuple. Tests: 1e999 and 10**400 skipped with a warning.
- security L1: only regular, non-symlink `*.json` files are read (FIFO test with os.mkfifo).
- security L3: `ie4uinit.exe` called via `%SystemRoot%\System32` (fallback `C:\Windows`); test updated (unexecuted on Windows here).
- security L5: make-mac-app.sh exits with a clear message if repo or python path contains `"` or `\` (checked by hand).
- review #2: README Accessibility sentence is its own paragraph again.
- Tests: `pytest -q` 197 passed, 4 skipped; `-m mac` 5 passed.

### Known limits (accepted)
- L2: sync folder is trusted-writers-only; summaries are unauthenticated.
- L4: launcher honours inherited PYTHON* env vars and forwards argv; no privilege boundary (runs as the user).
- L6: launcher log is 0644 and follows symlinks; ad-hoc codesign without hardened runtime (by design); other minor items as listed in security.md.

## Round 3
- Cause: rumps.quit_application() -> NSApplication.terminate_ exits the process, so the `if app.restarting: relaunch()` after bar.start() never ran.
- `voicetool/mac/app.py`: `MacApp.restart()` now stops the listener, drains (RESTART_WAIT_S) on a thread, then on the main thread `_relaunch()` closes the single-instance lock fd (flock freed before exec), logs "restarting", and calls `relaunch()` (execv of the bundle launcher, keeps TCC identity). main() sets `app.lock` and `app.relaunch`. Without a relaunch hook it falls back to a plain stop. The post-bar.start() fallback is left in, harmless.
- Reopen handler now logs "reopen: opening recent dictations".
- Tests (`tests/mac/test_app.py`): restart no longer expects bar.stop; new test asserts lock closed then relaunch called, with no code after the run loop. Not tested: a real execv on the installed app (not touched).
