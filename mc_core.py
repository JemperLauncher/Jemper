import os
import re
import json
import shutil
import platform
import zipfile
from concurrent.futures import ThreadPoolExecutor

import mc_net

MANIFEST_URL = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
ASSET_URL = "https://resources.download.minecraft.net"
LIB_URL = "https://libraries.minecraft.net"

SYSTEM = platform.system()
OS_NAME = "windows" if SYSTEM == "Windows" else ("osx" if SYSTEM == "Darwin" else "linux")
CP_SEP = ";" if OS_NAME == "windows" else ":"
IS_64 = platform.machine().lower() in ("amd64", "x86_64", "arm64", "aarch64")


def get_manifest():
    return mc_net.get_json(MANIFEST_URL)


def list_versions(kinds=("release",)):
    data = get_manifest()
    out = [v for v in data["versions"] if v["type"] in kinds]
    return {"latest": data.get("latest", {}), "versions": out}


def _os_match(cond):
    if not cond:
        return True
    name = cond.get("name")
    if name and name != OS_NAME:
        return False
    arch = cond.get("arch")
    if arch and arch == "x86" and IS_64:
        return False
    ver = cond.get("version")
    if ver and OS_NAME == "windows":
        try:
            if not re.search(ver, platform.version()):
                return False
        except re.error:
            pass
    return True


def rules_allow(rules, features=None):
    if not rules:
        return True
    features = features or {}
    allowed = False
    for rule in rules:
        ok = _os_match(rule.get("os"))
        feats = rule.get("features")
        if ok and feats:
            for k, v in feats.items():
                if bool(features.get(k, False)) != bool(v):
                    ok = False
                    break
        if ok:
            allowed = rule.get("action", "allow") == "allow"
    return allowed


def maven_path(name):
    parts = name.split(":")
    group, art, ver = parts[0], parts[1], parts[2]
    classifier = parts[3] if len(parts) > 3 else None
    ext = "jar"
    if "@" in ver:
        ver, ext = ver.split("@", 1)
    elif classifier and "@" in classifier:
        classifier, ext = classifier.split("@", 1)
    file = f"{art}-{ver}" + (f"-{classifier}" if classifier else "") + f".{ext}"
    return f"{group.replace('.', '/')}/{art}/{ver}/{file}"


def merge_versions(child, parent):
    out = dict(parent)
    for k, v in child.items():
        if k in ("libraries", "arguments", "inheritsFrom"):
            continue
        out[k] = v
    out["libraries"] = list(child.get("libraries", [])) + list(parent.get("libraries", []))
    pa = parent.get("arguments", {})
    ca = child.get("arguments", {})
    if pa or ca:
        out["arguments"] = {"game": list(pa.get("game", [])) + list(ca.get("game", [])),
                            "jvm": list(pa.get("jvm", [])) + list(ca.get("jvm", []))}
    if child.get("minecraftArguments") and not ca:
        out["minecraftArguments"] = child["minecraftArguments"]
        out.pop("arguments", None)
    out["id"] = child.get("id", parent.get("id"))
    return out


class VersionStore:
    def __init__(self, shared_dir, extra_dirs=()):
        self.shared = shared_dir
        self.extra = [d for d in extra_dirs if d]

    def roots(self):
        return [self.shared] + self.extra

    def version_json_path(self, vid, root=None):
        return os.path.join(root or self.shared, "versions", vid, f"{vid}.json")

    def find_local(self, vid):
        for root in self.roots():
            p = self.version_json_path(vid, root)
            if os.path.isfile(p):
                return p
        return None

    def load_raw(self, vid, task=None):
        p = self.find_local(vid)
        if p:
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
        manifest = get_manifest()
        for v in manifest["versions"]:
            if v["id"] == vid:
                data = mc_net.get_json(v["url"])
                dest = self.version_json_path(vid)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with open(dest, "w", encoding="utf-8") as f:
                    json.dump(data, f)
                return data
        raise FileNotFoundError(f"Version {vid} not found")

    def resolve(self, vid, depth=0):
        if depth > 6:
            raise RuntimeError("Version inheritance too deep")
        raw = self.load_raw(vid)
        parent = raw.get("inheritsFrom")
        if parent:
            return merge_versions(raw, self.resolve(parent, depth + 1))
        return raw

    def list_local(self):
        out = []
        for root in self.roots():
            vdir = os.path.join(root, "versions")
            if not os.path.isdir(vdir):
                continue
            for name in sorted(os.listdir(vdir)):
                if os.path.isfile(os.path.join(vdir, name, f"{name}.json")):
                    out.append({"id": name, "root": root})
        return out

    def jar_path(self, vid, data):
        base = data.get("jar") or vid
        for root in self.roots():
            p = os.path.join(root, "versions", base, f"{base}.jar")
            if os.path.isfile(p):
                return p
        return os.path.join(self.shared, "versions", base, f"{base}.jar")


def library_entries(data, features=None):
    out = []
    for lib in data.get("libraries", []):
        if not rules_allow(lib.get("rules"), features):
            continue
        name = lib["name"]
        downloads = lib.get("downloads", {})
        art = downloads.get("artifact")
        classifier = None
        natives = lib.get("natives")
        if natives:
            key = natives.get(OS_NAME)
            if key:
                classifier = key.replace("${arch}", "64" if IS_64 else "32")
        if art is None and not natives:
            path = maven_path(name)
            base = lib.get("url", LIB_URL + "/")
            if not base.endswith("/"):
                base += "/"
            art = {"path": path, "url": base + path, "sha1": None, "size": None}
        if art:
            apath = art.get("path") or maven_path(name)
            art = dict(art, path=apath)
            out.append({"name": name, "path": apath, "url": art.get("url") or (LIB_URL + "/" + apath),
                        "sha1": art.get("sha1"), "size": art.get("size"), "native": False,
                        "extract": lib.get("extract")})
        if classifier:
            c = downloads.get("classifiers", {}).get(classifier)
            if c:
                cpath = c.get("path") or maven_path(name + ":" + classifier)
                out.append({"name": name + ":" + classifier, "path": cpath, "url": c.get("url") or (LIB_URL + "/" + cpath), "sha1": c.get("sha1"),
                            "size": c.get("size"), "native": True, "extract": lib.get("extract")})
        elif ":natives-" in name and art:
            m = re.search(r":natives-([a-z0-9\-]+)$", name)
            if m:
                out[-1]["native"] = True
                out[-1]["on_classpath"] = True
    return out


def _lib_key(name):
    parts = name.split(":")
    key = parts[0] + ":" + parts[1]
    if len(parts) > 3:
        key += ":" + parts[3]
    return key


def classpath_for(data, store_root, jar, features=None):
    items = []
    seen = set()
    for e in library_entries(data, features):
        if e["native"] and not e.get("on_classpath"):
            continue
        key = _lib_key(e["name"])
        if key in seen:
            continue
        seen.add(key)
        items.append(os.path.join(store_root, "libraries", e["path"]))
    items.append(jar)
    return items


def collect_downloads(store, vid, data, features=None):
    jobs = []
    root = store.shared
    dl = data.get("downloads", {}).get("client")
    jar = store.jar_path(vid, data)
    if dl and not (os.path.isfile(jar) and os.path.getsize(jar) == dl.get("size", os.path.getsize(jar))):
        jobs.append((dl["url"], jar, dl.get("sha1"), dl.get("size")))
    for e in library_entries(data, features):
        dest = os.path.join(root, "libraries", e["path"])
        if os.path.isfile(dest) and (e["size"] is None or os.path.getsize(dest) == e["size"]):
            continue
        for r in store.extra:
            alt = os.path.join(r, "libraries", e["path"])
            if os.path.isfile(alt) and not os.path.isfile(dest):
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                try:
                    shutil.copy2(alt, dest)
                except OSError:
                    pass
        jobs.append((e["url"], dest, e["sha1"], e["size"]))
    return jobs


def ensure_assets(store, data, task=None, workers=16):
    ai = data.get("assetIndex")
    if not ai:
        return None
    root = store.shared
    idx_path = os.path.join(root, "assets", "indexes", ai["id"] + ".json")
    mc_net.download(ai["url"], idx_path, sha1=ai.get("sha1"))
    with open(idx_path, "r", encoding="utf-8") as f:
        idx = json.load(f)
    objects = idx.get("objects", {})
    todo = []
    for name, obj in objects.items():
        h = obj["hash"]
        dest = os.path.join(root, "assets", "objects", h[:2], h)
        if os.path.isfile(dest) and os.path.getsize(dest) == obj["size"]:
            continue
        todo.append((f"{ASSET_URL}/{h[:2]}/{h}", dest, h, obj["size"]))
    if task:
        task.add_total(sum(t[3] for t in todo))
    run_downloads(todo, task, workers)
    return idx


def run_downloads(jobs, task=None, workers=8):
    if not jobs:
        return
    err = []

    def one(j):
        url, dest, sha1, size = j
        if task and task.cancel.is_set():
            return
        try:
            mc_net.download(url, dest, sha1=sha1, size=size,
                            progress=task.add_bytes if task else None,
                            cancel=task.cancel if task else None)
        except Exception as e:
            err.append(f"{os.path.basename(dest)}: {e}")
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, jobs))
    if task and task.cancel.is_set():
        raise InterruptedError("cancelled")
    if err:
        raise RuntimeError("Download failed: " + "; ".join(err[:3]))


def extract_natives(store, vid, data, natives_dir, features=None):
    shutil.rmtree(natives_dir, ignore_errors=True)
    os.makedirs(natives_dir, exist_ok=True)
    for e in library_entries(data, features):
        if not e["native"]:
            continue
        jar = os.path.join(store.shared, "libraries", e["path"])
        if not os.path.isfile(jar):
            continue
        excludes = (e.get("extract") or {}).get("exclude", [])
        try:
            with zipfile.ZipFile(jar) as z:
                for info in z.infolist():
                    n = info.filename
                    if info.is_dir() or n.startswith("META-INF"):
                        continue
                    if any(n.startswith(x) for x in excludes):
                        continue
                    if not re.search(r"\.(dll|so|dylib|jnilib)$", n):
                        continue
                    target = os.path.join(natives_dir, os.path.basename(n))
                    with z.open(info) as src, open(target, "wb") as dst:
                        shutil.copyfileobj(src, dst)
        except zipfile.BadZipFile:
            continue


def prepare_legacy_assets(store, idx, assets_name, game_dir):
    if not idx:
        return None
    if idx.get("virtual") or idx.get("map_to_resources"):
        base = os.path.join(store.shared, "assets", "virtual", assets_name) if idx.get("virtual") \
            else os.path.join(game_dir, "resources")
        for name, obj in idx["objects"].items():
            h = obj["hash"]
            src = os.path.join(store.shared, "assets", "objects", h[:2], h)
            dst = os.path.join(base, *name.split("/"))
            if os.path.isfile(src) and not os.path.isfile(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
        return base
    return None


def install_version(store, vid, task=None, features=None):
    if task:
        task.set(0, f"Reading {vid}")
    data = store.resolve(vid)
    jobs = collect_downloads(store, vid, data, features)
    if task:
        task.add_total(sum((j[3] or 0) for j in jobs))
        task.set(None, f"Downloading libraries for {vid}")
    run_downloads(jobs, task)
    if task:
        task.set(None, "Downloading assets")
    ensure_assets(store, data, task)
    return data


def _fill(s, values):
    return re.sub(r"\$\{([a-z_]+)\}", lambda m: str(values.get(m.group(1), m.group(0))), s)


def _flatten(args, values, features):
    out = []
    for a in args:
        if isinstance(a, str):
            out.append(_fill(a, values))
        elif isinstance(a, dict):
            if not rules_allow(a.get("rules"), features):
                continue
            v = a.get("value")
            if isinstance(v, str):
                out.append(_fill(v, values))
            elif isinstance(v, list):
                out.extend(_fill(x, values) for x in v)
    return out


def build_command(store, vid, data, java, game_dir, account, opts, natives_dir):
    width = int(opts.get("width") or 0)
    height = int(opts.get("height") or 0)
    features = {"has_custom_resolution": bool(width and height and not opts.get("fullscreen")),
                "is_demo_user": False, "has_quick_plays_support": False,
                "is_quick_play_singleplayer": False, "is_quick_play_multiplayer": False,
                "is_quick_play_realms": False}
    jar = store.jar_path(vid, data)
    cp_items = classpath_for(data, store.shared, jar, features)
    ai = data.get("assetIndex", {})
    assets_name = ai.get("id", data.get("assets", "legacy"))
    assets_root = os.path.join(store.shared, "assets")
    legacy_dir = opts.get("_legacy_assets")
    values = {
        "auth_player_name": account["name"], "auth_uuid": account["uuid"],
        "auth_access_token": account.get("token") or "0", "auth_session": account.get("token") or "0",
        "user_type": account.get("user_type", "legacy"), "user_properties": "{}",
        "version_name": vid, "version_type": data.get("type", "release"),
        "game_directory": game_dir, "assets_root": legacy_dir or assets_root,
        "game_assets": legacy_dir or assets_root,
        "assets_index_name": assets_name, "natives_directory": natives_dir,
        "launcher_name": "Jemper", "launcher_version": opts.get("launcher_version", "1"),
        "classpath": CP_SEP.join(cp_items), "classpath_separator": CP_SEP,
        "library_directory": os.path.join(store.shared, "libraries"),
        "resolution_width": width, "resolution_height": height,
        "clientid": "", "auth_xuid": "",
    }
    if "arguments" in data:
        jvm = _flatten(data["arguments"].get("jvm", []), values, features)
        game = _flatten(data["arguments"].get("game", []), values, features)
    else:
        jvm = ["-Djava.library.path=" + natives_dir, "-cp", values["classpath"]]
        game = [_fill(x, values) for x in data.get("minecraftArguments", "").split()]
    if not any(a == "-cp" or a == "-classpath" for a in jvm):
        jvm += ["-cp", values["classpath"]]
    if not any(a.startswith("-Djava.library.path") for a in jvm):
        jvm.append("-Djava.library.path=" + natives_dir)
    if opts.get("agent"):
        jvm.insert(0, opts["agent"])
    if opts.get("fullscreen"):
        game.append("--fullscreen")
    if opts.get("server"):
        host, _, port = opts["server"].partition(":")
        game += ["--server", host]
        if port:
            game += ["--port", port]
    if width and height and "--width" not in game and not opts.get("fullscreen"):
        game += ["--width", str(width), "--height", str(height)]
    mem = []
    if opts.get("ram_min"):
        mem.append(f"-Xms{int(opts['ram_min'])}M")
    if opts.get("ram_max"):
        mem.append(f"-Xmx{int(opts['ram_max'])}M")
    extra = [a for a in re.split(r"\s+", (opts.get("jvm_args") or "").strip()) if a]
    cmd = [java] + mem + extra + jvm + [data["mainClass"]] + game
    extra_game = [a for a in re.split(r"\s+", (opts.get("game_args") or "").strip()) if a]
    return cmd + extra_game


def required_java(data):
    jv = data.get("javaVersion") or {}
    return int(jv.get("majorVersion", 8))
