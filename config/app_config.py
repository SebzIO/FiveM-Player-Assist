"""Persistent configuration for the FiveM Player Assist app."""
from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from uuid import uuid4


def _app_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _is_installed_build() -> bool:
    if not getattr(sys, "frozen", False):
        return False

    app_dir = _app_base_dir()
    for env_name in ("ProgramFiles", "ProgramFiles(x86)"):
        raw_root = os.environ.get(env_name, "").strip()
        if not raw_root:
            continue
        try:
            if app_dir.is_relative_to(Path(raw_root).resolve()):
                return True
        except (OSError, ValueError):
            continue
    return False


def _data_base_dir() -> Path:
    if _is_installed_build():
        local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
        if local_app_data:
            return Path(local_app_data).resolve() / "FiveM Player Assist"
    return _app_base_dir()


def _resource_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        executable_dir = Path(sys.executable).resolve().parent
        internal_dir = executable_dir / "_internal"
        if internal_dir.exists():
            return internal_dir

    bundle_dir = getattr(sys, "_MEIPASS", None)
    if bundle_dir:
        return Path(bundle_dir).resolve()
    return Path(__file__).resolve().parent.parent


APP_DIR = _data_base_dir()
INSTALL_DIR = _app_base_dir()
RESOURCE_DIR = _resource_base_dir()
CONFIG_FILE = APP_DIR / "app_config.json"
DEFAULT_FIVEM_SESSION_PATH = str(Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "GTAW-Log-Parser-FiveM" / "current-session.txt")
APP_NAME = "FiveM Player Assist"
SOURCE_APP_VERSION = "1.2.0"


def _load_build_metadata() -> dict[str, str]:
    metadata_path = RESOURCE_DIR / "build_metadata.json"
    if not metadata_path.exists():
        return {}

    try:
        raw_metadata = json.loads(metadata_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}

    return {str(key): str(value) for key, value in raw_metadata.items() if value not in (None, "")}


BUILD_METADATA = _load_build_metadata()
APP_VERSION = BUILD_METADATA.get("version", SOURCE_APP_VERSION)
# Release builds record the repository they were built from, so updates come from there.
GITHUB_REPOSITORY = BUILD_METADATA.get("repository", "SebzIO/RAGE-Player-Assist")
GITHUB_RELEASES_URL = f"https://github.com/{GITHUB_REPOSITORY}/releases"
GITHUB_LATEST_RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases/latest"
GITHUB_RELEASES_API = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases"


@dataclass
class DetectionConfig:
    id: str
    name: str
    category: str
    rule_type: str
    pattern: str = ""
    enabled: bool = True
    sound_path: str = ""
    log_message: str = ""
    cooldown_seconds: float = 0.0
    volume_percent: int = 100
    regex_case_sensitive: bool = False
    regex_multiline: bool = False
    regex_dotall: bool = False


@dataclass
class CategoryOverride:
    category: str
    muted: bool = False
    use_volume_override: bool = False
    volume_percent: int = 100


@dataclass
class AppConfig:
    mention_name: str = ""
    global_mute: bool = False
    theme: str = "Latte Light"
    language: str = "auto"  # "auto" follows the Windows display language; otherwise a code from ui.i18n.LANGUAGE_NAMES
    close_to_tray_on_close: bool = True
    start_watcher_on_launch: bool = False
    file_logging_enabled: bool = False
    log_directory: str = ""
    log_debug_to_file: bool = False
    # FiveM / GTAW integration
    fivem_session_path: str = DEFAULT_FIVEM_SESSION_PATH
    fivem_use_live_nui: bool = False  # if true, pull directly from FiveM NUI WS (127.0.0.1:13172) instead of file-tail
    fivem_live_poll_interval: float = 0.5
    category_overrides: list[CategoryOverride] = field(default_factory=list)
    detections: list[DetectionConfig] = field(default_factory=list)


def _default_detections() -> list[DetectionConfig]:
    sounds_dir = RESOURCE_DIR / "sounds"
    return [
        DetectionConfig(
            id=uuid4().hex,
            name="Private Message",
            category="Messages",
            rule_type="contains",
            pattern="(( pm from (",
            sound_path=str(sounds_dir / "incomingpm.wav"),
            log_message="PM detected line",
            cooldown_seconds=2.0,
            volume_percent=100,
            regex_case_sensitive=False,
            regex_multiline=False,
            regex_dotall=False,
        ),
        DetectionConfig(
            id=uuid4().hex,
            name="Mention",
            category="Messages",
            rule_type="mention",
            sound_path=str(sounds_dir / "mentioned.wav"),
            log_message="Mention detected line",
            cooldown_seconds=2.0,
            volume_percent=100,
            regex_case_sensitive=False,
            regex_multiline=False,
            regex_dotall=False,
        ),
    ]


def default_config() -> AppConfig:
    return AppConfig(detections=_default_detections())


def default_logs_directory() -> Path:
    return APP_DIR / "Logs"


def build_stamp() -> str:
    metadata_stamp = BUILD_METADATA.get("built_at_utc")
    if metadata_stamp:
        return metadata_stamp

    reference_path = Path(sys.executable) if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent / "main.py"
    try:
        modified = datetime.fromtimestamp(reference_path.stat().st_mtime)
        return modified.strftime("%Y-%m-%d %H:%M")
    except OSError:
        return "Unknown"


def build_details() -> list[str]:
    details: list[str] = []

    release_tag = BUILD_METADATA.get("release_tag")
    if release_tag:
        details.append(f"Release tag: {release_tag}")

    commit_sha = BUILD_METADATA.get("commit_sha")
    if commit_sha:
        details.append(f"Commit: {commit_sha}")

    return details


def _import_legacy_config(config_path: Path) -> None:
    """Carry settings over from installs made before the app was renamed."""
    legacy_path = config_path.parent.parent / "RAGE Player Assist" / config_path.name
    if _is_installed_build() and legacy_path.exists():
        config_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(legacy_path, config_path)


def load_config(config_path: Path = CONFIG_FILE) -> AppConfig:
    if not config_path.exists():
        _import_legacy_config(config_path)

    if config_path.exists():
        try:
            config = parse_config(json.loads(config_path.read_text(encoding="utf-8-sig")))
        except (ValueError, TypeError, AttributeError):
            # Keep the unreadable file for recovery and start fresh.
            os.replace(config_path, config_path.with_suffix(".corrupt.json"))
            config = default_config()
    else:
        config = default_config()

    save_config(config, config_path)
    return config


def parse_config(data: dict) -> AppConfig:
    """Build a config from JSON data. Raises ValueError, TypeError or AttributeError if it is malformed."""
    detections = [
        DetectionConfig(
            id=item.get("id", uuid4().hex),
            name=item.get("name", "Unnamed Detection"),
            category=item.get("category", "General"),
            rule_type=item.get("rule_type", "contains") if item.get("rule_type", "contains") in {"contains", "mention", "regex"} else "contains",
            pattern=item.get("pattern", ""),
            enabled=item.get("enabled", True),
            sound_path=_resolve_sound_path(item.get("sound_path", "")),
            log_message=item.get("log_message", ""),
            cooldown_seconds=_coerce_cooldown(item.get("cooldown_seconds", 0.0)),
            volume_percent=_coerce_volume(item.get("volume_percent", 100)),
            regex_case_sensitive=bool(item.get("regex_case_sensitive", False)),
            regex_multiline=bool(item.get("regex_multiline", False)),
            regex_dotall=bool(item.get("regex_dotall", False)),
        )
        for item in data.get("detections", [])
    ]
    category_overrides = [
        CategoryOverride(
            category=str(item.get("category", "General")),
            muted=bool(item.get("muted", False)),
            use_volume_override=bool(item.get("use_volume_override", False)),
            volume_percent=_coerce_volume(item.get("volume_percent", 100)),
        )
        for item in data.get("category_overrides", [])
    ]

    # FiveM fields with migration: old configs auto-fill defaults
    raw_fivem_path = data.get("fivem_session_path", "")
    if not str(raw_fivem_path).strip():
        # if file exists at default, use it; else leave default
        raw_fivem_path = DEFAULT_FIVEM_SESSION_PATH

    return AppConfig(
        mention_name=data.get("mention_name", ""),
        global_mute=bool(data.get("global_mute", False)),
        theme=str(data.get("theme", "Latte Light")),
        language=str(data.get("language", "auto") or "auto"),
        close_to_tray_on_close=bool(data.get("close_to_tray_on_close", True)),
        start_watcher_on_launch=bool(data.get("start_watcher_on_launch", False)),
        file_logging_enabled=bool(data.get("file_logging_enabled", False)),
        log_directory=str(data.get("log_directory", "")),
        log_debug_to_file=bool(data.get("log_debug_to_file", False)),
        fivem_session_path=str(raw_fivem_path or DEFAULT_FIVEM_SESSION_PATH),
        fivem_use_live_nui=bool(data.get("fivem_use_live_nui", False)),
        fivem_live_poll_interval=max(0.1, min(5.0, float(data.get("fivem_live_poll_interval", 0.5) or 0.5))),
        category_overrides=category_overrides,
        detections=detections if "detections" in data else _default_detections(),
    )


def save_config(config: AppConfig, config_path: Path = CONFIG_FILE) -> None:
    payload = asdict(config)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    # Write then swap, so an interrupted save cannot leave a half-written config.
    temp_path = config_path.with_name(config_path.name + ".tmp")
    temp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(temp_path, config_path)


def _coerce_cooldown(value: object) -> float:
    try:
        return max(0.0, float(value or 0.0))
    except (TypeError, ValueError):
        return 0.0


def _coerce_volume(value: object) -> int:
    try:
        return max(0, min(100, int(float(value))))
    except (TypeError, ValueError):
        return 100


def _resolve_sound_path(value: object) -> str:
    raw_path = str(value or "").strip()
    if not raw_path:
        return ""

    path = Path(raw_path)
    if path.exists():
        return str(path)

    bundled_candidate = RESOURCE_DIR / "sounds" / path.name
    if bundled_candidate.exists():
        return str(bundled_candidate)

    app_candidate = INSTALL_DIR / "_internal" / "sounds" / path.name
    if app_candidate.exists():
        return str(app_candidate)

    return raw_path
