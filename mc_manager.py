import os
import re
import io
import json
import time
import uuid
import shutil
import zipfile
import threading
import subprocess
from collections import deque

import settings
import mc_net
import mc_core
import mc_java
import mc_auth
import mc_loaders
import mc_modrinth
import mc_detect

JVM_PRESETS = {
    "default": "",
    "aikar": "-XX:+UseG1GC -XX:+ParallelRefProcEnabled -XX:MaxGCPauseMillis=200 -XX:+UnlockExperimentalVMOptions "
             "-XX:+DisableExplicitGC -XX:+AlwaysPreTouch -XX:G1NewSizePercent=30 -XX:G1MaxNewSizePercent=40 "
             "-XX:G1HeapRegionSize=8M -XX:G1ReservePercent=20 -XX:G1HeapWastePercent=5 -XX:G1MixedGCCountTarget=4 "
             "-XX:InitiatingHeapOccupancyPercent=15 -XX:G1MixedGCLiveThresholdPercent=90 "
             "-XX:G1RSetUpdatingPauseTimePercent=5 -XX:SurvivorRatio=32 -XX:+PerfDisableSharedMem "
             "-XX:MaxTenuringThreshold=1",
    "zgc": "-XX:+UseZGC -XX:+ZGenerational",
    "lowend": "-XX:+UseSerialGC -Xss512k",
}

INSTANCE_DEFAULTS = {
    "name": "New instance", "mc": "", "loader": "vanilla", "loader_version": "", "version_id": "",
    "game_dir": "", "isolated": True, "java": "", "ram_max": 0, "ram_min": 0, "jvm_preset": "default",
    "jvm_args": "", "game_args": "", "width": 0, "height": 0, "fullscreen": False, "server": "",
    "account": "", "backup_on_launch": False, "color": "", "notes": "", "created": 0, "last_played": 0,
    "play_seconds": 0, "installed": False, "env": "", "mod_loader": "",
}


def _slug(name):
    s = re.sub(r"[^A-Za-z0-9_\-]+", "-", name).strip("-").lower()
    return s or "instance"


class Manager:
    def __init__(self, on_launch=None, on_exit=None, toast=None):
        self.lock = threading.RLock()
        self.tasks = {}
        self.procs = {}
        self.logs = {}
        self.started = {}
        self.pending = {}
        self.on_launch = on_launch
        self.on_exit = on_exit
        self.toast = toast or (lambda *a, **k: None)
        self.ms_flow = None
        self.exit_info = {}
        self.pool_threads = []

    def root(self):
        r = settings.get("mc_root", "") or os.path.join(settings.APP_DIR, "minecraft")
        os.makedirs(r, exist_ok=True)
        return r

    def shared_dir(self):
        d = os.path.join(self.root(), "shared")
        os.makedirs(d, exist_ok=True)
        return d

    def inst_root(self):
        d = os.path.join(self.root(), "instances")
        os.makedirs(d, exist_ok=True)
        return d

    def inst_dir(self, iid):
        return os.path.join(self.inst_root(), iid)

    def runtime_dir(self):
        return os.path.join(self.root(), "runtime")

    def store(self):
        reuse = [p for p in (settings.get("mc_reuse", []) or []) if os.path.isdir(p)]
        return mc_core.VersionStore(self.shared_dir(), reuse)

    def _spawn(self, title, fn):
        tid = uuid.uuid4().hex[:8]
        task = mc_net.Task(tid, title)
        self.tasks[tid] = task

        def run():
            try:
                task.result = fn(task)
            except InterruptedError:
                task.error = "cancelled"
            except Exception as e:
                task.error = str(e) or e.__class__.__name__
                self._log_exc(task.title)
            task.pct = 100.0 if not task.error else task.pct
            task.done = True
            task.finished = time.time()
        t = threading.Thread(target=run, daemon=True)
        t.start()
        return tid

    def _log_exc(self, name):
        import traceback
        try:
            with open(os.path.join(settings.APP_DIR, "jemper.log"), "a", encoding="utf-8") as f:
                f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] mc: {name}\n{traceback.format_exc()}\n")
        except OSError:
            pass

    def task_views(self):
        now = time.time()
        for tid in [k for k, t in self.tasks.items() if t.done and now - getattr(t, "finished", now) > 120]:
            del self.tasks[tid]
        return [t.view() for t in self.tasks.values()]

    def task_result(self, tid):
        t = self.tasks.get(tid)
        return t.view() | {"result": t.result} if t else None

    def cancel_task(self, tid):
        t = self.tasks.get(tid)
        if t:
            t.cancel.set()
        return True

    def dismiss_task(self, tid):
        self.tasks.pop(tid, None)
        return True

    def instances(self):
        out = []
        root = self.inst_root()
        for n in sorted(os.listdir(root)):
            p = os.path.join(root, n, "instance.json")
            if os.path.isfile(p):
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        d = json.load(f)
                except (OSError, json.JSONDecodeError):
                    continue
                out.append(self._norm(n, d))
        out.sort(key=lambda i: (-i.get("last_played", 0), i["name"].lower()))
        return out

    def _norm(self, iid, d):
        inst = dict(INSTANCE_DEFAULTS)
        inst.update(d)
        inst["id"] = iid
        inst["running"] = iid in self.procs and self.procs[iid].poll() is None
        inst["resolved_dir"] = self.game_dir(inst)
        return inst

    def get(self, iid):
        p = os.path.join(self.inst_dir(iid), "instance.json")
        if not os.path.isfile(p):
            return None
        with open(p, "r", encoding="utf-8") as f:
            return self._norm(iid, json.load(f))

    def game_dir(self, inst):
        if inst.get("game_dir"):
            return inst["game_dir"]
        return os.path.join(self.inst_dir(inst["id"]), "minecraft")

    def save(self, inst):
        iid = inst["id"]
        d = {k: inst.get(k, v) for k, v in INSTANCE_DEFAULTS.items()}
        os.makedirs(self.inst_dir(iid), exist_ok=True)
        tmp = os.path.join(self.inst_dir(iid), "instance.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)
        os.replace(tmp, os.path.join(self.inst_dir(iid), "instance.json"))
        return self.get(iid)

    def create(self, data):
        name = (data.get("name") or "").strip() or "New instance"
        base = _slug(name)
        iid = base
        n = 2
        while os.path.exists(self.inst_dir(iid)):
            iid = f"{base}-{n}"
            n += 1
        inst = dict(INSTANCE_DEFAULTS)
        for k, v in (settings.get("mc_new_defaults", {}) or {}).items():
            if k in INSTANCE_DEFAULTS and k not in data:
                inst[k] = v
        for k in INSTANCE_DEFAULTS:
            if k in data:
                inst[k] = data[k]
        inst["name"] = name
        inst["id"] = iid
        inst["created"] = time.time()
        inst["installed"] = bool(data.get("version_id")) and data.get("loader") == "custom"
        if inst["loader"] == "custom" and not inst["mc"]:
            inst["mc"] = inst["version_id"]
        os.makedirs(os.path.join(self.inst_dir(iid), "minecraft"), exist_ok=True)
        return self.save(inst)

    def update(self, iid, patch):
        inst = self.get(iid)
        if not inst:
            return None
        reinstall = False
        for k, v in patch.items():
            if k in INSTANCE_DEFAULTS and k not in ("created",):
                if k in ("mc", "loader", "loader_version") and inst.get(k) != v:
                    reinstall = True
                inst[k] = v
        if reinstall and inst["loader"] != "custom":
            inst["installed"] = False
        return self.save(inst)

    def delete(self, iid, wipe=True):
        if iid in self.procs and self.procs[iid].poll() is None:
            return False
        d = self.inst_dir(iid)
        inst = self.get(iid)
        if inst and not inst.get("game_dir") and wipe:
            shutil.rmtree(d, ignore_errors=True)
        else:
            for n in ("instance.json", "natives", "backups"):
                p = os.path.join(d, n)
                if os.path.isdir(p):
                    shutil.rmtree(p, ignore_errors=True)
                elif os.path.isfile(p):
                    os.remove(p)
            try:
                os.rmdir(d)
            except OSError:
                pass
        return True

    def duplicate(self, iid):
        inst = self.get(iid)
        if not inst:
            return None
        new = self.create({k: inst[k] for k in INSTANCE_DEFAULTS if k not in ("created", "last_played", "play_seconds")}
                          | {"name": inst["name"] + " copy", "game_dir": ""})
        src = self.game_dir(inst)
        dst = self.game_dir(new)
        if os.path.isdir(src):
            shutil.copytree(src, dst, dirs_exist_ok=True)
        return new

    def accounts(self):
        p = os.path.join(self.root(), "accounts.json")
        try:
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError):
            return {"list": [], "selected": ""}

    def _save_accounts(self, data):
        p = os.path.join(self.root(), "accounts.json")
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, p)

    def accounts_view(self):
        data = self.accounts()
        return {"selected": data.get("selected", ""), "list": [
            {k: a.get(k) for k in ("id", "type", "name", "uuid")} for a in data["list"]]}

    def add_offline(self, name):
        acc = mc_auth.make_offline(name)
        data = self.accounts()
        data["list"] = [a for a in data["list"] if a["id"] != acc["id"]] + [acc]
        data["selected"] = acc["id"]
        self._save_accounts(data)
        return self.accounts_view()

    def add_ely(self, username, password, totp=""):
        acc = mc_auth.ely_login(username.strip(), password, totp)
        data = self.accounts()
        data["list"] = [a for a in data["list"] if a["id"] != acc["id"]] + [acc]
        data["selected"] = acc["id"]
        self._save_accounts(data)
        return self.accounts_view()

    def import_accounts(self, path):
        found = []
        cur = os.path.abspath(path)
        for _ in range(3):
            for fn in ("tlauncher_profiles.json", "launcher_profiles.json", "launcher_accounts.json"):
                p = os.path.join(cur, fn)
                if os.path.isfile(p):
                    found.append(p)
            nxt = os.path.dirname(cur)
            if nxt == cur:
                break
            cur = nxt
        data = self.accounts()
        have = {a["id"] for a in data["list"]}
        added, skipped, relogin = [], [], []
        for p in found:
            try:
                with open(p, "r", encoding="utf-8") as f:
                    js = json.load(f)
            except (OSError, json.JSONDecodeError):
                continue
            client = js.get("clientToken", "")
            entries = []
            db = js.get("authenticationDatabase")
            if isinstance(db, dict):
                entries += list(db.items())
            acc = js.get("accounts")
            if isinstance(acc, dict):
                entries += list(acc.items())
            for key, e in entries:
                if not isinstance(e, dict):
                    continue
                prof = e.get("minecraftProfile") or {}
                name = prof.get("name") or e.get("displayName") or e.get("username") or ""
                raw = (prof.get("id") or e.get("uuid") or "").replace("-", "")
                typ = str(e.get("type") or e.get("accountType") or e.get("userType") or "").lower()
                token = e.get("accessToken") or ""
                if not name:
                    continue
                if "microsoft" in typ or "xbox" in typ or "msa" in typ:
                    skipped.append(name)
                    continue
                if "ely" in typ and len(raw) == 32 and token:
                    a = {"type": "ely", "name": name, "uuid": str(uuid.UUID(raw)), "id": "ely:" + raw, "token": token, "client": e.get("clientToken") or client}
                elif "ely" in typ:
                    relogin.append(name)
                    continue
                elif mc_auth.NAME_RE.match(name):
                    a = mc_auth.make_offline(name)
                else:
                    continue
                if a["id"] in have:
                    continue
                have.add(a["id"])
                data["list"].append(a)
                added.append(name)
        if added:
            if not data.get("selected"):
                data["selected"] = data["list"][0]["id"]
            self._save_accounts(data)
        return {"added": added, "skipped": skipped, "relogin": relogin, "accounts": self.accounts_view()}

    def select_account(self, aid):
        data = self.accounts()
        if any(a["id"] == aid for a in data["list"]):
            data["selected"] = aid
            self._save_accounts(data)
        return self.accounts_view()

    def remove_account(self, aid):
        data = self.accounts()
        data["list"] = [a for a in data["list"] if a["id"] != aid]
        if data["selected"] == aid:
            data["selected"] = data["list"][0]["id"] if data["list"] else ""
        self._save_accounts(data)
        return self.accounts_view()

    def ms_start(self):
        cid = (settings.get("mc_client_id", "") or "").strip()
        if not cid:
            return {"ok": False, "error": "client_id_missing"}
        try:
            r = mc_auth.device_start(cid)
        except Exception as e:
            return {"ok": False, "error": str(e)}
        self.ms_flow = {"device_code": r["device_code"], "interval": r.get("interval", 5), "expires": time.time() + r.get("expires_in", 900),
                        "state": "pending", "error": "", "last": 0}
        return {"ok": True, "code": r["user_code"], "url": r.get("verification_uri", "https://microsoft.com/link"),
                "message": r.get("message", "")}

    def ms_poll(self):
        f = self.ms_flow
        if not f:
            return {"state": "none"}
        if f["state"] != "pending":
            return {"state": f["state"], "error": f["error"]}
        if time.time() > f["expires"]:
            f["state"], f["error"] = "error", "expired"
            return {"state": "error", "error": "expired"}
        if time.time() - f["last"] < f["interval"]:
            return {"state": "pending"}
        f["last"] = time.time()
        cid = settings.get("mc_client_id", "")
        try:
            r = mc_auth.device_poll(cid, f["device_code"])
            if r["status"] == "pending":
                return {"state": "pending"}
            if r["status"] == "error":
                f["state"], f["error"] = "error", r["error"]
                return {"state": "error", "error": r["error"]}
            f["state"] = "working"
            acc = mc_auth.login_from_ms(r["access_token"], r["refresh_token"])
            data = self.accounts()
            data["list"] = [a for a in data["list"] if a["id"] != acc["id"]] + [acc]
            data["selected"] = acc["id"]
            self._save_accounts(data)
            f["state"] = "ok"
            return {"state": "ok"}
        except Exception as e:
            f["state"], f["error"] = "error", str(e)
            self._log_exc("ms login")
            return {"state": "error", "error": str(e)}

    def pick_account(self, inst):
        data = self.accounts()
        aid = inst.get("account") or data.get("selected")
        for a in data["list"]:
            if a["id"] == aid:
                if a["type"] in ("microsoft", "ely"):
                    fresh = mc_auth.ensure_fresh(a, settings.get("mc_client_id", ""))
                    if fresh is not a:
                        data["list"] = [fresh if x["id"] == aid else x for x in data["list"]]
                        self._save_accounts(data)
                    a = fresh
                return dict(a, user_type={"microsoft": "msa", "ely": "mojang"}.get(a["type"], "legacy"))
        raise RuntimeError("no_account")

    _det_cache = None

    def warm(self):
        try:
            self.detect()
            self.javas(force=True)
        except Exception:
            self._log_exc("warm")

    def detect(self):
        r = mc_detect.detect(settings.get("mc_sources", []) or [])
        self._det_cache = r
        reuse = settings.get("mc_reuse", []) or []
        for s in r["sources"]:
            s["reuse"] = s["dir"] in reuse
        return r

    def add_source(self, path):
        if not path or not os.path.isdir(path):
            return False
        path = mc_detect.normalize_dir(path)
        src = list(settings.get("mc_sources", []) or [])
        if path not in src:
            src.append(path)
            settings.set("mc_sources", src)
        return True

    def remove_source(self, path):
        settings.set("mc_sources", [p for p in (settings.get("mc_sources", []) or []) if p != path])
        settings.set("mc_reuse", [p for p in (settings.get("mc_reuse", []) or []) if p != path])
        return True

    def import_launcher_settings(self, path):
        r = mc_detect.read_launcher_settings(path)
        if not r:
            return {"error": "no_launcher_settings"}
        defaults = dict(settings.get("mc_new_defaults", {}) or {})
        applied = []
        for k in ("width", "height", "fullscreen", "jvm_args", "game_args"):
            if k in r:
                defaults[k] = r[k]
                applied.append(k)
        settings.set("mc_new_defaults", defaults)
        if r.get("ram_max"):
            settings.set("mc_ram_max", r["ram_max"])
            applied.append("ram_max")
        if r.get("java") and os.path.isfile(r["java"]):
            settings.set("mc_default_java", r["java"])
            applied.append("java")
        if "hide_on_launch" in r:
            settings.set("mc_hide_on_launch", r["hide_on_launch"])
            applied.append("hide_on_launch")
        try:
            ia = self.import_accounts(path)
            if ia["added"]:
                applied.append("accounts")
        except Exception:
            self._log_exc("import accounts")
        nick = r.get("nickname")
        if nick and not any(a.get("name") == nick for a in self.accounts()["list"]):
            try:
                self.add_offline(nick)
                applied.append("nickname")
            except Exception:
                pass
        self._java_cache = (0, None)
        return {"ok": True, "applied": applied, "values": {k: v for k, v in r.items() if k != "file"}}

    def set_reuse(self, path, on):
        cur = [p for p in (settings.get("mc_reuse", []) or []) if p != path]
        if on:
            cur.append(path)
        settings.set("mc_reuse", cur)
        return True

    _java_cache = (0, None)

    def javas(self, force=False):
        ts, val = self._java_cache
        if val is not None and not force and time.time() - ts < 120:
            return val
        val = self._javas()
        self._java_cache = (time.time(), val)
        return val

    def _javas(self):
        dj = settings.get("mc_default_java", "")
        extra = [dj if isinstance(dj, str) else ""]
        extra += [i["java"] for i in self.instances() if i.get("java")]
        for s in (self._det_cache or {}).get("sources", []):
            if s.get("jre"):
                extra += mc_java.exes_in(s["jre"])
        return mc_java.find_javas([e for e in extra if e], self.runtime_dir())

    def _resolve_java(self, inst, major, task=None, allow_download=True):
        if inst.get("java") and os.path.isfile(inst["java"]):
            return inst["java"]
        dj = settings.get("mc_default_java", "")
        if isinstance(dj, str) and dj and os.path.isfile(dj):
            return dj
        j = mc_java.pick_java(self.javas(), major)
        if j:
            return j["path"]
        if not allow_download:
            raise RuntimeError("java_missing")
        return mc_java.download_runtime(self.runtime_dir(), major, task)

    def install(self, iid):
        inst = self.get(iid)
        if not inst:
            return None
        return self._spawn(f"Install {inst['name']}", lambda t: self._install(iid, t))

    def _install(self, iid, task):
        inst = self.get(iid)
        store = self.store()
        if inst["loader"] == "custom":
            vid = inst["version_id"]
            data = mc_core.install_version(store, vid, task)
        else:
            vanilla = mc_core.install_version(store, inst["mc"], task)
            vid = inst["mc"]
            if inst["loader"] != "vanilla":
                java = self._resolve_java(inst, mc_core.required_java(vanilla), task)
                lv = inst["loader_version"]
                if not lv:
                    vs = mc_loaders.loader_versions(inst["loader"], inst["mc"])
                    if not vs:
                        raise RuntimeError(f"No {inst['loader']} for {inst['mc']}")
                    lv = vs[0]
                    inst["loader_version"] = lv
                task.set(None, f"Installing {inst['loader']} {lv}")
                vid = mc_loaders.install_loader(inst["loader"], inst["mc"], lv, store.shared, java, task)
                data = mc_core.install_version(store, vid, task)
            else:
                data = vanilla
        inst["version_id"] = vid
        inst["installed"] = True
        self.save(inst)
        return {"version_id": vid, "java": mc_core.required_java(data)}

    def launch(self, iid):
        inst = self.get(iid)
        if not inst:
            return None
        if iid in self.procs and self.procs[iid].poll() is None:
            return None
        return self._spawn(f"Launch {inst['name']}", lambda t: self._launch(iid, t))

    @staticmethod
    def auto_ram():
        try:
            import psutil
            total = psutil.virtual_memory().total // 1048576
        except Exception:
            return 2048
        return int(max(2048, min(8192, total // 2 // 512 * 512)))

    def _launch(self, iid, task):
        inst = self.get(iid)
        task.set(2, "Preparing")
        account = self.pick_account(inst)
        if not inst["installed"] or not inst["version_id"]:
            self._install(iid, task)
            inst = self.get(iid)
        store = self.store()
        vid = inst["version_id"]
        data = mc_core.install_version(store, vid, task)
        gdir = self.game_dir(inst)
        os.makedirs(gdir, exist_ok=True)
        java = self._resolve_java(inst, mc_core.required_java(data), task)
        if settings.get("mc_backup_on_launch", False) or inst.get("backup_on_launch"):
            task.set(None, "Backing up worlds")
            try:
                self.backup_all(iid)
            except Exception:
                self._log_exc("backup")
        task.set(96, "Extracting natives")
        natives = os.path.join(self.inst_dir(iid), "natives")
        mc_core.extract_natives(store, vid, data, natives)
        idx_path = os.path.join(store.shared, "assets", "indexes", data.get("assetIndex", {}).get("id", "") + ".json")
        legacy = None
        if os.path.isfile(idx_path):
            with open(idx_path, "r", encoding="utf-8") as f:
                legacy = mc_core.prepare_legacy_assets(store, json.load(f), data["assetIndex"]["id"], gdir)
        ram = inst["ram_max"] or settings.get("mc_ram_max", 0) or self.auto_ram()
        jvm = inst["jvm_args"] or JVM_PRESETS.get(inst["jvm_preset"], "")
        if not inst["jvm_args"] and not inst["jvm_preset"] == "default":
            jvm = JVM_PRESETS.get(inst["jvm_preset"], "")
        opts = {"width": inst["width"], "height": inst["height"], "fullscreen": inst["fullscreen"],
                "server": inst["server"], "ram_max": ram, "ram_min": inst["ram_min"], "jvm_args": jvm,
                "game_args": inst["game_args"], "_legacy_assets": legacy}
        exe = java
        if mc_java.IS_WINDOWS and os.path.basename(java).lower() == "javaw.exe":
            alt = os.path.join(os.path.dirname(java), "java.exe")
            if os.path.isfile(alt):
                exe = alt
        if account["type"] == "ely":
            task.set(None, "Preparing Ely.by")
            inj = mc_auth.ensure_injector(os.path.join(self.root(), "authlib-injector.jar"))
            opts["agent"] = "-javaagent:" + inj + "=" + mc_auth.ELY_INJECTOR
        cmd = mc_core.build_command(store, vid, data, exe, gdir, account, opts, natives)
        env = os.environ.copy()
        for pair in (inst.get("env") or "").split(";"):
            if "=" in pair:
                k, v = pair.split("=", 1)
                env[k.strip()] = v.strip()
        log = deque(maxlen=4000)
        self.logs[iid] = log
        log.append("$ " + " ".join(self._mask(c, account) for c in cmd))
        flags = 0x08000000 if mc_java.IS_WINDOWS else 0
        proc = subprocess.Popen(cmd, cwd=gdir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                                creationflags=flags, text=True, encoding="utf-8", errors="replace")
        self.procs[iid] = proc
        self.started[iid] = time.time()
        inst["last_played"] = time.time()
        self.save(inst)
        threading.Thread(target=self._pump, args=(iid, proc, log), daemon=True).start()
        if self.on_launch:
            try:
                self.on_launch(inst)
            except Exception:
                self._log_exc("on_launch")
        return {"pid": proc.pid}

    @staticmethod
    def _mask(arg, account):
        tok = account.get("token")
        if tok and tok in arg:
            arg = arg.replace(tok, "***")
        return arg

    def _pump(self, iid, proc, log):
        try:
            for line in proc.stdout:
                log.append(line.rstrip("\r\n"))
        except Exception:
            pass
        code = proc.wait()
        elapsed = time.time() - self.started.get(iid, time.time())
        inst = self.get(iid)
        if inst:
            inst["play_seconds"] = inst.get("play_seconds", 0) + int(elapsed)
            self.save(inst)
        self.exit_info[iid] = {"code": code, "time": time.time(), "seen": False,
                               "analysis": self.analyze(iid) if code != 0 else []}
        if code != 0:
            self.toast("t:mc_crashed", "error")
        if self.on_exit:
            try:
                self.on_exit(inst, code)
            except Exception:
                self._log_exc("on_exit")

    def kill(self, iid):
        p = self.procs.get(iid)
        if p and p.poll() is None:
            p.terminate()
            return True
        return False

    def running_ids(self):
        return [i for i, p in self.procs.items() if p.poll() is None]

    def log_tail(self, iid, since=0):
        log = self.logs.get(iid)
        if log is None:
            return {"lines": [], "next": 0, "running": False}
        lines = list(log)
        total = len(lines)
        base = getattr(self, "_log_base", {}).get(iid, 0)
        start = max(0, since)
        return {"lines": lines[start:], "next": total, "running": iid in self.running_ids()}

    PATTERNS = [
        ("oom", r"java\.lang\.OutOfMemoryError|There is insufficient memory"),
        ("java_version", r"UnsupportedClassVersionError|has been compiled by a more recent version of the Java"),
        ("opengl", r"GLFW error 65542|WGL: The driver does not appear to support OpenGL|Pixel format not accelerated"),
        ("mixin", r"Mixin apply failed|MixinTransformerError|InvalidMixinException"),
        ("missing_dep", r"requires (?:any version of |version )|Incompatible mod set|Missing or unsupported mandatory dependencies|Unmet dependencies"),
        ("duplicate_mod", r"Duplicate mod|duplicate mods|found multiple copies"),
        ("main_class", r"Could not find or load main class|ClassNotFoundException: net\.minecraft\.client\.main"),
        ("bad_jvm_args", r"Unrecognized option|Could not create the Java Virtual Machine|Unrecognized VM option"),
        ("corrupt_jar", r"ZipException|invalid LOC header|Invalid or corrupt jarfile"),
        ("port", r"Address already in use|Failed to bind"),
        ("nosuchmethod", r"NoSuchMethodError|NoSuchFieldError|NoClassDefFoundError"),
    ]

    def analyze(self, iid):
        text = "\n".join(list(self.logs.get(iid, []))[-1500:])
        inst = self.get(iid)
        if inst:
            cr = os.path.join(self.game_dir(inst), "crash-reports")
            if os.path.isdir(cr):
                files = sorted((os.path.join(cr, f) for f in os.listdir(cr)), key=os.path.getmtime, reverse=True)
                if files and time.time() - os.path.getmtime(files[0]) < 600:
                    try:
                        with open(files[0], "r", encoding="utf-8", errors="replace") as f:
                            text += "\n" + f.read(60000)
                    except OSError:
                        pass
        out = []
        for code, pat in self.PATTERNS:
            m = re.search(pat, text)
            if m:
                line = ""
                for l in text.splitlines():
                    if re.search(pat, l):
                        line = l.strip()[:200]
                        break
                out.append({"code": code, "line": line})
        return out

    def consume_exit(self, iid):
        e = self.exit_info.get(iid)
        if e:
            e["seen"] = True
        return e

    def worlds(self, iid):
        inst = self.get(iid)
        d = os.path.join(self.game_dir(inst), "saves")
        out = []
        if os.path.isdir(d):
            for n in sorted(os.listdir(d)):
                p = os.path.join(d, n)
                if os.path.isdir(p):
                    out.append({"name": n, "modified": os.path.getmtime(p)})
        return out

    def backup_dir(self, iid):
        d = os.path.join(self.inst_dir(iid), "backups")
        os.makedirs(d, exist_ok=True)
        return d

    def backup_world(self, iid, world):
        inst = self.get(iid)
        src = os.path.join(self.game_dir(inst), "saves", world)
        if not os.path.isdir(src):
            raise FileNotFoundError(world)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dest = os.path.join(self.backup_dir(iid), f"{world}__{stamp}.zip")
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
            for dirpath, _d, files in os.walk(src):
                for fn in files:
                    if fn == "session.lock":
                        continue
                    full = os.path.join(dirpath, fn)
                    z.write(full, os.path.join(world, os.path.relpath(full, src)))
        self._prune_backups(iid)
        return dest

    def backup_all(self, iid):
        return [self.backup_world(iid, w["name"]) for w in self.worlds(iid)]

    def _prune_backups(self, iid):
        keep = int(settings.get("mc_keep_backups", 5) or 5)
        groups = {}
        for b in self.backups(iid):
            groups.setdefault(b["world"], []).append(b)
        for items in groups.values():
            items.sort(key=lambda b: b["time"], reverse=True)
            for old in items[keep:]:
                try:
                    os.remove(os.path.join(self.backup_dir(iid), old["file"]))
                except OSError:
                    pass

    def backups(self, iid):
        d = self.backup_dir(iid)
        out = []
        for fn in os.listdir(d):
            if fn.endswith(".zip") and "__" in fn:
                p = os.path.join(d, fn)
                out.append({"file": fn, "world": fn.split("__")[0], "time": os.path.getmtime(p),
                            "size": os.path.getsize(p)})
        out.sort(key=lambda b: b["time"], reverse=True)
        return out

    def restore_backup(self, iid, fn):
        inst = self.get(iid)
        if iid in self.running_ids():
            raise RuntimeError("running")
        path = os.path.join(self.backup_dir(iid), os.path.basename(fn))
        saves = os.path.join(self.game_dir(inst), "saves")
        os.makedirs(saves, exist_ok=True)
        world = os.path.basename(fn).split("__")[0]
        target = os.path.join(saves, world)
        if os.path.isdir(target):
            shutil.move(target, target + f"-before-restore-{int(time.time())}")
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                dest = os.path.normpath(os.path.join(saves, info.filename))
                if not dest.startswith(os.path.normpath(saves)):
                    continue
                if info.is_dir():
                    os.makedirs(dest, exist_ok=True)
                else:
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    with z.open(info) as s, open(dest, "wb") as o:
                        shutil.copyfileobj(s, o)
        return True

    def delete_backup(self, iid, fn):
        p = os.path.join(self.backup_dir(iid), os.path.basename(fn))
        if os.path.isfile(p):
            os.remove(p)
        return True

    @staticmethod
    def _mod_meta(path):
        info = {"name": "", "version": "", "loader": "", "icon": "", "desc": ""}
        try:
            with zipfile.ZipFile(path) as z:
                names = set(z.namelist())
                if "fabric.mod.json" in names:
                    d = json.loads(z.read("fabric.mod.json").decode("utf-8", "replace"))
                    info.update(name=d.get("name", ""), version=str(d.get("version", "")), loader="fabric",
                                desc=d.get("description", ""))
                    ic = d.get("icon")
                    if isinstance(ic, dict) and ic:
                        ic = ic[max(ic, key=lambda k: int(re.sub(r"\D", "", k) or 0))]
                    info["icon"] = ic or ""
                elif "quilt.mod.json" in names:
                    d = json.loads(z.read("quilt.mod.json").decode("utf-8", "replace"))
                    ql = d.get("quilt_loader", {})
                    meta = ql.get("metadata", {})
                    ic = meta.get("icon")
                    if isinstance(ic, dict) and ic:
                        ic = ic[max(ic, key=lambda k: int(re.sub(r"\D", "", k) or 0))]
                    info.update(name=meta.get("name", ""), version=str(ql.get("version", "")), loader="quilt",
                                desc=meta.get("description", ""), icon=ic or "")
                elif "META-INF/neoforge.mods.toml" in names or "META-INF/mods.toml" in names:
                    neo = "META-INF/neoforge.mods.toml" in names
                    t = z.read("META-INF/neoforge.mods.toml" if neo else "META-INF/mods.toml").decode("utf-8", "replace")
                    nm = re.search(r'displayName\s*=\s*"([^"]+)"', t)
                    v = re.search(r'^\s*version\s*=\s*"([^"]+)"', t, re.M)
                    lg = re.search(r'logoFile\s*=\s*"([^"]+)"', t)
                    ds = re.search(r'description\s*=\s*\'\'\'(.*?)\'\'\'', t, re.S)
                    info.update(name=nm.group(1) if nm else "", version=v.group(1) if v else "",
                                loader="neoforge" if neo else "forge", icon=lg.group(1) if lg else "",
                                desc=ds.group(1).strip() if ds else "")
                elif "mcmod.info" in names:
                    d = json.loads(z.read("mcmod.info").decode("utf-8", "replace"))
                    d = d.get("modList", d) if isinstance(d, dict) else d
                    if d:
                        info.update(name=d[0].get("name", ""), version=str(d[0].get("version", "")), loader="forge",
                                    desc=d[0].get("description", ""), icon=d[0].get("logoFile", ""))
                if not info["icon"] or info["icon"] not in names:
                    info["icon"] = next((c for c in ("pack.png", "icon.png", "logo.png") if c in names), "")
        except Exception:
            pass
        return info

    DISABLED = "disabled mods"

    def _mods_dir(self, iid):
        return os.path.join(self.game_dir(self.get(iid)), "mods")

    def _dis_dir(self, iid):
        return os.path.join(self.game_dir(self.get(iid)), self.DISABLED)

    @staticmethod
    def _clean(name):
        name = re.sub(r'[\\/:*?"<>|]+', "", (name or "").strip()).strip(". ")
        return name

    def _safe_rel(self, iid, rel):
        base = self.game_dir(self.get(iid))
        p = os.path.normpath(os.path.join(base, rel))
        ok = (p.startswith(os.path.normpath(os.path.join(base, "mods")) + os.sep) or
              p.startswith(os.path.normpath(os.path.join(base, self.DISABLED)) + os.sep))
        if not ok:
            raise ValueError("bad path")
        return p

    def _mod_item(self, base, rel, enabled, folder):
        p = os.path.join(base, rel)
        jar = p[:-9] if p.endswith(".disabled") else p
        meta = self._mod_meta(p)
        name = os.path.basename(jar)
        return {"rel": rel.replace(os.sep, "/"), "file": name, "enabled": enabled, "folder": folder,
                "name": meta["name"] or name, "version": meta["version"], "loader": meta["loader"],
                "desc": meta["desc"][:160], "hasIcon": bool(meta["icon"]), "size": os.path.getsize(p)}

    def mods_overview(self, iid):
        inst = self.get(iid)
        base = self.game_dir(inst)
        enabled, disabled, folders = [], [], []
        md = os.path.join(base, "mods")
        if os.path.isdir(md):
            for fn in sorted(os.listdir(md), key=str.lower):
                p = os.path.join(md, fn)
                if not os.path.isfile(p):
                    continue
                if fn.lower().endswith(".jar"):
                    enabled.append(self._mod_item(base, os.path.join("mods", fn), True, ""))
                elif fn.lower().endswith(".jar.disabled"):
                    disabled.append(self._mod_item(base, os.path.join("mods", fn), False, ""))
        dd = os.path.join(base, self.DISABLED)
        if os.path.isdir(dd):
            for root, dirs, files in os.walk(dd):
                rel_folder = os.path.relpath(root, dd)
                rel_folder = "" if rel_folder == "." else rel_folder.replace(os.sep, "/")
                if rel_folder:
                    folders.append(rel_folder)
                for fn in sorted(files, key=str.lower):
                    if fn.lower().endswith((".jar", ".jar.disabled")):
                        disabled.append(self._mod_item(base, os.path.join(self.DISABLED, rel_folder, fn) if rel_folder
                                                       else os.path.join(self.DISABLED, fn), False, rel_folder))
        return {"enabled": enabled, "disabled": disabled, "folders": sorted(set(folders), key=str.lower)}

    def mod_icon(self, iid, rel):
        p = self._safe_rel(iid, rel)
        meta = self._mod_meta(p)
        if not meta["icon"]:
            return None
        from PIL import Image
        import base64
        with zipfile.ZipFile(p) as z:
            data = z.read(meta["icon"])
        im = Image.open(io.BytesIO(data)).convert("RGBA")
        im.thumbnail((64, 64))
        out = io.BytesIO()
        im.save(out, "PNG")
        return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode("ascii")

    def _unique(self, dest):
        if not os.path.exists(dest):
            return dest
        stem, ext = os.path.splitext(dest)
        n = 2
        while os.path.exists(f"{stem} ({n}){ext}"):
            n += 1
        return f"{stem} ({n}){ext}"

    def mod_set_enabled(self, iid, rel, enable, folder):
        src = self._safe_rel(iid, rel)
        base = self.game_dir(self.get(iid))
        name = os.path.basename(src)
        if name.endswith(".disabled"):
            name = name[:-9]
        if enable:
            dest_dir = os.path.join(base, "mods")
        else:
            dest_dir = os.path.join(base, self.DISABLED)
            f = "/".join(self._clean(x) for x in (folder or "").split("/") if self._clean(x))
            if f:
                dest_dir = os.path.join(dest_dir, *f.split("/"))
        os.makedirs(dest_dir, exist_ok=True)
        dest = self._unique(os.path.join(dest_dir, name))
        shutil.move(src, dest)
        return True

    def mod_move(self, iid, rel, folder):
        return self.mod_set_enabled(iid, rel, False, folder)

    def mod_remove(self, iid, rel):
        p = self._safe_rel(iid, rel)
        if os.path.isfile(p):
            os.remove(p)
        return True

    def mod_folder(self, iid, op, name, new):
        base = self._dis_dir(iid)
        name = "/".join(self._clean(x) for x in (name or "").split("/") if self._clean(x))
        if not name:
            raise ValueError("name")
        path = os.path.join(base, *name.split("/"))
        if op == "create":
            os.makedirs(path, exist_ok=True)
        elif op == "rename":
            n2 = self._clean(new)
            if not n2 or not os.path.isdir(path):
                raise ValueError("name")
            os.replace(path, os.path.join(os.path.dirname(path), n2))
        elif op == "delete":
            if os.path.isdir(path):
                for f in os.listdir(path):
                    shutil.move(os.path.join(path, f), self._unique(os.path.join(base, f)))
                os.rmdir(path)
        return True

    def folder_items(self, iid, kind):
        inst = self.get(iid)
        sub = {"mods": "mods", "resourcepacks": "resourcepacks", "shaderpacks": "shaderpacks"}[kind]
        d = os.path.join(self.game_dir(inst), sub)
        out = []
        if not os.path.isdir(d):
            return out
        for fn in sorted(os.listdir(d), key=str.lower):
            p = os.path.join(d, fn)
            if not os.path.isfile(p):
                continue
            disabled = fn.endswith(".disabled")
            base = fn[:-9] if disabled else fn
            if not base.lower().endswith((".jar", ".zip")):
                continue
            item = {"file": fn, "enabled": not disabled, "size": os.path.getsize(p), "name": base, "version": ""}
            if kind == "mods" and base.lower().endswith(".jar"):
                meta = self._mod_meta(p)
                if meta["name"]:
                    item["name"] = meta["name"]
                item["version"] = meta["version"]
            out.append(item)
        return out

    def toggle_item(self, iid, kind, fn):
        inst = self.get(iid)
        d = os.path.join(self.game_dir(inst), kind)
        fn = os.path.basename(fn)
        p = os.path.join(d, fn)
        if not os.path.isfile(p):
            return False
        new = fn[:-9] if fn.endswith(".disabled") else fn + ".disabled"
        os.replace(p, os.path.join(d, new))
        return True

    def remove_item(self, iid, kind, fn):
        inst = self.get(iid)
        p = os.path.join(self.game_dir(inst), kind, os.path.basename(fn))
        if os.path.isfile(p):
            os.remove(p)
        return True

    def add_local_item(self, iid, kind, src):
        inst = self.get(iid)
        d = os.path.join(self.game_dir(inst), kind)
        os.makedirs(d, exist_ok=True)
        shutil.copy2(src, os.path.join(d, os.path.basename(src)))
        return True

    def install_project(self, iid, project_id, kind):
        inst = self.get(iid)
        dest = {"mod": "mods", "resourcepack": "resourcepacks", "shader": "shaderpacks",
                "datapack": "datapacks"}.get(kind, "mods")

        def job(task):
            d = os.path.join(self.game_dir(inst), dest)
            os.makedirs(d, exist_ok=True)
            task.set(10, "Resolving")
            res = mc_modrinth.install_with_deps(project_id, d, inst["mc"], (inst["mod_loader"] or inst["loader"]) if kind == "mod" else None, task)
            return {"installed": list(res.values())}
        return self._spawn(f"Install {kind}", job)

    def install_version_file(self, iid, kind, version_id):
        inst = self.get(iid)
        dest = {"mod": "mods", "resourcepack": "resourcepacks", "shader": "shaderpacks"}.get(kind, "mods")

        def job(task):
            d = os.path.join(self.game_dir(inst), dest)
            ver = mc_modrinth.get_version(version_id)
            res = mc_modrinth.install_with_deps(ver, d, inst["mc"], inst["mod_loader"] or inst["loader"], task)
            return {"installed": list(res.values())}
        return self._spawn(f"Install {kind}", job)

    def create_from_modpack(self, project_id, version_id, name):
        def job(task):
            task.set(5, "Reading modpack")
            ver = mc_modrinth.get_version(version_id)
            f = mc_modrinth.best_file(ver)
            tmp = os.path.join(self.root(), "tmp")
            os.makedirs(tmp, exist_ok=True)
            pack = os.path.join(tmp, os.path.basename(f["filename"]))
            mc_net.download(f["url"], pack, sha1=f.get("hashes", {}).get("sha1"), progress=task.add_bytes, cancel=task.cancel)
            return self._finish_pack(pack, name or ver.get("name"), task)
        return self._spawn("Modpack", job)

    def import_pack(self, path, name=""):
        return self._spawn("Import modpack", lambda t: self._finish_pack(path, name, t))

    def _finish_pack(self, pack, name, task):
        idx = mc_modrinth.read_mrpack(pack)
        deps = idx.get("dependencies", {})
        loader = "vanilla"
        lver = ""
        for k, lname in (("fabric-loader", "fabric"), ("quilt-loader", "quilt"), ("forge", "forge"), ("neoforge", "neoforge")):
            if k in deps:
                loader, lver = lname, deps[k]
        inst = self.create({"name": name or idx.get("name", "Modpack"), "mc": deps.get("minecraft", ""),
                            "loader": loader, "loader_version": lver})
        task.add_total(1)
        mc_modrinth.install_mrpack(pack, self.game_dir(inst), task)
        self._install(inst["id"], task)
        return {"id": inst["id"]}

    def export_pack(self, iid, dest):
        inst = self.get(iid)
        return mc_modrinth.export_mrpack(self.game_dir(inst), dest, inst["name"], inst["mc"], inst["loader"],
                                          inst["loader_version"])

    def check_mod_updates(self, iid):
        inst = self.get(iid)

        def job(task):
            d = os.path.join(self.game_dir(inst), "mods")
            files = [os.path.join(d, f) for f in os.listdir(d) if f.endswith(".jar")] if os.path.isdir(d) else []
            task.set(20, "Checking")
            ups = mc_modrinth.find_updates(files, inst["mc"], inst["mod_loader"] or inst["loader"])
            out = []
            for path, v in ups.items():
                out.append({"file": os.path.basename(path), "new": v.get("version_number"), "version_id": v["id"],
                            "project_id": v["project_id"]})
            return {"updates": out}
        return self._spawn("Check mod updates", job)

    def apply_mod_updates(self, iid, items):
        inst = self.get(iid)

        def job(task):
            d = os.path.join(self.game_dir(inst), "mods")
            for i, it in enumerate(items):
                ver = mc_modrinth.get_version(it["version_id"])
                path, _f = mc_modrinth.install_file(ver, d, task)
                old = os.path.join(d, os.path.basename(it["file"]))
                if os.path.isfile(old) and os.path.abspath(old) != os.path.abspath(path):
                    os.remove(old)
                task.set(10 + 85 * (i + 1) / max(1, len(items)), os.path.basename(path))
            return {"updated": len(items)}
        return self._spawn("Update mods", job)

    def screenshots(self, iid):
        inst = self.get(iid)
        d = os.path.join(self.game_dir(inst), "screenshots")
        if not os.path.isdir(d):
            return []
        files = [f for f in os.listdir(d) if f.lower().endswith((".png", ".jpg", ".jpeg"))]
        files.sort(key=lambda f: os.path.getmtime(os.path.join(d, f)), reverse=True)
        return [{"file": f, "time": os.path.getmtime(os.path.join(d, f))} for f in files[:80]]

    def screenshot_path(self, iid, fn):
        inst = self.get(iid)
        return os.path.join(self.game_dir(inst), "screenshots", os.path.basename(fn))

    def versions(self, kinds):
        return mc_core.list_versions(tuple(kinds))

    def local_versions(self):
        return self.store().list_local()
