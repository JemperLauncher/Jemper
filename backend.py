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
import minecraft
import running
import settings
import steam_art
import steam_scan
import updater

PUBLIC_KEYS = {
    "language": "en", "theme": "Midnight", "accent_hex": "#33B5E5", "card_size": "Medium",
    "radius": "Rounded", "ui_scale": "100%", "show_hero": True, "compact_sidebar": False,
    "animations": True, "glass": "liquid", "modal_blur": 10, "modal_bright": 75,
    "lens_bezel": 26, "lens_depth": 1.5, "lens_rainbow": 2.0, "lens_blur": 2.5, "lens_saturate": 155,
    "lens_bright": 106, "lens_light": 325, "lens_shine": 90, "lens_tint": 14, "lens_press": 112, "wallpaper_opacity": 50, "discord_activity": False, "always_on_top": False,
    "show_studio": False, "check_updates": True, "minimize_on_launch": False,
    "confirm_close_game": False, "hide_missing_launchers": False, "sort": "name",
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
        if kind == "folder":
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
                "app_dir": settings.APP_DIR}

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
        if settings.get("minimize_on_launch", False) and self.window is not None:
            try:
                self.window.minimize()
            except Exception as e:
                print(f"[minimize] {e}")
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

    def poll(self):
        if running.available() and not self.polling and time.time() - self.last_poll > 2.0:
            self.polling = True
            self.last_poll = time.time()
            self.pool.submit(self._scan_running)
        toasts, self.toasts = self.toasts, []
        return {"running": list(self.running), "launching": list(self.launching),
                "stopping": list(self.stopping), "scan": self.scan_state,
                "rev": self.games_rev, "toasts": toasts, "update": self.update_info,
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

    def window_op(self, op):
        w = self.window
        if w is None:
            return False
        try:
            if op == "min":
                w.minimize()
            elif op == "max":
                w.toggle_fullscreen()
            elif op == "close":
                discord_rpc.discord_activity.stop()
                w.destroy()
        except Exception as e:
            print(f"[window] {e}")
        return True


API_METHODS = [n for n, v in Backend.__dict__.items()
               if callable(v) and not n.startswith("_") and n not in ("attach", "toast")]
