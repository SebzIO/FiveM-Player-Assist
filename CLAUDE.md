# FiveM Player Assist

A Windows desktop application that monitors GTA RP (FiveM) in-game chat logs and triggers configurable sound alerts based on detection rules (private messages, name mentions, custom regex patterns).

## Tech Stack

- **Language:** Python 3.13+
- **GUI:** PySide6 (Qt6) - primary UI in `ui/qt_gui.py`; legacy Tkinter UI in `ui/gui.py`
- **Audio:** pygame with Windows MCI fallback
- **Packaging:** PyInstaller for standalone Windows executables
- **CI:** GitHub Actions (`release.yml`) builds and uploads release zips

## Project Structure

```
main.py                  # Entry point: CLI (--console) or GUI
config/app_config.py     # Dataclass-based config, JSON persistence
detections/linehandler.py # Detection engine, rule matching, sound playback
filehandler/fivem_chat.py # GTAW Assistant session file watcher (polling generator)
filehandler/fivem_live.py # Live FiveM NUI DevTools reader
ui/qt_gui.py             # Primary PySide6 GUI
sounds/                  # Bundled .wav alert sounds
build_exe.ps1            # Local build script
fivem_player_assist.spec  # PyInstaller spec
```

## Key Patterns

- **Config:** `AppConfig` dataclass saved to `app_config.json` via `load_config()`/`save_config()`. Config auto-saves on load to fill defaults.
- **Detection rules:** Three types: `contains` (substring), `mention` (word-boundary name match excluding speaker), `regex` (with flags). Each has cooldown, volume, category.
- **File watching:** `watch_fivem_chat()` is a polling generator (0.5s) that reads GTAW Assistant's `current-session.txt` and yields new chat lines via overlap diffing.
- **Threading:** Watcher runs in a `QThread` (Qt GUI) or daemon `Thread` (Tkinter/console). Uses `threading.Event` for clean shutdown.
- **Translations:** UI text goes through `tr("English text", name=value)` from `ui/i18n.py`; catalogs live in `ui/locales/<language>.py` (es, fr, pt_BR, ro, tr) keyed by the English text. `config.language` is `"auto"` (Windows display language) or a code; changing it restarts the app. Add every new `tr()` text to all catalogs: a test fails on any missing or unused entry. Detection engine log lines stay English (the log-file filter matches their prefixes).
- **Audio fallback:** Tries pygame first, falls back to Windows MCI (`ctypes.windll.winmm`).
- **Frozen detection:** Uses `sys.frozen` / `sys._MEIPASS` to resolve resource paths in PyInstaller builds.

## Build & Run

```bash
# Development
python main.py              # Launch Qt GUI
python main.py --console    # Console mode
python main.py --debug      # Verbose logging

# Build executable
pip install -r requirements.txt
powershell ./build_exe.ps1
```

## Version

- `APP_VERSION` is defined in `config/app_config.py`

## Notes

- Windows-only (uses `ctypes.windll`, `os.startfile`)
- Tests: `python -m unittest discover tests`
- Pushing app changes to `main` publishes a release
