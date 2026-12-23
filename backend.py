import os
import io
import time
import base64
import threading
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

import art_gen
import config
import customart
import discord_rpc
import finders
import games as gm
import library
import mc_core
import mc_detect
import mc_loaders
import mc_manager
import mc_modrinth
import minecraft
import running
import settings
import steam_art
import steam_scan
import tray
import updater

PUBLIC_KEYS = {
    "language": "en", "theme": "Midnight", "accent_hex": "#33B5E5", "card_size": "Medium",
    "radius": "Rounded", "ui_scale": "100%", "show_hero": True, "compact_sidebar": False,
    "animations": True, "glass": "liquid", "modal_blur": 10, "modal_bright": 75,
    "lens_bezel": 26, "lens_depth": 1.5, "lens_rainbow": 2.0, "lens_blur": 2.5, "lens_saturate": 155,
    "lens_bright": 106, "lens_light": 325, "lens_shine": 90, "lens_tint": 14, "lens_press": 112, "wallpaper_opacity": 50, "discord_activity": False, "always_on_top": False,
    "show_studio": False, "check_updates": True, "minimize_on_launch": False,
    "confirm_close_game": False, "hide_missing_launchers": False, "sort": "name",
    "tray_on_minimize": False, "tray_on_launch": False, "restore_after_game": True, "close_to_tray": False,
    "native_titlebar": False, "mc_client_id": "", "mc_default_java": "", "mc_ram_max": 0, "mc_keep_backups": 5,
    "mc_backup_on_launch": False, "mc_root": "", "mc_hide_on_launch": True, "mc_snapshots": False, "glass_pause": True, "newyear": "auto", "sidebar_pos": "left",
}

IMG_FILTER = ("Images (*.png;*.jpg;*.jpeg;*.bmp;*.gif;*.webp)", "All files (*.*)")


def _data_uri(img, fmt="JPEG", quality=84):
    buf = io.BytesIO()
    if fmt == "JPEG":
        img.convert("RGB").save(buf, "JPEG", quality=quality)
        mime = "image/jpeg"
    else:
        img.save(buf, "PNG")
        mime = "image/png"
    return f"data:{mime};base64," + base64.b64encode(buf.getvalue()).decode("ascii")


class Backend:
    def __init__(self):
        self.window = None
        self.pool = ThreadPoolExecutor(6)
        self.steam_path = None
        self.steam_data = {}
        self.games_rev = 0
        self.running = {}
        self.launching = {}
        self.stopping = set()
        self.last_poll = 0.0
        self.polling = False
        self.scan_state = {"busy": False, "msg": ""}
        self.boot_state = {"pct": 0, "msg": "Starting...", "done": False}
        self._boot_started = False
        self.update_info = None
        self.update_checked = False
        self.toasts = []
        self.rpc_game = None
        self._art_cache = {}
        self._art_lock = threading.Lock()
        self._games_by_id = {}
        self._fetching = set()
        self.dialog_override = None
        self.maximized = False
        self.hidden = False
        self.hid_for_game = False
        self.tray = tray.Tray(self.show_window, self.quit)
        self.mc = mc_manager.Manager(self._mc_launched, self._mc_exited, self.toast)
        threading.Thread(target=self.mc.warm, daemon=True).start()

    def attach(self, window):
        self.window = window

    def toast(self, text, kind="info"):
        self.toasts.append({"text": text, "kind": kind})

    def _games(self):
        out = gm.launcher_games(settings.get("show_studio", False))
        out += gm.steam_games(self.steam_data)
        out += gm.custom_games()
        self._games_by_id = {g.id: g for g in out}
        return out

    def _game(self, gid):
        if gid not in self._games_by_id:
            self._games()
        return self._games_by_id.get(gid)

    def _dialog(self, kind, title="", filters=None, directory=""):
        if self.dialog_override is not None:
            return self.dialog_override(kind, title)
        import webview
        if self.window is None:
            return None
        dialogs = getattr(webview, "FileDialog", None)
        if dialogs is not None:
            folder_kind, open_kind = dialogs.FOLDER, dialogs.OPEN
        else:
            folder_kind, open_kind = webview.FOLDER_DIALOG, webview.OPEN_DIALOG
        if kind == "save":
            save_kind = dialogs.SAVE if dialogs is not None else webview.SAVE_DIALOG
            res = self.window.create_file_dialog(save_kind, directory=directory, save_filename=title,
                                                 file_types=tuple(filters or ()))
        elif kind == "folder":
            res = self.window.create_file_dialog(folder_kind, directory=directory)
        else:
            res = self.window.create_file_dialog(open_kind, directory=directory,
                                                 file_types=tuple(filters or ()))
        if not res:
            return None
        return res[0] if isinstance(res, (list, tuple)) else res

    def boot(self):
        if self._boot_started:
            return True
        self._boot_started = True

        def step(pct, msg):
            self.boot_state.update(pct=pct, msg=msg)

        def job():
            try:
                step(15, "Loading settings")
                step(35, "Looking for Roblox and Minecraft")
                finders.detect_all(deep=False)
                step(65, "Reading Steam libraries")
                self.steam_path, self.steam_data = steam_scan.scan(
                    global_deadline=time.time() + 20, deep=False, progress_cb=lambda m: step(80, m))
                step(95, f"Found {len(self.steam_data)} Steam game(s)")
                if settings.get("discord_activity", False):
                    discord_rpc.discord_activity.start()
                if settings.get("always_on_top", False):
                    self._on_top(True)
            except Exception as e:
                print(f"[boot] {e}")
            self.games_rev += 1
            self.boot_state.update(pct=100, msg="Ready", done=True)
            if settings.get("check_updates", True):
                self.check_updates(False)
            if not finders.deep_scan_done() and not (finders.get("roblox") and finders.get("minecraft")):
                try:
                    finders.detect_all(deep=True, deadline=time.time() + 30)
                    self.games_rev += 1
                except Exception as e:
                    print(f"[boot deep] {e}")

        self.pool.submit(job)
        return True

    def boot_status(self):
        return self.boot_state

    def info(self):
        return {"version": config.APP_VERSION, "name": config.APP_NAME,
                "repo": updater.repo(), "client_id": discord_rpc.client_id(),
                "app_dir": settings.APP_DIR, "frameless": getattr(self, "frameless", False),
                "tray": self.tray.available}

    def get_settings(self):
        s = settings.load()
        out = {k: s.get(k, d) for k, d in PUBLIC_KEYS.items()}
        out["steam_libraries"] = list(s.get("steam_libraries", []) or [])
        out["favorites"] = list(s.get("favorites", []) or [])
        return out

    def set_setting(self, key, value):
        if key not in PUBLIC_KEYS:
            return False
        settings.set(key, value)
        if key == "discord_activity":
            if value:
                discord_rpc.discord_activity.start()
            else:
                discord_rpc.discord_activity.stop()
        elif key == "always_on_top":
            self._on_top(bool(value))
        elif key == "show_studio":
            self.games_rev += 1
        return True

    def _on_top(self, value):
        try:
            if self.window is not None:
                self.window.on_top = bool(value)
        except Exception as e:
            print(f"[on_top] {e}")

    def games(self):
        favs = set(settings.get("favorites", []) or [])
        lp = settings.get("last_played", {}) or {}
        out = []
        for g in self._games():
            out.append({
                "id": g.id, "kind": g.kind, "name": g.name, "subtitle": g.subtitle,
                "installed": g.installed, "appid": g.appid, "path": g.path,
                "favorite": g.id in favs, "last_played": lp.get(g.id, 0),
                "size": g.extra.get("size", 0) if g.kind == "steam" else 0,
                "updated": g.extra.get("last_updated", 0) if g.kind == "steam" else 0,
            })
        return {"rev": self.games_rev, "games": out}

    def toggle_favorite(self, gid):
        favs = list(settings.get("favorites", []) or [])
        if gid in favs:
            favs.remove(gid)
        else:
            favs.append(gid)
        settings.set("favorites", favs)
        return gid in favs

    def _custom_img(self, gid, kind):
        p = customart.get(gid, kind)
        if not p:
            return None
        try:
            with Image.open(p) as im:
                return im.convert("RGBA" if kind == "logo" else "RGB")
        except Exception:
            return None

    def _steam_img(self, appid, kind):
        if not appid:
            return None
        p = steam_art.cached(appid, kind)
        if not p:
            return None
        try:
            with Image.open(p) as im:
                return im.convert("RGB")
        except Exception:
            return None

    def art(self, gid, kind):
        g = self._game(gid)
        if g is None:
            return None
        with self._art_lock:
            key = (gid, kind, g.appid)
            if key in self._art_cache:
                return self._art_cache[key]
        banner = self._custom_img(gid, "banner")
        if kind == "card":
            src = banner or self._steam_img(g.appid, "hero") or self._steam_img(g.appid, "header")
            res = _data_uri(art_gen.cover(src, 640, 440), quality=80) if src else None
        elif kind == "hero":
            src = banner or self._steam_img(g.appid, "hero") or self._steam_img(g.appid, "header")
            res = _data_uri(art_gen.cover(src, 1400, 440), quality=82) if src else None
        else:
            logo = self._custom_img(gid, "logo")
            src = self._steam_img(g.appid, "poster") or self._steam_img(g.appid, "header") or banner
            if logo:
                res = _data_uri(art_gen.contain_icon(logo, 192), "PNG")
            elif src:
                res = _data_uri(art_gen.square_icon(src, 192), "PNG")
            else:
                res = None
        if res is not None:
            with self._art_lock:
                self._art_cache[key] = res
        return res

    def fetch_art(self, gid):
        g = self._game(gid)
        if g is None or gid in self._fetching:
            return False
        self._fetching.add(gid)
        try:
            appid = g.appid
            entry = g.extra.get("entry") if g.kind == "custom" else None
            if entry is not None and not appid:
                if entry.steam_appid == "-":
                    return False
                found = steam_art.search_appid(entry.name)
                if found is None:
                    return False
                library.update_game(entry.name, entry.target, steam_appid=found)
                entry.steam_appid = found
                if found == "-":
                    return False
                g.appid = appid = found
            if not appid:
                return False
            got = False
            for k in ("header", "hero", "poster"):
                if customart.blocks_steam(gid, k):
                    continue
                if steam_art.cached(appid, k) is None and steam_art.fetch(appid, k):
                    got = True
            if got or entry is not None:
                self._drop_art(gid)
            return got or entry is not None
        except Exception as e:
            print(f"[art] {e}")
            return False
        finally:
            self._fetching.discard(gid)

    def _drop_art(self, gid):
        with self._art_lock:
            for k in [k for k in self._art_cache if k[0] == gid]:
                del self._art_cache[k]

    def game_detail(self, gid):
        g = self._game(gid)
        if g is None:
            return None
        d = {"id": g.id, "kind": g.kind, "name": g.name, "subtitle": g.subtitle,
             "installed": g.installed, "appid": g.appid, "path": g.path,
             "favorite": g.id in (settings.get("favorites", []) or [])}
        art = {}
        for kind in ("banner", "logo"):
            if customart.has(gid, kind):
                art[kind] = "custom"
            elif g.appid and any(steam_art.cached(g.appid, k) for k in customart.STEAM_KINDS[kind]):
                art[kind] = "steam"
            else:
                art[kind] = "default"
        d["art"] = art
        if g.kind == "steam":
            e = g.extra
            d["steam"] = {"library": e.get("library", ""), "size": gm.fmt_size(e.get("size", 0)),
                          "updated": gm.fmt_date(e.get("last_updated", 0))}
        elif g.kind in ("roblox", "studio"):
            d["roblox"] = {"bloxstrap": finders.get("bloxstrap") or "", "studio": g.kind == "studio"}
        elif g.kind == "minecraft":
            profiles = minecraft.read_profiles()
            versions = minecraft.list_versions()
            d["minecraft"] = {
                "dir": minecraft.get_dir(), "dir_exists": minecraft.exists(),
                "custom_dir": bool(settings.get("minecraft_dir", "")),
                "custom_launcher": bool(settings.get("minecraft_launcher", "")),
                "folders": [{"key": k, "label": label,
                             "count": minecraft.count_items(k) if k != "main" else 0}
                            for k, _s, label in minecraft.FOLDERS],
                "profiles": [{"id": pid, "label": v["label"], "gb": minecraft.ram_gb_from_args(v["java_args"])}
                             for pid, v in profiles.items()],
                "max_gb": max(4, min(32, minecraft.total_ram_gb() - 1)),
                "versions": versions[:12], "versions_total": len(versions),
            }
        else:
            e = g.extra["entry"]
            d["custom"] = {"target": e.target, "type": g.subtitle, "kind": e.kind,
                           "appid": e.steam_appid if e.steam_appid not in ("", "-") else "",
                           "appid_state": "none" if e.steam_appid == "-" else ("ok" if e.steam_appid else "search"),
                           "name": e.name, "has_folder": bool(gm.folder_of(g))}
        return d

    def play(self, gid):
        g = self._game(gid)
        if g is None:
            return {"ok": False, "error": "Game not found"}
        try:
            if g.kind == "steam":
                finders.launch_steam(g.appid)
            elif g.kind == "roblox":
                finders.launch_roblox()
            elif g.kind == "studio":
                finders.launch_studio()
            elif g.kind == "minecraft":
                finders.launch_minecraft()
            else:
                finders.launch_custom(g.extra["entry"].kind, g.path)
        except FileNotFoundError:
            return {"ok": False, "not_found": g.kind in ("roblox", "studio", "minecraft"),
                    "error": f"Couldn't find {g.name}: {g.path}"}
        except Exception as e:
            return {"ok": False, "error": f"Couldn't launch {g.name}: {e}"}
        self.launching[gid] = time.time()
        lp = dict(settings.get("last_played", {}) or {})
        lp[gid] = time.time()
        settings.set("last_played", lp)
        self._hide_for_game()
        if settings.get("discord_activity", False):
            rpc = discord_rpc.discord_activity
            if not rpc.connected:
                rpc.start()
            rpc.set_playing(g.kind if g.kind in ("roblox", "minecraft") else "other", g.name)
            self.rpc_game = gid
        self.last_poll = 0
        return {"ok": True}

    def stop(self, gid):
        g = self._game(gid)
        if g is None:
            return False
        self.stopping.add(gid)

        def job():
            try:
                running.stop(g)
            except Exception as e:
                print(f"[running] stop failed: {e}")
            self.last_poll = 0
        self.pool.submit(job)
        return True

    def _scan_running(self):
        try:
            result = running.scan(self._games())
        except Exception as e:
            print(f"[running] {e}")
            self.polling = False
            return
        old = self.running
        self.running = result
        now = time.time()
        for gid in list(self.launching):
            if gid in result or now - self.launching[gid] > 60:
                del self.launching[gid]
        for gid in list(self.stopping):
            if gid not in result:
                self.stopping.discard(gid)
        for gid in old:
            if gid not in result and gid == self.rpc_game:
                self.rpc_game = None
                if settings.get("discord_activity", False):
                    discord_rpc.discord_activity.set_idle()
        self.polling = False
        self._maybe_restore()

    def poll(self):
        if running.available() and not self.polling and time.time() - self.last_poll > 2.0:
            self.polling = True
            self.last_poll = time.time()
            self.pool.submit(self._scan_running)
        toasts, self.toasts = self.toasts, []
        return {"running": list(self.running), "launching": list(self.launching),
                "stopping": list(self.stopping), "scan": self.scan_state,
                "rev": self.games_rev, "toasts": toasts, "update": self.update_info,
                "mc": {"running": self.mc.running_ids(), "tasks": self.mc.task_views(),
                       "exits": {k: {"code": v["code"], "analysis": v["analysis"]} for k, v in self.mc.exit_info.items()
                                 if not v["seen"]}},
                "discord": {"connected": bool(discord_rpc.discord_activity.connected),
                            "error": getattr(discord_rpc.discord_activity, "last_error", "") or ""}}

    def open_folder(self, path):
        try:
            if not path or not os.path.exists(path):
                raise FileNotFoundError(path or "")
            finders.open_path(path)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def game_folder(self, gid):
        g = self._game(gid)
        return gm.folder_of(g) if g is not None else ""

    def open_mc_folder(self, key):
        try:
            finders.open_path(minecraft.ensure_folder(key))
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def open_url(self, url):
        if str(url).startswith(("https://", "http://")):
            finders.open_url(url)
        return True

    def steam_action(self, gid, action):
        g = self._game(gid)
        if g is None or g.kind != "steam":
            return False
        uri = {"props": f"steam://nav/games/details/{g.appid}",
               "uninstall": f"steam://uninstall/{g.appid}"}.get(action)
        if action == "store":
            finders.open_url(f"https://store.steampowered.com/app/{g.appid}")
        elif uri:
            finders.launch_custom("shortcut", uri)
        return True

    def bloxstrap_settings(self):
        try:
            finders.open_bloxstrap_settings()
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def locate(self, what):
        if what == "roblox":
            path = self._dialog("file", "Select RobloxPlayerBeta.exe", ("Executable (*.exe)",))
            if path:
                settings.set("roblox_path", path)
        elif what == "studio":
            path = self._dialog("file", "Select RobloxStudioBeta.exe", ("Executable (*.exe)",))
            if path:
                finders._remember("studio", path)
        elif what == "minecraft_launcher":
            path = self._dialog("file", "Select Minecraft Launcher", ("Executable (*.exe)", "All files (*.*)"))
            if path:
                settings.set("minecraft_launcher", path)
        elif what == "minecraft_dir":
            path = self._dialog("folder", "Select .minecraft folder", directory=minecraft.get_dir())
            if path:
                settings.set("minecraft_dir", os.path.normpath(path))
        else:
            return False
        self.games_rev += 1
        return bool(path)

    def reset_path(self, what):
        key = {"minecraft_launcher": "minecraft_launcher", "minecraft_dir": "minecraft_dir"}.get(what)
        if key:
            settings.set(key, "")
            self.games_rev += 1
        return True

    def set_ram(self, profile_id, gb):
        try:
            minecraft.set_profile_ram(profile_id, int(gb))
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def pick_art(self, gid, kind):
        g = self._game(gid)
        if g is None or kind not in ("banner", "logo"):
            return {"ok": False}
        path = self._dialog("file", "Choose image", IMG_FILTER)
        if not path:
            return {"ok": False, "cancelled": True}
        try:
            customart.set_image(g, kind, path)
        except Exception as e:
            return {"ok": False, "error": str(e)}
        self._drop_art(gid)
        return {"ok": True}

    def clear_art(self, gid, kind):
        customart.clear(gid, kind)
        self._drop_art(gid)
        g = self._game(gid)
        if g is not None and g.appid:
            self.pool.submit(self.fetch_art, gid)
        return True

    def pick_path(self, mode):
        if mode == "folder":
            return self._dialog("folder", "Select folder")
        return self._dialog("file", "Select program", ("Executable (*.exe)", "All files (*.*)"))

    def save_custom(self, old_id, name, target, appid):
        name, target, appid = (name or "").strip(), (target or "").strip(), (appid or "").strip()
        if not name or not target:
            return {"ok": False, "error": "Name and path are required"}
        if appid and not appid.isdigit():
            appid = ""
        kind = library.kind_for_target(target)
        if old_id:
            old = self._game(old_id)
            if old is None or old.kind != "custom":
                return {"ok": False, "error": "Game not found"}
            e = old.extra["entry"]
            library.update_game(e.name, e.target, name=name, target=target, kind=kind, steam_appid=appid)
            new_id = f"custom:{name}|{target}"
            customart.rename(old_id, new_id)
            settings.set("favorites", [new_id if x == old_id else x for x in settings.get("favorites", [])])
        else:
            library.add_game(library.GameEntry(name=name, kind=kind, target=target, steam_appid=appid))
            new_id = f"custom:{name}|{target}"
        self.games_rev += 1
        return {"ok": True, "id": new_id}

    def remove_custom(self, gid):
        g = self._game(gid)
        if g is None or g.kind != "custom":
            return False
        e = g.extra["entry"]
        library.remove_game(e.name, e.target)
        self.games_rev += 1
        return True

    def libraries(self):
        auto = steam_scan.get_library_folders(self.steam_path) if self.steam_path else []
        extra = steam_scan.extra_libraries()
        counts = {}
        for info in self.steam_data.values():
            k = os.path.normcase(os.path.normpath(info.get("library", "")))
            counts[k] = counts.get(k, 0) + 1
        out = []
        seen = set()
        for path, manual in [(p, False) for p in auto] + [(p, True) for p in extra]:
            k = os.path.normcase(os.path.normpath(path))
            if k in seen:
                continue
            seen.add(k)
            out.append({"path": path, "manual": manual, "games": counts.get(k, 0),
                        "exists": os.path.isdir(os.path.join(path, "steamapps"))})
        return {"steam_path": self.steam_path or "", "libraries": out}

    def add_library(self):
        path = self._dialog("folder", "Select a Steam library folder (contains steamapps)")
        if not path:
            return {"ok": False, "cancelled": True}
        lib = steam_scan.add_library(path)
        if not lib:
            return {"ok": False, "error": "No 'steamapps' folder found there. Pick the folder that contains steamapps (for example D:\\SteamLibrary)."}
        self.rescan()
        return {"ok": True, "path": lib}

    def remove_library(self, path):
        steam_scan.remove_library(path)
        self.rescan()
        return True

    def _run_scan(self, job):
        if self.scan_state["busy"]:
            return False
        self.scan_state.update(busy=True, msg="Starting...")

        def wrapper():
            try:
                job(lambda m: self.scan_state.update(msg=m))
            except Exception as e:
                print(f"[scan] {e}")
                self.toast(f"Scan failed: {e}", "error")
            self.games_rev += 1
            self.scan_state.update(busy=False, msg="")
        self.pool.submit(wrapper)
        return True

    def rescan(self):
        def job(cb):
            cb("Scanning Steam libraries")
            self.steam_path, self.steam_data = steam_scan.scan(
                global_deadline=time.time() + 30, deep=True, progress_cb=cb)
            finders.detect_all(deep=False)
        return self._run_scan(job)

    def deep_scan(self):
        def job(cb):
            deadline = time.time() + 45
            keys = finders.KEYS if settings.get("show_studio", False) else ("roblox", "minecraft", "bloxstrap")
            finders.detect_all(deep=True, deadline=deadline, progress_cb=cb, keys=keys)
            self.steam_path, self.steam_data = steam_scan.scan(global_deadline=deadline, deep=True, progress_cb=cb)
        return self._run_scan(job)

    def find_libraries(self):
        def job(cb):
            deadline = time.time() + 60
            found = steam_scan.find_libraries_on_drives(deadline=deadline, progress_cb=cb)
            added = 0
            known = {os.path.normcase(os.path.normpath(x["path"])) for x in self.libraries()["libraries"]}
            for lib in found:
                if os.path.normcase(os.path.normpath(lib)) not in known:
                    if steam_scan.add_library(lib):
                        added += 1
            cb("Reading libraries")
            self.steam_path, self.steam_data = steam_scan.scan(global_deadline=deadline, deep=False, progress_cb=cb)
            self.toast(f"Found {added} new Steam librar{'y' if added == 1 else 'ies'}", "ok" if added else "info")
        return self._run_scan(job)

    def check_updates(self, manual=False):
        def job():
            info, err = updater.check()
            if err:
                print(f"[update] {err}")
            if info and (manual or settings.get("skipped_update", "") != info["key"]):
                self.update_info = info
            elif manual:
                self.toast("You're up to date" if not err else f"Couldn't check: {err}", "ok" if not err else "error")
            self.update_checked = True
        self.pool.submit(job)
        return True

    def skip_update(self):
        if self.update_info:
            settings.set("skipped_update", self.update_info["key"])
            updater.accept(self.update_info)
        self.update_info = None
        return True

    def update_download(self):
        info = self.update_info
        if not info:
            return False
        updater.accept(info)
        finders.open_url(info.get("download_url") or info.get("page_url"))
        self.update_info = None
        return True

    def dismiss_update(self):
        self.update_info = None
        return True

    def pick_wallpaper(self):
        path = self._dialog("file", "Choose wallpaper", IMG_FILTER)
        if not path:
            return False
        settings.set("wallpaper_path", path)
        return True

    def reset_wallpaper(self):
        settings.set("wallpaper_path", "")
        return True

    def wallpaper(self):
        p = settings.get("wallpaper_path", "")
        if not p or not os.path.exists(p):
            return None
        try:
            with Image.open(p) as im:
                im = im.convert("RGB")
                im.thumbnail((1920, 1080), Image.LANCZOS)
                return _data_uri(im, quality=80)
        except Exception:
            return None

    def reset_cache(self):
        steam_art.clear_cache()
        with self._art_lock:
            self._art_cache.clear()
        return True

    def cache_size(self):
        return steam_art.cache_size_bytes()

    def hide_window(self):
        w = self.window
        if w is None or not self.tray.available:
            return False
        try:
            self.tray.start()
            w.hide()
            self.hidden = True
            return True
        except Exception as e:
            print(f"[tray] {e}")
            return False

    def show_window(self):
        w = self.window
        if w is None:
            return
        try:
            w.show()
            w.restore()
        except Exception as e:
            print(f"[tray] {e}")
        self.hidden = False
        self.hid_for_game = False

    def quit(self):
        try:
            discord_rpc.discord_activity.stop()
        except Exception:
            pass
        self.tray.stop()
        try:
            if self.window is not None:
                self.window.destroy()
        except Exception as e:
            print(f"[window] {e}")

    def on_minimized(self):
        if settings.get("tray_on_minimize", False) and not self.hidden:
            self.hide_window()

    def _hide_for_game(self):
        if self.window is None:
            return
        if settings.get("tray_on_launch", False) and self.tray.available:
            if self.hide_window():
                self.hid_for_game = True
        elif settings.get("minimize_on_launch", False):
            try:
                self.window.minimize()
                self.hid_for_game = True
            except Exception as e:
                print(f"[minimize] {e}")

    def _maybe_restore(self):
        if not self.hid_for_game or self.launching or self.running or self.mc.running_ids():
            return
        if settings.get("restore_after_game", True):
            self.show_window()
        self.hid_for_game = False

    def window_op(self, op):
        w = self.window
        if w is None:
            return False
        try:
            if op == "min":
                if settings.get("tray_on_minimize", False) and self.tray.available:
                    self.hide_window()
                else:
                    w.minimize()
            elif op == "max":
                if self.maximized:
                    w.restore()
                else:
                    w.maximize()
                self.maximized = not self.maximized
                return self.maximized
            elif op == "close":
                if settings.get("close_to_tray", False) and self.tray.available:
                    self.hide_window()
                else:
                    self.quit()
        except Exception as e:
            print(f"[window] {e}")
        return True

    def window_rect(self):
        w = self.window
        if w is None:
            return None
        return {"x": w.x, "y": w.y, "w": w.width, "h": w.height}

    def window_set(self, x, y, wd, ht):
        w = self.window
        if w is None:
            return False
        try:
            w.resize(int(wd), int(ht))
            w.move(int(x), int(y))
        except Exception as e:
            print(f"[window] {e}")
        return True

    def window_move(self, x, y):
        if self.window is not None:
            try:
                self.window.move(int(x), int(y))
            except Exception as e:
                print(f"[window] {e}")
        return True

    def tray_available(self):
        return self.tray.available

    def _mc_launched(self, inst):
        self._hide_for_game()
        if settings.get("discord_activity", False):
            rpc = discord_rpc.discord_activity
            if not rpc.connected:
                rpc.start()
            rpc.set_playing("minecraft", inst["name"])
            self.rpc_game = "mc:" + inst["id"]

    def _mc_exited(self, inst, code):
        if self.rpc_game and self.rpc_game.startswith("mc:") and settings.get("discord_activity", False):
            discord_rpc.discord_activity.set_idle()
            self.rpc_game = None
        self._maybe_restore()

    @staticmethod
    def _safe(fn):
        def inner(self, *a):
            try:
                return fn(self, *a)
            except Exception as e:
                import main
                main.log_error(fn.__name__)
                return {"error": str(e) or e.__class__.__name__}
        inner.__name__ = fn.__name__
        return inner

    def _mc_inst_or_err(self, iid):
        inst = self.mc.get(iid)
        if inst is None:
            raise FileNotFoundError("instance")
        return inst

    def mc_overview(self):
        return {"instances": self.mc.instances(), "accounts": self.mc.accounts_view(),
                "client_id": bool((settings.get("mc_client_id", "") or "").strip()),
                "root": self.mc.root(), "tray": self.tray.available}

    def mc_versions(self, snapshots):
        kinds = ("release", "snapshot", "old_beta", "old_alpha") if snapshots == "all" else \
            (("release", "snapshot") if snapshots else ("release",))
        r = self.mc.versions(kinds)
        return {"latest": r["latest"], "versions": [{"id": v["id"], "type": v["type"]} for v in r["versions"]]}

    def mc_loader_versions(self, loader, mc):
        return mc_loaders.loader_versions(loader, mc)

    def mc_local_versions(self):
        return self.mc.local_versions()

    def mc_detect(self):
        return self.mc.detect()

    def mc_add_source(self):
        p = self._dialog("folder")
        return {"ok": bool(p and self.mc.add_source(p)), "path": p}

    def mc_remove_source(self, path):
        return self.mc.remove_source(path)

    @_safe
    def mc_import_settings(self, path):
        return self.mc.import_launcher_settings(path)

    def mc_set_reuse(self, path, on):
        return self.mc.set_reuse(path, bool(on))

    def mc_javas(self):
        return self.mc.javas()

    def mc_pick_java(self):
        p = self._dialog("file", filters=("Java (*.exe)", "All files (*.*)"))
        return p

    def mc_pick_folder(self):
        return self._dialog("folder")

    def mc_ram_info(self):
        try:
            import psutil
            return {"total": int(psutil.virtual_memory().total // 1048576),
                    "free": int(psutil.virtual_memory().available // 1048576)}
        except Exception:
            return {"total": 8192, "free": 4096}

    def mc_create(self, data):
        return self.mc.create(data or {})

    def mc_update(self, iid, patch):
        return self.mc.update(iid, patch or {})

    def mc_delete(self, iid):
        return self.mc.delete(iid)

    def mc_duplicate(self, iid):
        return self.mc.duplicate(iid)

    def mc_install(self, iid):
        return self.mc.install(iid)

    def mc_launch(self, iid):
        try:
            return {"task": self.mc.launch(iid)}
        except Exception as e:
            return {"error": str(e)}

    def mc_kill(self, iid):
        return self.mc.kill(iid)

    def mc_task(self, tid):
        return self.mc.task_result(tid)

    def mc_cancel(self, tid):
        return self.mc.cancel_task(tid)

    def mc_dismiss(self, tid):
        return self.mc.dismiss_task(tid)

    def mc_log(self, iid, since):
        return self.mc.log_tail(iid, int(since or 0))

    def mc_exit_seen(self, iid):
        self.mc.consume_exit(iid)
        return True

    def mc_items(self, iid, kind):
        return self.mc.folder_items(iid, kind)

    def mc_mods(self, iid):
        return self.mc.mods_overview(iid)

    def mc_mod_icon(self, iid, rel):
        return self.mc.mod_icon(iid, rel)

    def mc_mod_enable(self, iid, rel, enabled, folder):
        return self.mc.mod_set_enabled(iid, rel, bool(enabled), folder or "")

    def mc_mod_move(self, iid, rel, folder):
        return self.mc.mod_move(iid, rel, folder or "")

    def mc_mod_remove(self, iid, rel):
        return self.mc.mod_remove(iid, rel)

    def mc_mod_folder(self, iid, op, name, new):
        return self.mc.mod_folder(iid, op, name, new or "")

    def mc_toggle_item(self, iid, kind, fn):
        return self.mc.toggle_item(iid, kind, fn)

    def mc_remove_item(self, iid, kind, fn):
        return self.mc.remove_item(iid, kind, fn)

    def mc_add_item(self, iid, kind):
        p = self._dialog("file", filters=("Packs (*.jar;*.zip)", "All files (*.*)"))
        return {"ok": bool(p and self.mc.add_local_item(iid, kind, p))}

    def mc_search(self, query, kind, mc, loader, offset):
        return mc_modrinth.search(query, kind, mc or None, loader or None, int(offset or 0))

    def mc_project_versions(self, pid, mc, loader):
        return mc_modrinth.project_versions(pid, mc or None, loader or None)

    def mc_install_project(self, iid, pid, kind):
        return self.mc.install_project(iid, pid, kind)

    def mc_install_modpack(self, pid, vid, name):
        return self.mc.create_from_modpack(pid, vid, name)

    def mc_import_pack(self):
        p = self._dialog("file", filters=("Modrinth pack (*.mrpack)", "All files (*.*)"))
        return {"task": self.mc.import_pack(p)} if p else None

    def mc_export_pack(self, iid):
        inst = self._mc_inst_or_err(iid)
        p = self._dialog("save", inst["name"] + ".mrpack", filters=("Modrinth pack (*.mrpack)",))
        if not p:
            return None
        if not p.lower().endswith(".mrpack"):
            p += ".mrpack"
        self.mc.export_pack(iid, p)
        return {"ok": True, "path": p}

    def mc_check_updates(self, iid):
        return self.mc.check_mod_updates(iid)

    def mc_apply_updates(self, iid, items):
        return self.mc.apply_mod_updates(iid, items)

    def mc_worlds(self, iid):
        return self.mc.worlds(iid)

    def mc_backups(self, iid):
        return self.mc.backups(iid)

    def mc_backup_now(self, iid, world):
        if world:
            self.mc.backup_world(iid, world)
        else:
            self.mc.backup_all(iid)
        return True

    def mc_restore(self, iid, fn):
        return self.mc.restore_backup(iid, fn)

    def mc_delete_backup(self, iid, fn):
        return self.mc.delete_backup(iid, fn)

    def mc_screens(self, iid):
        return self.mc.screenshots(iid)

    def mc_screen(self, iid, fn):
        p = self.mc.screenshot_path(iid, fn)
        with Image.open(p) as im:
            im = im.convert("RGB")
            im.thumbnail((420, 260), Image.LANCZOS)
            return _data_uri(im, quality=78)

    def mc_open(self, iid, sub):
        inst = self._mc_inst_or_err(iid)
        base = self.mc.game_dir(inst)
        path = os.path.join(base, sub) if sub else base
        os.makedirs(path, exist_ok=True)
        return self.open_folder(path)

    def mc_accounts(self):
        return self.mc.accounts_view()

    def mc_add_offline(self, name):
        return self.mc.add_offline(name)

    def mc_add_ely(self, username, password, totp=""):
        return self.mc.add_ely(username, password, totp)

    def mc_import_accounts(self, path):
        return self.mc.import_accounts(path)

    def mc_select_account(self, aid):
        return self.mc.select_account(aid)

    def mc_remove_account(self, aid):
        return self.mc.remove_account(aid)

    def mc_ms_start(self):
        return self.mc.ms_start()

    def mc_ms_poll(self):
        return self.mc.ms_poll()


for _n in [n for n in list(Backend.__dict__) if n.startswith("mc_")]:
    setattr(Backend, _n, Backend._safe(Backend.__dict__[_n]))

API_METHODS = [n for n, v in Backend.__dict__.items()
               if callable(v) and not n.startswith("_") and n not in ("attach", "toast", "on_minimized", "show_window", "hide_window", "quit")]
