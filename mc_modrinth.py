import os
import io
import re
import json
import urllib.parse
import zipfile
import hashlib

import mc_net

API = "https://api.modrinth.com/v2"
KINDS = {"mod": "mods", "resourcepack": "resourcepacks", "shader": "shaderpacks", "modpack": None,
         "datapack": "datapacks"}


def _q(params):
    return urllib.parse.urlencode(params)


VER_RE = re.compile(r"^(\d+(\.\d+){1,2}(-(pre|rc)\d+)?|\d{2}w\d{2}[a-z]|\d+(\.\d+)*-(pre|rc)\d+)$")
LOADERS = ("fabric", "quilt", "forge", "neoforge")


def search(query, kind="mod", mc=None, loader=None, offset=0, limit=20, sort="relevance"):
    facets = [[f"project_type:{kind}"]]
    if mc and VER_RE.match(mc):
        facets.append([f"versions:{mc}"])
    if loader in LOADERS and kind == "mod":
        facets.append([f"categories:{loader}"])
    params = {"query": query or "", "facets": json.dumps(facets), "offset": offset, "limit": limit, "index": sort}
    data = mc_net.get_json(f"{API}/search?{_q(params)}")
    return {"total": data.get("total_hits", 0), "hits": [{
        "id": h["project_id"], "slug": h["slug"], "title": h["title"], "desc": h.get("description", ""),
        "icon": h.get("icon_url"), "downloads": h.get("downloads", 0), "author": h.get("author", ""),
        "kind": h.get("project_type", kind)} for h in data.get("hits", [])]}


def project_versions(pid, mc=None, loader=None):
    params = {}
    if mc:
        params["game_versions"] = json.dumps([mc])
    if loader and loader != "vanilla":
        params["loaders"] = json.dumps([loader])
    q = ("?" + _q(params)) if params else ""
    data = mc_net.get_json(f"{API}/project/{pid}/version{q}")
    return [{"id": v["id"], "name": v["name"], "number": v["version_number"], "type": v["version_type"],
             "mc": v["game_versions"], "loaders": v["loaders"], "date": v["date_published"],
             "files": v["files"], "deps": v.get("dependencies", []), "project_id": v["project_id"]} for v in data]


def get_version(vid):
    return mc_net.get_json(f"{API}/version/{vid}")


def best_file(version):
    files = version["files"]
    for f in files:
        if f.get("primary"):
            return f
    return files[0] if files else None


def install_file(version, dest_dir, task=None):
    f = best_file(version)
    if not f:
        raise RuntimeError("Version has no files")
    dest = os.path.join(dest_dir, os.path.basename(f["filename"]))
    hashes = f.get("hashes", {})
    mc_net.download(f["url"], dest, sha1=hashes.get("sha1"), sha512=hashes.get("sha512"),
                    progress=task.add_bytes if task else None, cancel=task.cancel if task else None)
    return dest, f


def install_with_deps(pid_or_version, dest_dir, mc, loader, task=None, installed=None, depth=0):
    installed = installed if installed is not None else {}
    if isinstance(pid_or_version, dict):
        ver = pid_or_version
    else:
        versions = project_versions(pid_or_version, mc, loader)
        if not versions:
            raise RuntimeError("No compatible version for this Minecraft/loader")
        order = {"release": 0, "beta": 1, "alpha": 2}
        versions.sort(key=lambda v: (order.get(v["type"], 3), ""), reverse=False)
        ver = get_version(versions[0]["id"])
    if ver["project_id"] in installed:
        return installed
    path, f = install_file(ver, dest_dir, task)
    installed[ver["project_id"]] = {"file": os.path.basename(path), "version": ver["id"], "name": ver.get("name", "")}
    if depth < 4:
        for dep in ver.get("dependencies", []):
            if dep.get("dependency_type") != "required":
                continue
            if dep.get("version_id"):
                try:
                    dv = get_version(dep["version_id"])
                except Exception:
                    continue
                install_with_deps(dv, dest_dir, mc, loader, task, installed, depth + 1)
            elif dep.get("project_id") and dep["project_id"] not in installed:
                try:
                    install_with_deps(dep["project_id"], dest_dir, mc, loader, task, installed, depth + 1)
                except Exception:
                    pass
    return installed


def hash_of(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def identify(paths):
    hashes = {}
    for p in paths:
        try:
            hashes[hash_of(p)] = p
        except OSError:
            pass
    if not hashes:
        return {}
    data = mc_net.get_json(f"{API}/version_files", {"hashes": list(hashes), "algorithm": "sha1"}, method="POST")
    return {hashes[h]: v for h, v in data.items() if h in hashes}


def find_updates(paths, mc, loader):
    hashes = {}
    for p in paths:
        try:
            hashes[hash_of(p)] = p
        except OSError:
            pass
    if not hashes:
        return {}
    body = {"hashes": list(hashes), "algorithm": "sha1",
            "loaders": [loader] if loader and loader != "vanilla" else [], "game_versions": [mc]}
    data = mc_net.get_json(f"{API}/version_files/update", body, method="POST")
    out = {}
    for h, v in data.items():
        if h not in hashes:
            continue
        f = best_file(v)
        if f and f.get("hashes", {}).get("sha1") != h:
            out[hashes[h]] = v
    return out


def read_mrpack(path):
    with zipfile.ZipFile(path) as z:
        index = json.loads(z.read("modrinth.index.json").decode("utf-8"))
    return index


def install_mrpack(path, game_dir, task=None):
    with zipfile.ZipFile(path) as z:
        index = json.loads(z.read("modrinth.index.json").decode("utf-8"))
        files = [f for f in index.get("files", []) if f.get("env", {}).get("client", "required") != "unsupported"]
        if task:
            task.add_total(sum(f.get("fileSize", 0) for f in files))
        for f in files:
            rel = f["path"].replace("\\", "/")
            if rel.startswith("/") or ".." in rel.split("/"):
                continue
            dest = os.path.join(game_dir, *rel.split("/"))
            mc_net.download(f["downloads"][0], dest, sha1=f.get("hashes", {}).get("sha1"),
                            sha512=f.get("hashes", {}).get("sha512"),
                            progress=task.add_bytes if task else None, cancel=task.cancel if task else None)
        for prefix in ("overrides/", "client-overrides/"):
            for info in z.infolist():
                n = info.filename
                if not n.startswith(prefix) or info.is_dir():
                    continue
                rel = n[len(prefix):]
                if rel.startswith("/") or ".." in rel.split("/"):
                    continue
                dest = os.path.join(game_dir, *rel.split("/"))
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with z.open(info) as src, open(dest, "wb") as out:
                    out.write(src.read())
    deps = index.get("dependencies", {})
    loader = None
    lver = None
    for k in ("fabric-loader", "quilt-loader", "forge", "neoforge"):
        if k in deps:
            loader = k.replace("-loader", "")
            lver = deps[k]
    return {"name": index.get("name", "Modpack"), "mc": deps.get("minecraft"), "loader": loader or "vanilla",
            "loader_version": lver}


def export_mrpack(game_dir, dest, name, mc, loader, loader_version, version="1.0.0"):
    deps = {"minecraft": mc}
    key = {"fabric": "fabric-loader", "quilt": "quilt-loader"}.get(loader, loader)
    if loader != "vanilla" and loader_version:
        deps[key] = loader_version
    index = {"formatVersion": 1, "game": "minecraft", "versionId": version, "name": name, "files": [],
             "dependencies": deps}
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("modrinth.index.json", json.dumps(index))
        for sub in ("mods", "config", "resourcepacks", "shaderpacks"):
            base = os.path.join(game_dir, sub)
            if not os.path.isdir(base):
                continue
            for dirpath, _d, files in os.walk(base):
                for fn in files:
                    if fn.endswith(".disabled"):
                        continue
                    full = os.path.join(dirpath, fn)
                    rel = os.path.relpath(full, game_dir).replace(os.sep, "/")
                    z.write(full, "overrides/" + rel)
    return dest
