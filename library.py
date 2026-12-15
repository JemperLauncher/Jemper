import os
import json
from dataclasses import dataclass, asdict, fields
from typing import List

from settings import APP_DIR

LIBRARY_FILE = os.path.join(APP_DIR, "library.json")


@dataclass
class GameEntry:
    name: str
    kind: str
    target: str
    steam_appid: str = ""


_FIELDS = {f.name for f in fields(GameEntry)}


def _load_raw() -> List[dict]:
    if not os.path.exists(LIBRARY_FILE):
        return []
    try:
        with open(LIBRARY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def _save_raw(entries: List[dict]) -> None:
    tmp = LIBRARY_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False, indent=2)
    os.replace(tmp, LIBRARY_FILE)


def load_games() -> List[GameEntry]:
    out = []
    for e in _load_raw():
        try:
            out.append(GameEntry(**{k: v for k, v in e.items() if k in _FIELDS}))
        except TypeError:
            continue
    return out


def add_game(entry: GameEntry) -> None:
    entries = _load_raw()
    entries.append(asdict(entry))
    _save_raw(entries)


def remove_game(name: str, target: str) -> None:
    entries = [e for e in _load_raw() if not (e.get("name") == name and e.get("target") == target)]
    _save_raw(entries)


def update_game(name: str, target: str, **changes) -> None:
    entries = _load_raw()
    for e in entries:
        if e.get("name") == name and e.get("target") == target:
            e.update({k: v for k, v in changes.items() if k in _FIELDS})
            break
    _save_raw(entries)


def kind_for_target(target: str) -> str:
    if "://" in target or target.startswith(("com.epicgames.launcher:", "roblox-player:")):
        return "shortcut"
    if os.path.isdir(target):
        return "folder"
    return "exe"
