import json
import os
import threading

APP_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "Jemper")
SETTINGS_FILE = os.path.join(APP_DIR, "settings.json")

os.makedirs(APP_DIR, exist_ok=True)

DEFAULTS = {
    "theme": "Midnight",
    "accent_hex": "",
    "card_size": "Medium",
    "radius": "Rounded",
    "ui_scale": "100%",
    "show_hero": True,
    "language": "en",
    "wallpaper_path": "",
    "wallpaper_opacity": 50,
    "discord_activity": False,
    "discord_client_id": "",
    "always_on_top": False,
    "show_studio": False,
    "github_repo": "",
    "skipped_update": "",
    "release_seen": {},
    "detected": {},
    "roblox_path": "",
    "minecraft_launcher": "",
    "minecraft_dir": "",
    "steam_path": "",
    "bloxtrap_path": "",
    "custom_art": {},
    "last_played": {},
    "favorites": [],
    "sort": "name",
    "accent": "Blue",
    "check_updates": True,
    "minimize_on_launch": False,
    "confirm_close_game": False,
    "hide_missing_launchers": False,
}

_lock = threading.RLock()
_cache = None


def _load_from_disk() -> dict:
    merged = dict(DEFAULTS)
    if not os.path.exists(SETTINGS_FILE):
        return merged
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            merged.update(data)
    except (json.JSONDecodeError, OSError):
        pass
    return merged


def _write(data: dict) -> None:
    tmp = SETTINGS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, SETTINGS_FILE)


def load() -> dict:
    global _cache
    with _lock:
        if _cache is None:
            _cache = _load_from_disk()
        return dict(_cache)


def save(data: dict) -> None:
    global _cache
    with _lock:
        _cache = dict(data)
        _write(_cache)


def get(key, default=None):
    return load().get(key, default)


def set(key, value) -> None:
    with _lock:
        data = load()
        data[key] = value
        save(data)
