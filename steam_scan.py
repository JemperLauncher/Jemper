import os
import re
import json
import time
import platform

import diskutils
import settings

IS_WINDOWS = platform.system() == "Windows"
APP_DIR = settings.APP_DIR
STEAM_CACHE_FILE = os.path.join(APP_DIR, "steam_cache.json")

SKIP_APPIDS = {"228980"}
SKIP_NAME_PREFIXES = ("steamworks common", "proton", "steam linux runtime", "steamvr")


def find_steam_path_registry():
    if not IS_WINDOWS:
        return None
    try:
        import winreg
        for hive, key, value in [
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        ]:
            try:
                with winreg.OpenKey(hive, key) as k:
                    path, _ = winreg.QueryValueEx(k, value)
                    if path and os.path.exists(path):
                        return os.path.normpath(path)
            except OSError:
                continue
    except ImportError:
        pass
    return None


def find_steam_path_default():
    candidates = [
        os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Steam"),
        os.path.join(os.environ.get("ProgramFiles", ""), "Steam"),
        os.path.expanduser("~/.steam/steam"),
        os.path.expanduser("~/.local/share/Steam"),
        os.path.expanduser("~/Library/Application Support/Steam"),
    ]
    for c in candidates:
        if c and os.path.isdir(os.path.join(c, "steamapps")):
            return os.path.normpath(c)
    return None


def find_steam_path_all_drives(global_deadline=None, progress_cb=None):
    return diskutils.find_dir_on_all_drives(
        "Steam", has_subdir="steamapps", max_depth=4, per_drive_seconds=6,
        global_deadline=global_deadline, progress_cb=progress_cb,
    )


def find_steam_path(global_deadline=None, progress_cb=None, deep=True):
    manual = settings.get("steam_path", "")
    if manual and os.path.isdir(os.path.join(manual, "steamapps")):
        return os.path.normpath(manual)
    found = find_steam_path_registry() or find_steam_path_default()
    if found:
        return found
    if not deep:
        return None
    if progress_cb:
        progress_cb("Steam not in registry, scanning all drives...")
    return find_steam_path_all_drives(global_deadline=global_deadline, progress_cb=progress_cb)


def _read(path):
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def parse_vdf_libraryfolders(path):
    if not os.path.exists(path):
        return []
    return [m.replace("\\\\", "\\") for m in re.findall(r'"path"\s*"([^"]+)"', _read(path))]


def get_library_folders(steam_path):
    libs = [os.path.normpath(steam_path)]
    seen = {os.path.normcase(libs[0])}
    vdf_path = os.path.join(steam_path, "steamapps", "libraryfolders.vdf")
    for lib in parse_vdf_libraryfolders(vdf_path):
        lib = os.path.normpath(lib)
        if os.path.normcase(lib) not in seen and os.path.exists(lib):
            seen.add(os.path.normcase(lib))
            libs.append(lib)
    return libs


def normalize_library(path):
    if not path:
        return None
    path = os.path.normpath(path)
    if os.path.basename(path).lower() == "steamapps":
        path = os.path.dirname(path)
    if os.path.isdir(os.path.join(path, "steamapps")):
        return path
    if os.path.isdir(path):
        try:
            for name in sorted(os.listdir(path)):
                sub = os.path.join(path, name)
                if os.path.isdir(os.path.join(sub, "steamapps")):
                    return sub
        except OSError:
            pass
    return None


def extra_libraries():
    out = []
    for p in settings.get("steam_libraries", []) or []:
        n = normalize_library(p)
        if n:
            out.append(n)
    return out


def add_library(path):
    lib = normalize_library(path)
    if not lib:
        return None
    cur = list(settings.get("steam_libraries", []) or [])
    if os.path.normcase(lib) not in {os.path.normcase(x) for x in cur}:
        cur.append(lib)
        settings.set("steam_libraries", cur)
    return lib


def remove_library(path):
    cur = [x for x in (settings.get("steam_libraries", []) or [])
           if os.path.normcase(os.path.normpath(x)) != os.path.normcase(os.path.normpath(path))]
    settings.set("steam_libraries", cur)


def all_libraries(steam_path):
    libs, seen = [], set()
    candidates = (get_library_folders(steam_path) if steam_path else []) + extra_libraries()
    for lib in candidates:
        key = os.path.normcase(os.path.normpath(lib))
        if key not in seen:
            seen.add(key)
            libs.append(os.path.normpath(lib))
    return libs


def find_libraries_on_drives(deadline=None, progress_cb=None, max_depth=4):
    found = []
    for drive in diskutils.list_all_drives():
        if progress_cb:
            progress_cb(f"Looking for Steam libraries on {drive}")
        for root, dirs, _files in diskutils.safe_walk(drive, max_depth=max_depth, deadline=deadline):
            if os.path.basename(root).lower() == "steamapps":
                lib = os.path.dirname(root)
                if lib not in found:
                    found.append(lib)
                dirs[:] = []
        if deadline and time.time() > deadline:
            break
    return found


def parse_acf_manifest(path):
    text = _read(path)

    def field(name):
        m = re.search(rf'"{name}"\s*"([^"]*)"', text, re.IGNORECASE)
        return m.group(1) if m else None

    def num(name):
        v = field(name)
        return int(v) if v and v.isdigit() else 0

    return {
        "appid": field("appid"), "name": field("name"), "installdir": field("installdir"),
        "state": num("StateFlags"), "size": num("SizeOnDisk"),
        "last_updated": num("LastUpdated"),
    }


def scan(global_deadline=None, progress_cb=None, deep=True):
    steam_path = find_steam_path(global_deadline=global_deadline, progress_cb=progress_cb, deep=deep)
    games = {}

    if steam_path or extra_libraries():
        if steam_path and progress_cb:
            progress_cb(f"Steam found: {steam_path}")
        for lib in all_libraries(steam_path):
            steamapps = os.path.join(lib, "steamapps")
            if not os.path.isdir(steamapps):
                continue
            if progress_cb:
                progress_cb(f"Reading library: {lib}")
            try:
                names = os.listdir(steamapps)
            except OSError:
                continue
            for fname in names:
                if not (fname.startswith("appmanifest_") and fname.endswith(".acf")):
                    continue
                try:
                    m = parse_acf_manifest(os.path.join(steamapps, fname))
                except OSError:
                    continue
                if not m["appid"] or not m["installdir"] or m["appid"] in SKIP_APPIDS:
                    continue
                if (m["name"] or "").lower().startswith(SKIP_NAME_PREFIXES):
                    continue
                if m["state"] and not (m["state"] & 4):
                    continue
                install_dir = os.path.join(steamapps, "common", m["installdir"])
                if not os.path.isdir(install_dir):
                    continue
                games[m["appid"]] = {
                    "name": m["name"] or f"App {m['appid']}",
                    "install_dir": install_dir, "library": lib,
                    "size": m["size"], "last_updated": m["last_updated"],
                }
    elif progress_cb:
        progress_cb("Steam not found on this system.")

    save_cache(steam_path, games)
    return steam_path, games


def save_cache(steam_path, games):
    tmp = STEAM_CACHE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"steam_path": steam_path, "games": games, "scanned_at": int(time.time())},
                  f, ensure_ascii=False, indent=2)
    os.replace(tmp, STEAM_CACHE_FILE)


def load_cache():
    if not os.path.exists(STEAM_CACHE_FILE):
        return None
    try:
        with open(STEAM_CACHE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None
