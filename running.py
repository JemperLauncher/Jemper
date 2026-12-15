import os

try:
    import psutil
except ImportError:
    psutil = None

JAVA_NAMES = {"java.exe", "javaw.exe", "java"}
MC_MARKERS = ("net.minecraft", ".minecraft", "--gamedir")


def available():
    return psutil is not None


def _norm(path):
    return os.path.normcase(os.path.normpath(path)) if path else ""


def _under(exe, folder):
    folder = _norm(folder)
    return bool(exe and folder) and exe.startswith(folder.rstrip("\\/") + os.sep)


def snapshot():
    out = []
    if psutil is None:
        return out
    for p in psutil.process_iter(["name", "exe"]):
        try:
            name = (p.info.get("name") or "").lower()
            exe = _norm(p.info.get("exe") or "")
            cmd = ""
            if name in JAVA_NAMES:
                cmd = " ".join(p.cmdline()).lower()
            out.append((p, name, exe, cmd))
        except (psutil.Error, OSError):
            continue
    return out


def _custom_folder_ok(folder):
    return len([x for x in _norm(folder).replace("\\", "/").split("/") if x]) >= 2


def match(game, procs):
    found = []
    for p, name, exe, cmd in procs:
        hit = False
        if game.kind == "roblox":
            hit = name == "robloxplayerbeta.exe"
        elif game.kind == "studio":
            hit = name == "robloxstudiobeta.exe"
        elif game.kind == "minecraft":
            hit = name in JAVA_NAMES and any(m in cmd for m in MC_MARKERS)
        elif game.kind == "steam":
            hit = _under(exe, game.path)
        elif game.kind == "custom":
            entry = game.extra.get("entry")
            if entry is not None and entry.kind == "exe":
                folder = os.path.dirname(entry.target)
                hit = exe == _norm(entry.target) or (_custom_folder_ok(folder) and _under(exe, folder))
        if hit:
            found.append(p)
    return found


def scan(games):
    procs = snapshot()
    result = {}
    for g in games:
        m = match(g, procs)
        if m:
            result[g.id] = [p.pid for p in m]
    return result


def stop(game):
    if psutil is None:
        return 0
    victims = set()
    for p in match(game, snapshot()):
        victims.add(p)
        try:
            victims.update(p.children(recursive=True))
        except psutil.Error:
            pass
    for p in victims:
        try:
            p.terminate()
        except psutil.Error:
            pass
    _gone, alive = psutil.wait_procs(list(victims), timeout=4)
    for p in alive:
        try:
            p.kill()
        except psutil.Error:
            pass
    return len(victims)
