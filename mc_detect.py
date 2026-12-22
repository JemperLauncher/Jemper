import os
import re
import json
import sys
import platform

IS_WINDOWS = platform.system() == "Windows"

KNOWN = [
    ("official", "Minecraft Launcher (official)", [".minecraft"]),
    ("legacy", "Legacy Launcher", [".minecraft", ".legacylauncher", ".llauncher", "LegacyLauncher",
                                    ".tlauncher", "tlauncher", ".tlauncher_legacy"]),
]


def _bases():
    if IS_WINDOWS:
        out = [os.environ.get("APPDATA", ""), os.environ.get("LOCALAPPDATA", ""), os.path.expanduser("~")]
    elif sys.platform == "darwin":
        out = [os.path.expanduser("~/Library/Application Support"), os.path.expanduser("~")]
    else:
        out = [os.path.expanduser("~"), os.path.expanduser("~/.local/share")]
    return [b for b in out if b]


def _is_game_dir(p):
    return os.path.isdir(os.path.join(p, "versions")) or os.path.isfile(os.path.join(p, "launcher_profiles.json")) \
        or os.path.isdir(os.path.join(p, "saves")) or os.path.isdir(os.path.join(p, "mods"))


def _versions(p):
    vdir = os.path.join(p, "versions")
    out = []
    if os.path.isdir(vdir):
        for n in sorted(os.listdir(vdir)):
            if os.path.isfile(os.path.join(vdir, n, n + ".json")):
                out.append(n)
    return out


def _count(p, sub):
    d = os.path.join(p, sub)
    try:
        return len(os.listdir(d)) if os.path.isdir(d) else 0
    except OSError:
        return 0


def describe(path, key="manual", label=None):
    return {"key": key, "label": label or os.path.basename(path.rstrip("\\/")) or path, "dir": path,
            "versions": _versions(path), "saves": _count(path, "saves"), "mods": _count(path, "mods"),
            "has_profiles": os.path.isfile(os.path.join(path, "launcher_profiles.json")),
            "legacy": bool(find_props(path))}


def launcher_executables():
    found = {}
    if IS_WINDOWS:
        pf86 = os.environ.get("ProgramFiles(x86)", "")
        pf = os.environ.get("ProgramFiles", "")
        la = os.environ.get("LOCALAPPDATA", "")
        for p in (os.path.join(pf86, "Minecraft Launcher", "MinecraftLauncher.exe"),
                  os.path.join(pf, "Minecraft Launcher", "MinecraftLauncher.exe")):
            if os.path.isfile(p):
                found["official"] = p
        store = os.path.join(la, "Packages", "Microsoft.4297127D64EC6_8wekyb3d8bbwe")
        if "official" not in found and os.path.isdir(store):
            found["official"] = store
        for sub in ("Programs\\Legacy Launcher", "Programs\\LegacyLauncher", "Legacy Launcher", "LegacyLauncher"):
            for base in (la, os.environ.get("APPDATA", ""), pf, pf86):
                if not base:
                    continue
                d = os.path.join(base, sub)
                if os.path.isdir(d):
                    for n in os.listdir(d):
                        if n.lower().endswith(".exe") and "unins" not in n.lower():
                            found.setdefault("legacy", os.path.join(d, n))
                            break
    return found


def _unescape(v):
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), v)


def _parse_props(path):
    out = {}
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    out[k.strip()] = _unescape(v.strip())
    except OSError:
        pass
    return out


def _legacy_markers(d):
    return os.path.isfile(os.path.join(d, "LL.exe")) or os.path.isfile(os.path.join(d, "tl.properties")) \
        or os.path.isfile(os.path.join(d, "stubLauncher.args"))


def _launcher_game_dir(root):
    props = _parse_props(os.path.join(root, "tl.properties"))
    for k, v in props.items():
        if "gamedir" in k.lower() and v and os.path.isdir(v.replace("\\\\", "\\")):
            return v.replace("\\\\", "\\")
    g = os.path.join(root, "game")
    return g if os.path.isdir(g) else root


def normalize_dir(path):
    if _legacy_markers(path) or (os.path.isdir(os.path.join(path, "game")) and not _is_game_dir(path)):
        return _launcher_game_dir(path)
    return path


def _drives():
    if not IS_WINDOWS:
        return []
    import string
    return [f"{c}:\\" for c in string.ascii_uppercase if os.path.isdir(f"{c}:\\")]


def find_legacy_roots():
    roots = []
    seen = set()

    def add(p):
        if p and os.path.isdir(p) and _legacy_markers(p):
            n = os.path.normcase(os.path.realpath(p))
            if n not in seen:
                seen.add(n)
                roots.append(p)
    try:
        import psutil
        for pr in psutil.process_iter(["name", "exe"]):
            nm = (pr.info.get("name") or "").lower()
            if nm in ("ll.exe", "legacylauncher.exe", "tlauncher.exe") and pr.info.get("exe"):
                add(os.path.dirname(pr.info["exe"]))
    except Exception:
        pass
    if IS_WINDOWS:
        try:
            import winreg
            for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                for sub in (r"Software\Microsoft\Windows\CurrentVersion\Uninstall",
                            r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"):
                    try:
                        key = winreg.OpenKey(hive, sub)
                    except OSError:
                        continue
                    for i in range(winreg.QueryInfoKey(key)[0]):
                        try:
                            sk = winreg.OpenKey(key, winreg.EnumKey(key, i))
                            name = winreg.QueryValueEx(sk, "DisplayName")[0]
                            if "legacy launcher" in name.lower() or "tlauncher" in name.lower():
                                for val in ("InstallLocation", "Inno Setup: App Path"):
                                    try:
                                        add(winreg.QueryValueEx(sk, val)[0])
                                    except OSError:
                                        pass
                                try:
                                    add(os.path.dirname(winreg.QueryValueEx(sk, "UninstallString")[0].strip('"')))
                                except OSError:
                                    pass
                        except OSError:
                            continue
        except Exception:
            pass
    for drive in _drives():
        try:
            level1 = [os.path.join(drive, n) for n in os.listdir(drive)]
        except OSError:
            continue
        for d1 in level1:
            if not os.path.isdir(d1):
                continue
            low = os.path.basename(d1).lower()
            if low in ("windows", "$recycle.bin", "system volume information", "programdata"):
                continue
            add(d1)
            try:
                for n in os.listdir(d1):
                    d2 = os.path.join(d1, n)
                    if os.path.isdir(d2):
                        add(d2)
                        if low in ("games", "program files", "program files (x86)", "programs", "launchers"):
                            try:
                                for m in os.listdir(d2):
                                    add(os.path.join(d2, m))
                            except OSError:
                                pass
            except OSError:
                pass
    la = os.environ.get("LOCALAPPDATA", "")
    if la:
        for sub in ("Programs", ""):
            base = os.path.join(la, sub)
            if os.path.isdir(base):
                try:
                    for n in os.listdir(base):
                        add(os.path.join(base, n))
                except OSError:
                    pass
    return roots


def detect(manual=()):
    execs = launcher_executables()
    seen = set()
    out = []
    for key, label, names in KNOWN:
        for base in _bases():
            for n in names:
                p = os.path.join(base, n)
                if not os.path.isdir(p):
                    continue
                norm = os.path.normcase(os.path.realpath(p))
                if norm in seen or not _is_game_dir(p):
                    continue
                seen.add(norm)
                k = key
                if n != ".minecraft":
                    k = "legacy"
                d = describe(p, k, label if n == ".minecraft" else f"{label} ({n})")
                d["exe"] = execs.get(k, "")
                out.append(d)
    for root in find_legacy_roots():
        gdir = _launcher_game_dir(root)
        norm = os.path.normcase(os.path.realpath(gdir))
        if norm in seen:
            for s in out:
                if os.path.normcase(os.path.realpath(s["dir"])) == norm:
                    s["key"], s["label"] = "legacy", "Legacy Launcher"
                    s["root"] = root
                    s["jre"] = os.path.join(root, "jre") if os.path.isdir(os.path.join(root, "jre")) else ""
            continue
        seen.add(norm)
        e = describe(gdir, "legacy", "Legacy Launcher")
        e["root"] = root
        e["jre"] = os.path.join(root, "jre") if os.path.isdir(os.path.join(root, "jre")) else ""
        for n in os.listdir(root):
            if n.lower() == "ll.exe":
                e["exe"] = os.path.join(root, n)
        out.append(e)
    for p in manual:
        p = normalize_dir(p) if os.path.isdir(p) else p
        if os.path.isdir(p):
            norm = os.path.normcase(os.path.realpath(p))
            if norm in seen:
                continue
            seen.add(norm)
            parent = os.path.dirname(p.rstrip("\\/"))
            if _legacy_markers(parent):
                e = describe(p, "manual", "Legacy Launcher")
                jre = os.path.join(parent, "jre")
                e["jre"] = jre if os.path.isdir(jre) else ""
                out.append(e)
            else:
                out.append(describe(p, "manual"))
    return {"sources": out, "executables": execs}


def find_props(path):
    cur = os.path.abspath(path)
    for _ in range(3):
        p = os.path.join(cur, "tl.properties")
        if os.path.isfile(p):
            return p
        nxt = os.path.dirname(cur)
        if nxt == cur:
            break
        cur = nxt
    return ""


def _pick(props, *names):
    low = {k.lower(): v for k, v in props.items()}
    for n in names:
        if n in low and low[n] != "":
            return low[n]
    for n in names:
        for k, v in low.items():
            if k.endswith("." + n) and v != "":
                return v
    return ""


def _flag(v):
    return str(v).strip().lower() in ("true", "1", "yes", "on")


def read_launcher_settings(path):
    pp = find_props(path)
    if not pp:
        return None
    props = _parse_props(pp)
    out = {"file": pp}
    size = _pick(props, "minecraft.size", "size")
    m = re.findall(r"\d+", size)
    if len(m) >= 2:
        out["width"], out["height"] = int(m[0]), int(m[1])
    fs = _pick(props, "minecraft.fullscreen", "fullscreen")
    if fs:
        out["fullscreen"] = _flag(fs)
    mem = _pick(props, "minecraft.xmx", "minecraft.memory", "memory", "ram")
    if mem.isdigit() and int(mem) > 0:
        out["ram_max"] = int(mem)
    jt = _pick(props, "minecraft.jre.type").lower()
    jd = "" if jt in ("recommended", "default") else _pick(props, "minecraft.jre.dir", "minecraft.javadir", "javadir")
    if jd:
        jd = jd.replace("\\\\", "\\")
        if os.path.isdir(jd):
            for sub in ("bin", ""):
                for exe in ("javaw.exe", "java.exe", "java"):
                    c = os.path.join(jd, sub, exe) if sub else os.path.join(jd, exe)
                    if os.path.isfile(c):
                        jd = c
                        break
                else:
                    continue
                break
        out["java"] = jd
    ja = _pick(props, "minecraft.javaargs", "javaargs", "minecraft.jvm.args")
    if ja:
        out["jvm_args"] = ja
    ga = _pick(props, "minecraft.args", "args", "minecraft.gameargs")
    if ga:
        out["game_args"] = ga
    nick = _pick(props, "login.account")
    if nick and _pick(props, "login.account.type").lower() != "microsoft":
        out["nickname"] = nick
    ol = _pick(props, "minecraft.onlaunch", "onlaunch", "minecraft.action")
    if ol:
        out["hide_on_launch"] = ol.strip().lower() in ("hide", "exit", "close")
    return out
