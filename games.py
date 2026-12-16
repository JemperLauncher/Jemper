import os
import time
from dataclasses import dataclass, field

import finders
import library
import minecraft


@dataclass
class Game:
    id: str
    kind: str
    name: str
    subtitle: str = ""
    installed: bool = True
    appid: str = ""
    path: str = ""
    extra: dict = field(default_factory=dict)


def fmt_size(n):
    if not n:
        return ""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024


def fmt_date(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts)) if ts else ""


def launcher_games(show_studio=False):
    out = []
    p = finders.get("roblox")
    out.append(Game("roblox", "roblox", "Roblox", "Installed" if p else "Not detected", bool(p), path=p or ""))
    if show_studio:
        s = finders.get("studio")
        out.append(Game("studio", "studio", "Roblox Studio", "Installed" if s else "Not detected",
                        bool(s), path=s or ""))
    m = finders.get("minecraft")
    out.append(Game("minecraft", "minecraft", "Minecraft", "Installed" if m else "Not detected",
                    bool(m), path=m or ""))
    return out


def steam_games(games_dict, sort="name"):
    out = []
    for appid, info in games_dict.items():
        size = fmt_size(info.get("size", 0))
        out.append(Game(f"steam:{appid}", "steam", info.get("name") or f"App {appid}",
                        "Steam" + (f" · {size}" if size else ""), True, appid=str(appid),
                        path=info.get("install_dir") or info.get("exe") or "", extra=info))
    if sort == "recent":
        out.sort(key=lambda g: -g.extra.get("last_updated", 0))
    elif sort == "size":
        out.sort(key=lambda g: -g.extra.get("size", 0))
    else:
        out.sort(key=lambda g: g.name.lower())
    return out


def custom_games():
    out = []
    for e in library.load_games():
        appid = e.steam_appid if e.steam_appid not in ("", "-") else ""
        out.append(Game(f"custom:{e.name}|{e.target}", "custom", e.name,
                        {"exe": "Program", "folder": "Folder", "shortcut": "Shortcut"}.get(e.kind, e.kind),
                        True, appid=appid, path=e.target, extra={"entry": e}))
    return out


def folder_of(game):
    p = game.path
    if game.kind == "minecraft":
        return minecraft.get_dir()
    if not p or "://" in p or p.startswith("appx:"):
        return ""
    return p if os.path.isdir(p) else os.path.dirname(p)
