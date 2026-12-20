import os
import re
import json
import subprocess
import xml.etree.ElementTree as ET

import mc_net
import mc_java

FABRIC = "https://meta.fabricmc.net/v2"
QUILT = "https://meta.quiltmc.org/v3"
FORGE_PROMOS = "https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json"
FORGE_MAVEN = "https://maven.minecraftforge.net/net/minecraftforge/forge"
NEO_META = "https://maven.neoforged.net/releases/net/neoforged/neoforge/maven-metadata.xml"
NEO_MAVEN = "https://maven.neoforged.net/releases/net/neoforged/neoforge"

LOADERS = ["vanilla", "fabric", "quilt", "forge", "neoforge"]


def loader_versions(loader, mc):
    if loader == "fabric":
        data = mc_net.get_json(f"{FABRIC}/versions/loader/{mc}")
        return [d["loader"]["version"] for d in data]
    if loader == "quilt":
        data = mc_net.get_json(f"{QUILT}/versions/loader/{mc}")
        return [d["loader"]["version"] for d in data]
    if loader == "forge":
        promos = mc_net.get_json(FORGE_PROMOS).get("promos", {})
        out = []
        for key in (f"{mc}-recommended", f"{mc}-latest"):
            if key in promos and promos[key] not in out:
                out.append(promos[key])
        return out
    if loader == "neoforge":
        with mc_net.request(NEO_META) as r:
            root = ET.fromstring(r.read())
        vers = [v.text for v in root.iter("version")]
        parts = mc.split(".")
        if len(parts) >= 2 and parts[0] == "1":
            prefix = parts[1] + "." + (parts[2] if len(parts) > 2 else "0") + "."
        else:
            prefix = mc + "."
        found = [v for v in vers if v.startswith(prefix)]
        return list(reversed(found))
    return []


def _save_profile(shared, data):
    vid = data["id"]
    dest = os.path.join(shared, "versions", vid, f"{vid}.json")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return vid


def install_loader(loader, mc, version, shared, java_path, task=None):
    if loader in ("fabric", "quilt"):
        base = FABRIC if loader == "fabric" else QUILT
        data = mc_net.get_json(f"{base}/versions/loader/{mc}/{version}/profile/json")
        return _save_profile(shared, data)
    if loader in ("forge", "neoforge"):
        if loader == "forge":
            full = f"{mc}-{version}"
            url = f"{FORGE_MAVEN}/{full}/forge-{full}-installer.jar"
        else:
            url = f"{NEO_MAVEN}/{version}/neoforge-{version}-installer.jar"
        inst = os.path.join(shared, "installers", os.path.basename(url))
        if task:
            task.set(None, f"Downloading {loader} installer")
        mc_net.download(url, inst)
        profiles = os.path.join(shared, "launcher_profiles.json")
        if not os.path.isfile(profiles):
            with open(profiles, "w", encoding="utf-8") as f:
                json.dump({"profiles": {}, "version": 3}, f)
        vdir = os.path.join(shared, "versions")
        before = set(os.listdir(vdir)) if os.path.isdir(vdir) else set()
        if task:
            task.set(None, f"Running {loader} installer")
        exe = java_path
        if mc_java.IS_WINDOWS and os.path.basename(exe).lower() == "javaw.exe":
            alt = os.path.join(os.path.dirname(exe), "java.exe")
            if os.path.isfile(alt):
                exe = alt
        res = subprocess.run([exe, "-jar", inst, "--installClient", shared], capture_output=True,
                             text=True, timeout=1800, cwd=shared, creationflags=mc_java._flags())
        after = set(os.listdir(vdir)) if os.path.isdir(vdir) else set()
        new = [v for v in after - before if os.path.isfile(os.path.join(vdir, v, v + ".json"))]
        if new:
            return sorted(new)[0]
        for v in sorted(after):
            if loader in v.lower() and version.split("-")[0] in v:
                return v
        raise RuntimeError("Installer did not create a version: " + (res.stdout + res.stderr)[-300:])
    return mc
