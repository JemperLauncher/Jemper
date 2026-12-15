import os
import sys
import glob
import time
import platform
import subprocess

import diskutils
import settings

IS_WINDOWS = platform.system() == "Windows"
APPX_MINECRAFT = "Microsoft.4297127D64EC6_8wekyb3d8bbwe"


def _lad():
    return os.environ.get("LOCALAPPDATA", "")


def _exists(p):
    return bool(p) and (os.path.exists(p) or str(p).startswith("appx:"))


def _newest(paths):
    paths = [p for p in paths if os.path.exists(p)]
    return max(paths, key=os.path.getmtime) if paths else None


def _roblox_version_roots():
    roots = [
        os.path.join(_lad(), "Roblox", "Versions"),
        os.path.join(_lad(), "Bloxstrap", "Versions"),
        os.path.join(_lad(), "Fishstrap", "Versions"),
        os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Roblox", "Versions"),
    ]
    return [r for r in roots if r and os.path.isdir(r)]


def _find_in_versions(exe_name):
    found = []
    for root in _roblox_version_roots():
        found += glob.glob(os.path.join(root, "*", exe_name))
    return _newest(found)


def quick_roblox():
    return _find_in_versions("RobloxPlayerBeta.exe") if IS_WINDOWS else None


def quick_studio():
    return _find_in_versions("RobloxStudioBeta.exe") if IS_WINDOWS else None


def quick_bloxstrap():
    saved = settings.get("bloxtrap_path", "")
    if saved:
        for name in ("Bloxstrap.exe", "Fishstrap.exe"):
            p = os.path.join(saved, name)
            if os.path.exists(p):
                return p
    for folder, exe in (("Bloxstrap", "Bloxstrap.exe"), ("Fishstrap", "Fishstrap.exe")):
        p = os.path.join(_lad(), folder, exe)
        if os.path.exists(p):
            return p
    return None


def quick_minecraft():
    if not IS_WINDOWS:
        for p in ("/usr/bin/minecraft-launcher", "/opt/minecraft-launcher/minecraft-launcher",
                  os.path.expanduser("~/.local/bin/minecraft-launcher")):
            if os.path.exists(p):
                return p
        return None
    pf86, pf = os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", "")
    for c in (
        os.path.join(pf86, "Minecraft Launcher", "MinecraftLauncher.exe"),
        os.path.join(pf, "Minecraft Launcher", "MinecraftLauncher.exe"),
        r"C:\XboxGames\Minecraft Launcher\Content\Minecraft.exe",
        os.path.join(os.environ.get("APPDATA", ""), ".minecraft", "MinecraftLauncher.exe"),
    ):
        if c and os.path.exists(c):
            return c
    if os.path.isdir(os.path.join(_lad(), "Packages", APPX_MINECRAFT)):
        return f"appx:{APPX_MINECRAFT}!Minecraft"
    return None


KEYS = ("roblox", "studio", "minecraft", "bloxstrap")
_QUICK = {"roblox": quick_roblox, "studio": quick_studio,
          "minecraft": quick_minecraft, "bloxstrap": quick_bloxstrap}
_OVERRIDE = {"roblox": "roblox_path", "minecraft": "minecraft_launcher"}
_DEEP_NAMES = {"roblox": ("RobloxPlayerBeta.exe",), "studio": ("RobloxStudioBeta.exe",),
               "minecraft": ("MinecraftLauncher.exe",), "bloxstrap": ("Bloxstrap.exe", "Fishstrap.exe")}


def get(key):
    manual = settings.get(_OVERRIDE.get(key, ""), "") if key in _OVERRIDE else ""
    if _exists(manual):
        return manual
    cached = (settings.get("detected", {}) or {}).get(key, "")
    if _exists(cached):
        return cached
    found = _QUICK[key]()
    if found:
        _remember(key, found)
    return found


def _remember(key, path):
    det = dict(settings.get("detected", {}) or {})
    det[key] = path or ""
    settings.set("detected", det)


def forget_all():
    settings.set("detected", {})


def detect_all(deep=False, deadline=None, progress_cb=None, keys=KEYS):
    result = {}
    for key in keys:
        result[key] = get(key)
    if deep:
        deadline = deadline or time.time() + 40
        for key in keys:
            if result[key] or time.time() > deadline:
                continue
            for name in _DEEP_NAMES[key]:
                hit = diskutils.find_file_on_all_drives(
                    name, max_depth=6, per_drive_seconds=8,
                    global_deadline=deadline, progress_cb=progress_cb)
                if hit:
                    result[key] = hit
                    _remember(key, hit)
                    break
        det = dict(settings.get("detected", {}) or {})
        det["_deep_scanned_at"] = int(time.time())
        settings.set("detected", det)
    return result


def deep_scan_done():
    return bool((settings.get("detected", {}) or {}).get("_deep_scanned_at"))


def open_path(path):
    if IS_WINDOWS:
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def open_url(url):
    import webbrowser
    webbrowser.open(url)


def _spawn(args):
    subprocess.Popen(args, cwd=os.path.dirname(args[0]) or None)


def launch_roblox():
    bs = get("bloxstrap")
    if bs:
        return _spawn([bs, "-player"])
    player = get("roblox")
    if player:
        return _spawn([player, "--app"])
    if IS_WINDOWS:
        return os.startfile("roblox://")
    raise FileNotFoundError("Roblox not found")


def launch_studio():
    bs = get("bloxstrap")
    if bs:
        return _spawn([bs, "-studio"])
    studio = get("studio")
    if studio:
        return _spawn([studio])
    raise FileNotFoundError("Roblox Studio not found")


def launch_minecraft():
    path = get("minecraft")
    if not path:
        raise FileNotFoundError("Minecraft Launcher not found")
    if path.startswith("appx:"):
        return subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + path[5:]])
    return _spawn([path])


def open_bloxstrap_settings():
    bs = get("bloxstrap")
    if not bs:
        raise FileNotFoundError("Bloxstrap not found")
    _spawn([bs, "-settings"])


def launch_custom(kind, target):
    if kind == "shortcut":
        if IS_WINDOWS:
            os.startfile(target)
        else:
            subprocess.Popen(["xdg-open", target])
    elif kind == "exe":
        _spawn([target])
    elif kind == "folder":
        open_path(target)


def launch_steam(appid):
    uri = f"steam://rungameid/{appid}"
    if IS_WINDOWS:
        os.startfile(uri)
    else:
        subprocess.Popen(["xdg-open", uri])
