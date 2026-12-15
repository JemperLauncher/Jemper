import os
import re
import sys
import json
import shutil
import platform

import settings

IS_WINDOWS = platform.system() == "Windows"

FOLDERS = [
    ("main", "", "Main folder (.minecraft)"),
    ("saves", "saves", "Worlds (saves)"),
    ("mods", "mods", "Mods"),
    ("resourcepacks", "resourcepacks", "Resource packs"),
    ("shaderpacks", "shaderpacks", "Shader packs"),
    ("screenshots", "screenshots", "Screenshots"),
    ("logs", "logs", "Logs"),
    ("config", "config", "Config"),
    ("versions", "versions", "Versions"),
]

DEFAULT_JAVA_ARGS = ("-Xmx2G -XX:+UnlockExperimentalVMOptions -XX:+UseG1GC -XX:G1NewSizePercent=20 "
                     "-XX:G1ReservePercent=20 -XX:MaxGCPauseMillis=50 -XX:G1HeapRegionSize=32M")


def default_dir():
    if IS_WINDOWS:
        return os.path.join(os.environ.get("APPDATA", ""), ".minecraft")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/minecraft")
    return os.path.expanduser("~/.minecraft")


def get_dir():
    custom = settings.get("minecraft_dir", "")
    return custom if custom and os.path.isdir(custom) else default_dir()


def exists():
    return os.path.isdir(get_dir())


def folder_path(key):
    for k, sub, _label in FOLDERS:
        if k == key:
            return os.path.join(get_dir(), sub) if sub else get_dir()
    raise KeyError(key)


def ensure_folder(key):
    if not exists():
        raise FileNotFoundError(f"No .minecraft folder at: {get_dir()}")
    path = folder_path(key)
    os.makedirs(path, exist_ok=True)
    return path


def count_items(key):
    try:
        path = folder_path(key)
        if not os.path.isdir(path):
            return 0
        names = os.listdir(path)
        if key == "mods":
            return sum(1 for n in names if n.lower().endswith((".jar", ".jar.disabled")))
        if key in ("saves", "versions"):
            return sum(1 for n in names if os.path.isdir(os.path.join(path, n)))
        return len(names)
    except OSError:
        return 0


def list_versions():
    root = os.path.join(get_dir(), "versions")
    out = []
    try:
        for name in sorted(os.listdir(root), reverse=True):
            if os.path.exists(os.path.join(root, name, name + ".json")):
                out.append(name)
    except OSError:
        pass
    return out


def _profiles_path():
    return os.path.join(get_dir(), "launcher_profiles.json")


def read_profiles():
    try:
        with open(_profiles_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}
    out = {}
    for pid, p in (data.get("profiles") or {}).items():
        label = p.get("name") or {"latest-release": "Latest release", "latest-snapshot": "Latest snapshot"}.get(
            p.get("type"), pid[:8])
        out[pid] = {"label": label, "java_args": p.get("javaArgs", "")}
    return out


def ram_gb_from_args(args):
    m = re.search(r"-Xmx(\d+)([GgMm])", args or "")
    if not m:
        return 2
    n, unit = int(m.group(1)), m.group(2).lower()
    return max(1, round(n / 1024)) if unit == "m" else n


def set_profile_ram(profile_id, gb):
    path = _profiles_path()
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    profile = (data.get("profiles") or {}).get(profile_id)
    if profile is None:
        raise KeyError(profile_id)
    args = profile.get("javaArgs") or DEFAULT_JAVA_ARGS
    if re.search(r"-Xmx\d+[GgMm]", args):
        args = re.sub(r"-Xmx\d+[GgMm]", f"-Xmx{int(gb)}G", args)
    else:
        args = f"-Xmx{int(gb)}G " + args
    profile["javaArgs"] = args
    shutil.copy2(path, path + ".bak")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)
    return True


def total_ram_gb():
    try:
        if IS_WINDOWS:
            import ctypes

            class MEM(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
            m = MEM()
            m.dwLength = ctypes.sizeof(MEM)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return max(4, int(m.ullTotalPhys / 1024 ** 3))
        return max(4, os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // 1024 ** 3)
    except Exception:
        return 16
