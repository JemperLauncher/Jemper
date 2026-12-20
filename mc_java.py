import os
import re
import shutil
import subprocess
import platform
import zipfile
import tarfile

import mc_net

IS_WINDOWS = platform.system() == "Windows"
EXE = "javaw.exe" if IS_WINDOWS else "java"
ADOPTIUM = "https://api.adoptium.net/v3/binary/latest/{major}/ga/{os}/{arch}/jre/hotspot/normal/eclipse"


def _flags():
    return 0x08000000 if IS_WINDOWS else 0


def java_version(path):
    try:
        exe = path
        if IS_WINDOWS and os.path.basename(path).lower() == "javaw.exe":
            alt = os.path.join(os.path.dirname(path), "java.exe")
            exe = alt if os.path.isfile(alt) else path
        out = subprocess.run([exe, "-version"], capture_output=True, text=True, timeout=10,
                             creationflags=_flags())
        text = (out.stderr or "") + (out.stdout or "")
        m = re.search(r'version "([^"]+)"', text)
        if not m:
            return None
        v = m.group(1)
        if v.startswith("1."):
            major = int(v.split(".")[1])
        else:
            major = int(re.match(r"\d+", v).group(0))
        return {"version": v, "major": major, "bits64": "64-Bit" in text}
    except Exception:
        return None


def _candidates():
    out = []
    home = os.environ.get("JAVA_HOME")
    if home:
        out.append(os.path.join(home, "bin", EXE))
    which = shutil.which("javaw" if IS_WINDOWS else "java")
    if which:
        out.append(which)
    roots = []
    if IS_WINDOWS:
        for env in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA", "APPDATA"):
            base = os.environ.get(env)
            if not base:
                continue
            for sub in ("Java", "Eclipse Adoptium", "Eclipse Foundation", "Microsoft", "Zulu", "BellSoft",
                        "Amazon Corretto", "AdoptOpenJDK", "Semeru", os.path.join("Programs", "Eclipse Adoptium")):
                roots.append(os.path.join(base, sub))
        pk = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Packages",
                          "Microsoft.4297127D64EC6_8wekyb3d8bbwe", "LocalCache", "Local", "runtime")
        roots.append(pk)
        roots.append(os.path.join(os.environ.get("APPDATA", ""), ".minecraft", "runtime"))
        roots.append(os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Minecraft Launcher", "runtime"))
    else:
        roots += ["/usr/lib/jvm", "/Library/Java/JavaVirtualMachines", os.path.expanduser("~/.sdkman/candidates/java"),
                  os.path.expanduser("~/.minecraft/runtime")]
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        for dirpath, dirs, files in os.walk(root):
            depth = dirpath[len(root):].count(os.sep)
            if EXE in files and os.path.basename(dirpath) == "bin":
                out.append(os.path.join(dirpath, EXE))
            if depth >= 5:
                dirs[:] = []
    return out


def exes_in(root):
    out = []
    for dirpath, dirs, files in os.walk(root):
        if os.path.basename(dirpath) == "bin":
            for n in files:
                if n.lower() in ("java.exe", "javaw.exe", "java"):
                    out.append(os.path.join(dirpath, n))
        if dirpath[len(root):].count(os.sep) >= 3:
            dirs[:] = []
    return out


def runtime_dir(base):
    return os.path.join(base, "runtime")


def find_javas(extra=(), managed=None):
    paths = list(extra)
    if managed and os.path.isdir(managed):
        for dirpath, dirs, files in os.walk(managed):
            if EXE in files and os.path.basename(dirpath) == "bin":
                paths.append(os.path.join(dirpath, EXE))
    paths += _candidates()
    seen = set()
    out = []
    for p in paths:
        if not p or not os.path.isfile(p):
            continue
        key = os.path.normcase(os.path.realpath(p))
        if key in seen:
            continue
        seen.add(key)
        info = java_version(p)
        if info:
            info["path"] = p
            out.append(info)
    out.sort(key=lambda j: j["major"])
    return out


def pick_java(javas, major):
    exact = [j for j in javas if j["major"] == major]
    if exact:
        return exact[-1]
    higher = [j for j in javas if j["major"] > major and (major > 8 or j["major"] == 8)]
    if major >= 17:
        higher = [j for j in javas if j["major"] >= major]
    return higher[0] if higher else None


def download_runtime(managed, major, task=None):
    arch = "x64"
    osn = "windows" if IS_WINDOWS else ("mac" if platform.system() == "Darwin" else "linux")
    if platform.machine().lower() in ("arm64", "aarch64"):
        arch = "aarch64"
    url = ADOPTIUM.format(major=major, os=osn, arch=arch)
    dest_root = os.path.join(managed, f"java-{major}")
    os.makedirs(managed, exist_ok=True)
    archive = os.path.join(managed, f"java-{major}.pkg")
    if task:
        task.set(None, f"Downloading Java {major}")
    with mc_net.request(url, timeout=60) as r, open(archive, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        if task and total:
            task.add_total(total)
        while True:
            chunk = r.read(1 << 17)
            if not chunk:
                break
            f.write(chunk)
            if task:
                task.add_bytes(len(chunk))
    shutil.rmtree(dest_root, ignore_errors=True)
    os.makedirs(dest_root, exist_ok=True)
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            z.extractall(dest_root)
    else:
        with tarfile.open(archive) as t:
            t.extractall(dest_root)
    os.remove(archive)
    for dirpath, dirs, files in os.walk(dest_root):
        if EXE in files and os.path.basename(dirpath) == "bin":
            exe = os.path.join(dirpath, EXE)
            if not IS_WINDOWS:
                os.chmod(exe, 0o755)
            return exe
    raise RuntimeError("Java runtime archive had no java executable")
