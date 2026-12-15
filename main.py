import os
import sys
import time
import queue
import platform
import threading
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor

os.environ.setdefault("KIVY_NO_ARGS", "1")
os.environ.setdefault("KIVY_NO_CONSOLELOG", "1")
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

import customtkinter as ctk
from tkinter import filedialog
from PIL import Image

import config
import settings
import translations
from translations import tr
import discord_rpc
import steam_scan
import steam_art
import art_gen
import finders
import library
import games as gm
import updater
import ui_pages
import running
from theme import *

from kivy.config import Config
Config.set('graphics', 'borderless', '1')
Config.set('graphics', 'width', '460')
Config.set('graphics', 'height', '220')
Config.set('graphics', 'resizable', '0')
try:
    Config.set('kivy', 'window_icon', config.resource_path("iconstandart.ico"))
except Exception:
    pass

from kivy.app import App
from kivy.core.window import Window as KivyWindow
from kivy.lang import Builder
from kivy.uix.screenmanager import Screen
from kivy.clock import Clock
from kivy.animation import Animation

IS_WINDOWS = platform.system() == "Windows"
APP_VERSION = config.APP_VERSION

ctk.set_appearance_mode("dark")

SCAN_RESULTS = {"steam_path": None, "steam_games": {}}
SPLASH_MAX_SCAN_SECONDS = 12


def fix_taskbar_presence(root):
    if not IS_WINDOWS:
        return
    try:
        import ctypes
        GWL_EXSTYLE, WS_EX_APPWINDOW, WS_EX_TOOLWINDOW = -20, 0x00040000, 0x00000080
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(root.winfo_id())
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, (style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW)
        root.withdraw()
        root.after(10, root.deiconify)
    except Exception as e:
        print(f"[taskbar] fix failed: {e}")


SPLASH_KV = """
ScreenManager:
    SplashLayout:

<SplashLayout>:
    name: 'splash'
    canvas.before:
        Color:
            rgba: 0.05, 0.05, 0.06, 1
        Rectangle:
            size: self.size
            pos: self.pos

    BoxLayout:
        orientation: 'vertical'
        padding: 30
        spacing: 15

        Label:
            text: 'JEMPER'
            font_size: '18sp'
            bold: True
            color: 1, 1, 1, 1

        ProgressBar:
            id: pb
            max: 100
            value: 0
            size_hint_y: None
            height: 15

        Label:
            id: status_label
            text: 'Starting...'
            font_size: '11sp'
            color: 0.4, 0.75, 1, 1
            shorten: True
            shorten_from: 'right'
            text_size: self.width, None
"""


class SplashLayout(Screen):

    def on_enter(self):
        self._closing = False
        Clock.schedule_once(lambda dt: self._start_scan_thread(), 0.1)

    def _set(self, value, text):
        Animation(value=value, duration=0.2, t='out_quad').start(self.ids.pb)
        self.ids.status_label.text = text

    def _ui(self, value, text):
        Clock.schedule_once(lambda dt: self._set(value, text), 0)

    def _start_scan_thread(self):
        self._set(5, "Initializing Jemper...")
        threading.Thread(target=self._scan_worker, daemon=True).start()
        Clock.schedule_once(self._force_close_if_stuck, SPLASH_MAX_SCAN_SECONDS + 5)

    def _force_close_if_stuck(self, dt):
        if not self._closing:
            self._ui(100, "Taking longer than expected, continuing...")
            self._close()

    def _scan_worker(self):
        deadline = time.time() + SPLASH_MAX_SCAN_SECONDS
        try:
            self._ui(15, "Loading settings...")
            translations.load_saved_paks()
            translations.set_lang(settings.load().get("language", "en"))

            self._ui(35, "Jemper Helper: looking for Roblox, Minecraft...")
            found = finders.detect_all(deep=False)

            self._ui(65, "Jemper Helper: reading Steam libraries...")
            steam_path, steam_games = steam_scan.scan(
                global_deadline=deadline, deep=False,
                progress_cb=lambda msg: self._ui(80, msg))
            SCAN_RESULTS["steam_path"] = steam_path
            SCAN_RESULTS["steam_games"] = steam_games

            n = sum(1 for k in ("roblox", "minecraft") if found.get(k)) + (1 if steam_path else 0)
            self._ui(100, f"Found {n}/3 launchers, {len(steam_games)} Steam game(s). Launching..")
        except Exception as e:
            print(f"[splash] scan error: {e}")
            self._ui(100, "Scan finished with errors. Launching..")
        finally:
            Clock.schedule_once(lambda dt: self._close(), 0.35)

    def _close(self):
        if self._closing:
            return
        self._closing = True
        try:
            KivyWindow.close()
        except Exception as e:
            print(f"[splash] Window.close() failed: {e}")
        try:
            App.get_running_app().stop()
        except Exception as e:
            print(f"[splash] App.stop() failed: {e}")


class SplashApp(App):
    def build(self):
        return Builder.load_string(SPLASH_KV)


class GameCard(ctk.CTkFrame):

    def __init__(self, master, app, game):
        super().__init__(master, width=CARD_W, height=CARD_BANNER_H + 62, fg_color=PANEL_DARK,
                         border_width=1, border_color=BORDER, corner_radius=12)
        self.app, self.game = app, game
        self.pack_propagate(False)
        self.grid_propagate(False)

        self.banner = ctk.CTkLabel(self, text="", width=CARD_W - 2, height=CARD_BANNER_H, fg_color=PANEL_DARK)
        self.banner.pack(padx=1, pady=(1, 0))
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=(8, 0))
        self.icon = ctk.CTkLabel(row, text="", width=34, height=34)
        self.icon.pack(side="left")
        col = ctk.CTkFrame(row, fg_color="transparent")
        col.pack(side="left", padx=(8, 0))
        name = game.name if len(game.name) <= 24 else game.name[:23] + "…"
        ctk.CTkLabel(col, text=name, font=("Sans-Serif", 13, "bold"), anchor="w").pack(anchor="w")
        color = MUTED if game.installed else "#b0562b"
        self.sub = ctk.CTkLabel(col, text=game.subtitle, text_color=color, font=("Sans-Serif", 11), anchor="w")
        self.sub.pack(anchor="w")

        self.set_art()
        self._bind_tree(self)
        self.update_state()

    def update_state(self):
        if not self.winfo_exists():
            return
        if self.game.id in self.app.running:
            self.sub.configure(text="\u25CF " + tr("running"), text_color=GREEN)
        else:
            self.sub.configure(text=self.game.subtitle, text_color=MUTED if self.game.installed else "#b0562b")

    def set_art(self):
        if not self.winfo_exists():
            return
        try:
            b = self.app.art_ctk(self.game, "header", CARD_W - 2, CARD_BANNER_H)
            i = self.app.icon_ctk(self.game, 34)
            self.banner.configure(image=b)
            self.icon.configure(image=i)
        except Exception as e:
            print(f"[card] art failed: {e}")

    def _bind_tree(self, w):
        w.bind("<Button-1>", lambda e: self.app.show_game(self.game), add="+")
        w.bind("<Enter>", self._enter, add="+")
        w.bind("<Leave>", self._leave, add="+")
        try:
            w.configure(cursor="hand2")
        except Exception:
            pass
        for c in w.winfo_children():
            self._bind_tree(c)

    def _enter(self, _e):
        self.configure(border_color=HOLO_BLUE)

    def _leave(self, _e):
        try:
            x, y = self.winfo_pointerxy()
            w = self.winfo_containing(x, y)
        except Exception:
            w = None
        while w is not None:
            if w is self:
                return
            w = getattr(w, "master", None)
        self.configure(border_color=BORDER)


class JemperLauncher(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Jemper Launcher")
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{WINDOW_W}x{WINDOW_H}+{max(0, (sw - WINDOW_W) // 2)}+{max(0, (sh - WINDOW_H) // 2 - 20)}")
        self.overrideredirect(True)
        self.configure(fg_color=BG_BLACK)
        try:
            self.iconbitmap(config.resource_path("iconstandart.ico"))
        except Exception:
            pass

        self._ui_queue = queue.Queue()
        self.pool = ThreadPoolExecutor(max_workers=4)
        self._ctk_cache = {}
        self.view = "home"
        self.current_game = None
        self.settings_overlay = None
        self.update_bar = None
        self._overlay_stack = []
        self._filter = ""
        self.running = {}
        self.launching = {}
        self.stopping = set()
        self._cards = {}
        self._play_btn = None
        self._rpc_game = None
        self._polling = False
        self._search_job = None
        self._wall_job = None
        self.steam_data = dict(SCAN_RESULTS.get("steam_games") or {})
        if not self.steam_data:
            cached = steam_scan.load_cache()
            if cached:
                self.steam_data = cached.get("games", {})

        self.main_container = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        self.main_container.pack(expand=True, fill="both")

        self.protocol("WM_DELETE_WINDOW", self.exit_app)
        self.bind("<Escape>", self._on_escape)
        self.after(60, self._poll_ui_queue)

        self.apply_saved_settings()
        self._build_topbar()
        self.page_host = ctk.CTkFrame(self.main_container, fg_color=BG_BLACK, corner_radius=0)
        self.page_host.pack(expand=True, fill="both")
        self.show_home()

        self.after(80, lambda: fix_taskbar_presence(self))
        self.after(600, self._background_startup)
        self.after(1500, self._poll_running)


    def ui(self, fn):
        self._ui_queue.put(fn)

    def _poll_ui_queue(self):
        try:
            while True:
                fn = self._ui_queue.get_nowait()
                try:
                    fn()
                except Exception as e:
                    print(f"[ui] callback failed: {e}")
        except queue.Empty:
            pass
        self.after(60, self._poll_ui_queue)


    def apply_saved_settings(self):
        s = settings.load()
        translations.load_saved_paks()
        translations.set_lang(s.get("language", "en"))
        self.wallpaper_path = s.get("wallpaper_path", "")
        self.wallpaper_opacity = s.get("wallpaper_opacity", 50)
        if s.get("discord_activity"):
            discord_rpc.discord_activity.start()
        if s.get("always_on_top"):
            self.attributes("-topmost", True)

    def _background_startup(self):
        self.check_updates()
        if not finders.deep_scan_done() and not (finders.get("roblox") and finders.get("minecraft")):
            def job():
                finders.detect_all(deep=True, deadline=time.time() + 30)
                self.ui(self._after_scan_refresh)
            self.pool.submit(job)

    def _after_scan_refresh(self):
        if self.view == "home" and not self._overlay_stack_alive():
            self.refresh_library()


    def _register_overlay(self, overlay):
        self._overlay_stack.append(overlay)
        return overlay

    def _overlay_stack_alive(self):
        for o in self._overlay_stack:
            try:
                if o.winfo_exists():
                    return True
            except Exception:
                pass
        return False

    def _close_top_overlay(self):
        while self._overlay_stack:
            top = self._overlay_stack.pop()
            try:
                if top.winfo_exists():
                    top.destroy()
                    return True
            except Exception:
                continue
        return False

    def _on_escape(self, _e=None):
        if not self._close_top_overlay() and self.view != "home":
            self.show_home()

    def _make_overlay(self, accent=HOLO_BLUE, full=True):
        overlay = ctk.CTkFrame(self.main_container, fg_color=PANEL_DARKER, corner_radius=0)
        overlay.place(relx=0, rely=0, relwidth=1, relheight=1)
        self._register_overlay(overlay)
        box = ctk.CTkFrame(overlay, fg_color=PANEL_DARK, border_width=1, border_color=accent)
        box.place(relx=0.5, rely=0.5, anchor="center")
        return overlay, box

    def show_overlay_message(self, title, message, accent=HOLO_BLUE):
        overlay, box = self._make_overlay(accent)
        ctk.CTkLabel(box, text=title, font=("Sans-Serif", 18, "bold"), text_color=accent).pack(pady=15, padx=60)
        ctk.CTkLabel(box, text=message, font=("Sans-Serif", 13), wraplength=420, justify="center").pack(pady=10, padx=20)
        ctk.CTkButton(box, text="OK", fg_color="transparent", border_width=1, border_color=accent,
                      command=overlay.destroy).pack(pady=20)
        return overlay

    def show_confirm_overlay(self, title, message, on_confirm, ok_text="OK", cancel_text=None, accent=HOLO_BLUE):
        overlay, box = self._make_overlay(accent)
        ctk.CTkLabel(box, text=title, font=("Sans-Serif", 18, "bold"), text_color=accent).pack(pady=15, padx=60)
        ctk.CTkLabel(box, text=message, font=("Sans-Serif", 13), wraplength=420, justify="center").pack(pady=10, padx=20)
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(pady=20)
        ctk.CTkButton(row, text=cancel_text or tr("cancel"), fg_color="transparent", border_width=1,
                      border_color="#555555", command=overlay.destroy).pack(side="left", padx=8)

        def confirm():
            overlay.destroy()
            on_confirm()

        ctk.CTkButton(row, text=ok_text, fg_color=accent, text_color="black", command=confirm).pack(side="left", padx=8)
        return overlay

    def show_progress_overlay(self, text):
        overlay, box = self._make_overlay()
        ctk.CTkLabel(box, text="Please wait...", font=("Sans-Serif", 16, "bold"),
                     text_color=HOLO_BLUE).pack(pady=(20, 6), padx=60)
        status = ctk.CTkLabel(box, text=text, wraplength=360, justify="center")
        status.pack(pady=(0, 20), padx=20)
        return overlay, status


    def exit_app(self):
        try:
            discord_rpc.discord_activity.stop()
            self.pool.shutdown(wait=False, cancel_futures=True)
            self.destroy()
        finally:
            os._exit(0)

    def minimize_app(self):
        self.overrideredirect(False)
        self.update_idletasks()
        self.state('iconic')
        self.bind("<FocusIn>", self.restore_borderless)

    def restore_borderless(self, _e):
        if self.state() == 'normal':
            self.overrideredirect(True)
            self.unbind("<FocusIn>")
            self.after(30, lambda: fix_taskbar_presence(self))

    def move_window(self, event):
        self.geometry(f'+{event.x_root - self.xwin}+{event.y_root - self.ywin}')

    def get_pos(self, event):
        self.xwin, self.ywin = event.x, event.y

    def _build_topbar(self):
        self.topbar = ctk.CTkFrame(self.main_container, height=45, fg_color=BG_BLACK, corner_radius=0)
        self.topbar.pack(side="top", fill="x")
        for w in (self.topbar,):
            w.bind("<B1-Motion>", self.move_window)
            w.bind("<Button-1>", self.get_pos)
        logo_row = ctk.CTkFrame(self.topbar, fg_color="transparent")
        logo_row.pack(side="left", padx=15)
        logo_row.bind("<B1-Motion>", self.move_window)
        logo_row.bind("<Button-1>", self.get_pos)
        ctk.CTkLabel(logo_row, text="◆", text_color=HOLO_BLUE, font=("Sans-Serif", 15)).pack(side="left", padx=(0, 6))
        lbl = ctk.CTkLabel(logo_row, text="JEMPER", font=("Sans-Serif", 16, "bold"))
        lbl.pack(side="left")
        ctk.CTkLabel(logo_row, text=f"  {APP_VERSION}", text_color="#3a3a3a", font=("Sans-Serif", 10)).pack(side="left")
        ctk.CTkButton(self.topbar, text="✕", width=45, height=45, fg_color="transparent",
                      hover_color=RED, command=self.exit_app).pack(side="right")
        ctk.CTkButton(self.topbar, text="—", width=45, height=45, fg_color="transparent",
                      hover_color="#1a1a1a", command=self.minimize_app).pack(side="right")
        ctk.CTkButton(self.topbar, text="⚙", width=45, height=45, fg_color="transparent",
                      hover_color="#1a1a1a", command=self.open_settings).pack(side="right")


    def _ctk_image(self, pil, size):
        return ctk.CTkImage(light_image=pil, dark_image=pil, size=size)

    def _steam_pil(self, game, kind):
        if game.appid:
            p = steam_art.cached(game.appid, kind)
            if p:
                try:
                    with Image.open(p) as im:
                        return im.convert("RGB")
                except Exception:
                    pass
        return None

    def art_ctk(self, game, kind, w, h):
        src = self._steam_pil(game, kind)
        pil = art_gen.cover(src, w * 2, h * 2) if src else art_gen.placeholder(game.kind, game.name, w * 2, h * 2)
        return self._ctk_image(pil, (w, h))

    def icon_ctk(self, game, size):
        src = self._steam_pil(game, "poster") or self._steam_pil(game, "header")
        if src:
            pil = art_gen.square_icon(src, size * 2)
        else:
            pil = art_gen.round_corners(art_gen.placeholder(game.kind, game.name, size * 2, size * 2), size // 3)
        return self._ctk_image(pil, (size, size))

    def request_art(self, game, kinds, on_done):
        def job():
            appid = game.appid
            entry = game.extra.get("entry") if game.kind == "custom" else None
            if entry is not None and not appid:
                if entry.steam_appid == "-":
                    return
                found = steam_art.search_appid(entry.name)
                if found is None:
                    return
                library.update_game(entry.name, entry.target, steam_appid=found)
                entry.steam_appid = found
                if found == "-":
                    return
                game.appid = appid = found
            if not appid:
                return
            got = False
            for k in kinds:
                if steam_art.cached(appid, k) is None and steam_art.fetch(appid, k):
                    got = True
            if got or entry is not None:
                self.ui(on_done)
        self.pool.submit(job)


    def _clear_page(self):
        for w in self.page_host.winfo_children():
            w.destroy()

    def show_game(self, game):
        self.view, self.current_game = "game", game
        self._clear_page()
        ui_pages.build_game_page(self, game, self.page_host)

    def refresh_view(self):
        if self.view == "game" and self.current_game:
            self.show_game(self.current_game)
        else:
            self.show_home()


    def _band_pil(self):
        w, h = WINDOW_W, BAND_H
        if self.wallpaper_path and os.path.exists(self.wallpaper_path):
            try:
                img = art_gen.cover(Image.open(self.wallpaper_path), w, h)
                alpha = max(0.0, min(1.0, self.wallpaper_opacity / 100))
                img = Image.blend(Image.new("RGB", (w, h), (0, 0, 0)), img, alpha)
                return art_gen.fade_bottom(img, start=0.45)
            except Exception as e:
                print(f"[wallpaper] render failed: {e}")
        return art_gen.vgrad(w, h, (12, 28, 42), (0, 0, 0))

    def show_home(self):
        self.view, self.current_game = "home", None
        self._clear_page()
        page = ctk.CTkFrame(self.page_host, fg_color=BG_BLACK, corner_radius=0)
        page.pack(fill="both", expand=True)

        self._band_img = self._ctk_image(self._band_pil(), (WINDOW_W, BAND_H))
        self.band_label = ctk.CTkLabel(page, text="", image=self._band_img, height=BAND_H, fg_color=BG_BLACK)
        self.band_label.pack(fill="x")

        strip = ctk.CTkFrame(page, height=48, fg_color=PANEL_DARKER, corner_radius=10,
                             border_width=1, border_color=BORDER)
        strip.place(relx=0.5, y=BAND_H - 40, anchor="n", relwidth=0.96)
        ctk.CTkLabel(strip, text=tr("your_games"), font=("Sans-Serif", 16, "bold")).pack(side="left", padx=(16, 10))
        self.library_search = ctk.CTkEntry(strip, placeholder_text=tr("search"), width=240, border_color=BORDER)
        self.library_search.pack(side="left", padx=6, pady=8)
        if self._filter:
            self.library_search.insert(0, self._filter)
        self.library_search.bind("<KeyRelease>", self._on_search)
        ctk.CTkButton(strip, text=tr("add_game"), width=130, command=self.open_add_game_dialog).pack(side="right", padx=(4, 10))
        ctk.CTkButton(strip, text=tr("rescan"), width=110, fg_color="transparent", border_width=1,
                      border_color="#333333", command=self.rescan_steam).pack(side="right", padx=4)

        self.library_scroll = ctk.CTkScrollableFrame(page, fg_color=BG_BLACK, corner_radius=0)
        self.library_scroll.pack(fill="both", expand=True, padx=14, pady=(28, 8))
        self.refresh_library()

    def _on_search(self, _e=None):
        if self._search_job:
            self.after_cancel(self._search_job)
        self._search_job = self.after(200, self._apply_search)

    def _apply_search(self):
        self._filter = self.library_search.get().strip().lower()
        self.refresh_library()

    def refresh_library(self):
        if self.view != "home":
            return
        sf = self.library_scroll
        for w in sf.winfo_children():
            w.destroy()
        self._cards = {}
        q = self._filter
        keep = lambda lst: [g for g in lst if not q or q in g.name.lower()]

        sections = [
            (tr("launchers"), keep(gm.launcher_games(settings.get("show_studio", False))), None),
            (tr("steam"), keep(gm.steam_games(self.steam_data)), "steam"),
            (tr("my_games"), keep(gm.custom_games()), None),
        ]
        shown = 0
        for title, lst, tag in sections:
            if not lst:
                continue
            shown += len(lst)
            ctk.CTkLabel(sf, text=title, text_color=STEAM_BLUE if tag == "steam" else MUTED,
                         font=("Sans-Serif", 13, "bold")).pack(anchor="w", padx=8, pady=(10, 0))
            grid = ctk.CTkFrame(sf, fg_color="transparent")
            grid.pack(fill="x", anchor="w")
            for i, g in enumerate(lst):
                card = GameCard(grid, self, g)
                self._cards[g.id] = card
                card.grid(row=i // 4, column=i % 4, padx=8, pady=8)
                if g.kind in ("steam", "custom"):
                    self.request_art(g, ("header", "poster"), card.set_art)

        if not self.steam_data and not q:
            ctk.CTkLabel(sf, text=tr("no_games") if not library.load_games() else
                         "Steam not found — set its folder in Settings → Library.",
                         text_color="#555555").pack(anchor="w", padx=8, pady=14)
        if q and not shown:
            ctk.CTkLabel(sf, text=f'{tr("no_match")} "{q}".', text_color="#555555").pack(anchor="w", padx=8, pady=20)


    def play(self, game):
        try:
            if game.kind == "steam":
                finders.launch_steam(game.appid)
            elif game.kind == "roblox":
                finders.launch_roblox()
            elif game.kind == "studio":
                finders.launch_studio()
            elif game.kind == "minecraft":
                finders.launch_minecraft()
            else:
                finders.launch_custom(game.extra["entry"].kind, game.path)
        except FileNotFoundError:
            if game.kind in ("roblox", "studio", "minecraft"):
                self.show_confirm_overlay(
                    f"{game.name}: not found",
                    "Couldn't find it in the usual places. Scan all drives, or open the game page "
                    "and point to the file manually.",
                    on_confirm=self.deep_scan, ok_text=tr("scan_drives"))
            else:
                self.show_overlay_message("Launch failed", f"File not found:\n{game.path}")
            return
        except Exception as e:
            self.show_overlay_message("Launch failed", f"Couldn't launch {game.name}:\n{e}")
            return
        self.launching[game.id] = time.time()
        self.update_play_button()
        self.after(800, self._poll_running_now)
        if settings.get("discord_activity", False):
            rpc = discord_rpc.discord_activity
            if not rpc.connected:
                rpc.start()
            rpc.set_playing(game.kind if game.kind in ("roblox", "minecraft") else "other", game.name)
            self._rpc_game = game.id

    def _all_games(self):
        out = gm.launcher_games(settings.get("show_studio", False))
        out += gm.steam_games(self.steam_data)
        out += gm.custom_games()
        return out

    def _poll_running(self):
        self._poll_running_now()
        self.after(2500, self._poll_running)

    def _poll_running_now(self):
        if not running.available() or self._polling:
            return
        self._polling = True

        def job():
            try:
                result = running.scan(self._all_games())
            except Exception as e:
                print(f"[running] scan failed: {e}")
                result = None
            self.ui(lambda: self._apply_running(result))
        self.pool.submit(job)

    def _apply_running(self, result):
        self._polling = False
        if result is None:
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
            if gid not in result and gid == self._rpc_game:
                self._rpc_game = None
                if settings.get("discord_activity", False):
                    discord_rpc.discord_activity.set_idle()
        if old.keys() != result.keys():
            for gid in set(old) | set(result):
                card = self._cards.get(gid)
                if card is not None:
                    card.update_state()
        self.update_play_button()

    def bind_play_button(self, game, btn):
        self._play_btn = (game, btn)
        self.update_play_button()

    def update_play_button(self):
        if not self._play_btn:
            return
        game, btn = self._play_btn
        try:
            if not btn.winfo_exists():
                return
            if game.id in self.stopping:
                btn.configure(text=tr("closing"), state="disabled", fg_color="#4a1b17", text_color="white")
            elif game.id in self.running:
                btn.configure(text="\u25A0   " + tr("close_game"), state="normal", fg_color=RED,
                              hover_color="#e04a3a", text_color="white", command=lambda: self.stop_game(game))
            elif game.id in self.launching:
                btn.configure(text=tr("launching"), state="disabled", fg_color="#1d5a73", text_color="white")
            else:
                btn.configure(text="\u25B6   " + tr("play"), state="normal", fg_color=HOLO_BLUE,
                              hover_color="#2a9fcc", text_color="black", command=lambda: self.play(game))
        except Exception as e:
            print(f"[play button] {e}")

    def stop_game(self, game):
        self.stopping.add(game.id)
        self.update_play_button()

        def job():
            try:
                running.stop(game)
            except Exception as e:
                print(f"[running] stop failed: {e}")
            self.ui(self._poll_running_now)
        self.pool.submit(job)

    def open_folder(self, path):
        try:
            if not path or not os.path.exists(path):
                raise FileNotFoundError(path or "")
            finders.open_path(path)
        except Exception as e:
            self.show_overlay_message("Couldn't open", f"{e}")

    def rescan_steam(self):
        overlay, status = self.show_progress_overlay("Scanning Steam libraries...")

        def job():
            path, games_ = steam_scan.scan(
                global_deadline=time.time() + 30, deep=True,
                progress_cb=lambda m: self.ui(lambda: status.winfo_exists() and status.configure(text=m)))
            finders.detect_all(deep=False)

            def done():
                self.steam_data = games_
                SCAN_RESULTS["steam_path"] = path
                if overlay.winfo_exists():
                    overlay.destroy()
                self.refresh_view()
            self.ui(done)
        self.pool.submit(job)

    def deep_scan(self):
        overlay, status = self.show_progress_overlay("Scanning all drives...")

        def job():
            deadline = time.time() + 45
            cb = lambda m: self.ui(lambda: status.winfo_exists() and status.configure(text=m))
            keys = finders.KEYS if settings.get("show_studio", False) else ("roblox", "minecraft", "bloxstrap")
            finders.detect_all(deep=True, deadline=deadline, progress_cb=cb, keys=keys)
            path, games_ = steam_scan.scan(global_deadline=deadline, deep=True, progress_cb=cb)

            def done():
                self.steam_data = games_
                if overlay.winfo_exists():
                    overlay.destroy()
                self.refresh_view()
            self.ui(done)
        self.pool.submit(job)


    def open_add_game_dialog(self, entry=None):
        overlay, box = self._make_overlay()
        title = tr("edit") if entry else tr("add_game")
        ctk.CTkLabel(box, text=title, font=("Sans-Serif", 18, "bold"), text_color=HOLO_BLUE).pack(pady=15, padx=60)
        name_entry = ctk.CTkEntry(box, placeholder_text="Display name", width=360)
        name_entry.pack(pady=6, padx=20)
        target_entry = ctk.CTkEntry(box, placeholder_text="Path to .exe / folder, or steam://... command", width=360)
        target_entry.pack(pady=6, padx=20)
        appid_entry = ctk.CTkEntry(box, placeholder_text="Steam AppID for artwork (optional — found automatically)", width=360)
        appid_entry.pack(pady=6, padx=20)
        if entry:
            name_entry.insert(0, entry.name)
            target_entry.insert(0, entry.target)
            if entry.steam_appid not in ("", "-"):
                appid_entry.insert(0, entry.steam_appid)

        browse = ctk.CTkFrame(box, fg_color="transparent")
        browse.pack(pady=6)

        def browse_exe():
            path = filedialog.askopenfilename(title="Select .exe", filetypes=[("Executable", "*.exe"), ("All files", "*.*")])
            if path:
                target_entry.delete(0, "end")
                target_entry.insert(0, path)
                if not name_entry.get():
                    name_entry.insert(0, os.path.splitext(os.path.basename(path))[0])

        def browse_folder():
            path = filedialog.askdirectory(title="Select folder")
            if path:
                target_entry.delete(0, "end")
                target_entry.insert(0, path)
                if not name_entry.get():
                    name_entry.insert(0, os.path.basename(path.rstrip("/\\")))

        ctk.CTkButton(browse, text="Browse .exe", width=170, command=browse_exe).pack(side="left", padx=4)
        ctk.CTkButton(browse, text="Browse folder", width=170, command=browse_folder).pack(side="left", padx=4)

        def save():
            name, target = name_entry.get().strip(), target_entry.get().strip()
            appid = appid_entry.get().strip()
            if not name or not target:
                return
            if appid and not appid.isdigit():
                appid = ""
            kind = library.kind_for_target(target)
            if entry:
                library.update_game(entry.name, entry.target, name=name, target=target,
                                    kind=kind, steam_appid=appid)
            else:
                library.add_game(library.GameEntry(name=name, kind=kind, target=target, steam_appid=appid))
            overlay.destroy()
            self.view, self.current_game = "home", None
            self.show_home()

        ctk.CTkButton(box, text=tr("save"), fg_color=HOLO_BLUE, text_color="black", command=save).pack(pady=(15, 6))
        ctk.CTkButton(box, text=tr("cancel"), fg_color="transparent", command=overlay.destroy).pack(pady=(0, 15))

    def remove_custom(self, game):
        e = game.extra["entry"]

        def do():
            library.remove_game(e.name, e.target)
            self.show_home()
        self.show_confirm_overlay(tr("remove"), f'Remove "{e.name}" from Jemper?\n(The game itself is not deleted.)',
                                  do, ok_text=tr("remove"), accent="#d9534f")


    def check_updates(self, manual=False, on_result=None):
        def job():
            info, err = updater.check()
            self.ui(lambda: self._on_update_result(info, err, manual, on_result))
        self.pool.submit(job)

    def _on_update_result(self, info, err, manual, on_result):
        if err:
            print(f"[update] check skipped/failed: {err}")
        if info and (manual or settings.get("skipped_update", "") != info["version"]):
            self.show_update_banner(info)
        if on_result:
            on_result(info, err)

    def hide_update_bar(self):
        if self.update_bar is not None:
            try:
                self.update_bar.destroy()
            except Exception:
                pass
            self.update_bar = None

    def show_update_banner(self, info):
        self.hide_update_bar()
        bar = ctk.CTkFrame(self.main_container, fg_color="#0c2733", border_width=1,
                           border_color=HOLO_BLUE, corner_radius=0, height=42)
        bar.pack(fill="x", before=self.page_host)
        self.update_bar = bar
        ctk.CTkLabel(bar, text=f"⬆  {tr('update_found')}: {info['version']}",
                     font=("Sans-Serif", 13, "bold"), text_color=HOLO_BLUE).pack(side="left", padx=(16, 8), pady=8)
        ctk.CTkLabel(bar, text=f"({tr('version')} {APP_VERSION})", text_color=MUTED,
                     font=("Sans-Serif", 11)).pack(side="left")
        ctk.CTkButton(bar, text="✕", width=30, height=28, fg_color="transparent", hover_color="#1a3a48",
                      command=self.hide_update_bar).pack(side="right", padx=(2, 10))

        def skip():
            settings.set("skipped_update", info["version"])
            self.hide_update_bar()

        ctk.CTkButton(bar, text=tr("update_later"), width=130, height=28, fg_color="transparent",
                      border_width=1, border_color="#335", command=skip).pack(side="right", padx=4)
        ctk.CTkButton(bar, text=tr("update_notes"), width=110, height=28, fg_color="transparent",
                      border_width=1, border_color=HOLO_BLUE,
                      command=lambda: self.show_overlay_message(
                          f"{info['name']}", (info["notes"] or "No release notes.")[:900])).pack(side="right", padx=4)
        ctk.CTkButton(bar, text=tr("update_download"), width=110, height=28, fg_color=HOLO_BLUE, text_color="black",
                      command=lambda: finders.open_url(info["download_url"] or info["page_url"])).pack(side="right", padx=4)


    def open_settings(self):
        if self.settings_overlay is not None:
            try:
                if self.settings_overlay.winfo_exists():
                    return
            except Exception:
                pass
        self.settings_overlay = ctk.CTkFrame(self.main_container, fg_color=BG_BLACK, corner_radius=0)
        self.settings_overlay.place(relx=0, rely=0.065, relwidth=1, relheight=0.935)
        self._register_overlay(self.settings_overlay)

        sidebar = ctk.CTkFrame(self.settings_overlay, width=220, fg_color=PANEL_DARKER, corner_radius=0)
        sidebar.pack(side="left", fill="y")
        self.content_view = ctk.CTkScrollableFrame(self.settings_overlay, fg_color="transparent", corner_radius=0)
        self.content_view.pack(side="right", expand=True, fill="both", padx=20, pady=20)

        def tab_btn(txt, cmd):
            ctk.CTkButton(sidebar, text=txt, fg_color="transparent", hover_color="#111111",
                          anchor="w", command=cmd).pack(fill="x", pady=2, padx=10)

        tab_btn(tr("tab_main"), self.tab_main)
        tab_btn(tr("tab_library"), self.tab_library)
        tab_btn(tr("tab_about"), self.tab_about)
        ctk.CTkButton(sidebar, text=tr("close"), fg_color=HOLO_BLUE, text_color="black",
                      command=self.close_settings).pack(side="bottom", pady=20, padx=10)
        self.tab_main()

    def close_settings(self):
        if self.settings_overlay is not None:
            try:
                self.settings_overlay.destroy()
            except Exception:
                pass
        self.settings_overlay = None
        self.refresh_view()

    def _reopen_settings(self, tab):
        self.settings_overlay.destroy()
        self.settings_overlay = None
        self.open_settings()
        tab_fn = {"main": self.tab_main, "library": self.tab_library, "about": self.tab_about}[tab]
        tab_fn()

    def clear_view(self):
        for w in self.content_view.winfo_children():
            w.destroy()

    def _title(self, text, color=HOLO_BLUE):
        ctk.CTkLabel(self.content_view, text=text, font=("Sans-Serif", 20, "bold"),
                     text_color=color).pack(anchor="w", pady=10)

    def tab_main(self):
        self.clear_view()
        self._title(tr("main_title").upper() + " " + tr("settings").upper())
        cv = self.content_view

        row = ctk.CTkFrame(cv, fg_color="transparent")
        row.pack(anchor="w", pady=5)
        ctk.CTkButton(row, text=tr("change_walls"), command=self.pick_wallpaper).pack(side="left")
        ctk.CTkButton(row, text=tr("reset"), width=80, fg_color="transparent", border_width=1,
                      border_color="#333333", command=self.reset_wallpaper).pack(side="left", padx=8)

        ctk.CTkLabel(cv, text=tr("wallpaper_transparency")).pack(anchor="w", pady=(15, 0))
        slider = ctk.CTkSlider(cv, from_=0, to=100, command=self.on_wallpaper_slide)
        slider.set(self.wallpaper_opacity)
        slider.pack(anchor="w", pady=5)

        ctk.CTkLabel(cv, text=tr("language")).pack(anchor="w", pady=(15, 0))
        lang_box = ctk.CTkComboBox(cv, values=list(translations.LANGUAGE_LABELS.values()), width=250,
                                   command=self.on_language_change, state="readonly")
        lang_box.set(translations.LANGUAGE_LABELS.get(translations.current_lang(), "English (EN)"))
        lang_box.pack(anchor="w", pady=5)
        ctk.CTkButton(cv, text=tr("import_lang_pkg"), command=self.pick_pak_file).pack(anchor="w", pady=5)

        ctk.CTkLabel(cv, text="Discord", text_color=HOLO_BLUE, font=("Sans-Serif", 14, "bold")).pack(anchor="w", pady=(20, 0))
        self.discord_status = ctk.CTkLabel(cv, text="", text_color=MUTED, wraplength=520, justify="left")
        discord_sw = ctk.CTkSwitch(cv, text=tr("enable_discord"), command=lambda: self.on_discord_toggle(discord_sw))
        if settings.get("discord_activity", False):
            discord_sw.select()
        discord_sw.pack(anchor="w", pady=8)
        idrow = ctk.CTkFrame(cv, fg_color="transparent")
        idrow.pack(anchor="w")
        id_entry = ctk.CTkEntry(idrow, width=260, placeholder_text=tr("discord_id"))
        id_entry.pack(side="left")
        if settings.get("discord_client_id", ""):
            id_entry.insert(0, settings.get("discord_client_id", ""))

        def save_id():
            settings.set("discord_client_id", id_entry.get().strip())
            if settings.get("discord_activity", False):
                discord_rpc.discord_activity.stop()
                discord_rpc.discord_activity.start()
            self._discord_status_later()
        ctk.CTkButton(idrow, text=tr("save"), width=80, command=save_id).pack(side="left", padx=8)
        self.discord_status.pack(anchor="w", pady=4)
        self._discord_status_later(0)

        ctk.CTkLabel(cv, text="Jemper", text_color=HOLO_BLUE, font=("Sans-Serif", 14, "bold")).pack(anchor="w", pady=(20, 0))
        top_sw = ctk.CTkSwitch(cv, text=tr("always_on_top"), command=lambda: self.on_topmost_toggle(top_sw))
        if settings.get("always_on_top", False):
            top_sw.select()
        top_sw.pack(anchor="w", pady=8)
        studio_sw = ctk.CTkSwitch(cv, text=tr("show_studio"), command=lambda: self.on_studio_toggle(studio_sw))
        if settings.get("show_studio", False):
            studio_sw.select()
        studio_sw.pack(anchor="w", pady=8)
        ctk.CTkButton(cv, text=tr("open_data"), fg_color="transparent", border_width=1, border_color="#333333",
                      command=lambda: self.open_folder(settings.APP_DIR)).pack(anchor="w", pady=(15, 5))

    def _discord_status_later(self, delay=1500):
        def upd():
            if not self.discord_status.winfo_exists():
                return
            rpc = discord_rpc.discord_activity
            if not settings.get("discord_activity", False):
                text = "Off"
            elif rpc.connected:
                text = "Connected ✓"
            elif rpc.last_error:
                text = rpc.last_error
            else:
                text = "Connecting..."
            self.discord_status.configure(text=text)
        self.after(delay, upd)

    def tab_library(self):
        self.clear_view()
        self._title(tr("tab_library").upper())
        cv = self.content_view

        ctk.CTkLabel(cv, text=tr("steam_path")).pack(anchor="w")
        found = steam_scan.find_steam_path(deep=False)
        ctk.CTkLabel(cv, text=found or "Steam not found", text_color=MUTED, wraplength=560,
                     justify="left").pack(anchor="w", pady=4)
        row = ctk.CTkFrame(cv, fg_color="transparent")
        row.pack(anchor="w", pady=4)

        def browse_steam():
            p = filedialog.askdirectory(title="Select Steam folder (the one with steamapps)")
            if not p:
                return
            if not os.path.isdir(os.path.join(p, "steamapps")):
                self.show_overlay_message("Not a Steam folder", "This folder has no 'steamapps' inside.")
                return
            settings.set("steam_path", os.path.normpath(p))
            self.rescan_steam()
        ctk.CTkButton(row, text=tr("browse"), width=110, command=browse_steam).pack(side="left")
        ctk.CTkButton(row, text=tr("reset"), width=80, fg_color="transparent", border_width=1, border_color="#333333",
                      command=lambda: (settings.set("steam_path", ""), self.tab_library())).pack(side="left", padx=8)

        ctk.CTkButton(cv, text=tr("rescan_steam"), command=self.rescan_steam).pack(anchor="w", pady=(18, 5))
        ctk.CTkButton(cv, text=tr("scan_drives"), command=self.deep_scan).pack(anchor="w", pady=5)
        ctk.CTkLabel(cv, text="Looks for Roblox, Minecraft, Bloxstrap and Steam on every local drive "
                              "(time-limited, never hangs).", text_color="#666666", wraplength=520,
                     justify="left").pack(anchor="w")

        size_mb = steam_art.cache_size_bytes() / 1024 / 1024
        ctk.CTkLabel(cv, text=f"Image cache: {size_mb:.1f} MB", text_color=MUTED).pack(anchor="w", pady=(24, 4))

        def clear():
            steam_art.clear_cache()
            self._ctk_cache.clear()
            self.tab_library()
        ctk.CTkButton(cv, text=tr("clear_art"), fg_color="transparent", border_width=1, border_color="#333333",
                      command=clear).pack(anchor="w")

    def tab_about(self):
        self.clear_view()
        self._title(tr("tab_about").upper())
        cv = self.content_view
        ctk.CTkLabel(cv, text=f"Jemper {APP_VERSION}", font=("Sans-Serif", 16, "bold")).pack(anchor="w")

        ctk.CTkLabel(cv, text=tr("github_repo")).pack(anchor="w", pady=(18, 0))
        row = ctk.CTkFrame(cv, fg_color="transparent")
        row.pack(anchor="w", pady=4)
        repo_entry = ctk.CTkEntry(row, width=260, placeholder_text="owner/repo")
        repo_entry.pack(side="left")
        if updater.repo():
            repo_entry.insert(0, updater.repo())
        ctk.CTkButton(row, text=tr("save"), width=80,
                      command=lambda: settings.set("github_repo", repo_entry.get().strip())).pack(side="left", padx=8)

        result = ctk.CTkLabel(cv, text="", wraplength=520, justify="left")

        def on_result(info, err):
            if not result.winfo_exists():
                return
            if info:
                result.configure(text=f"{tr('update_found')}: {info['version']}", text_color=HOLO_BLUE)
            elif err:
                result.configure(text=f"Couldn't check: {err}", text_color="#d9534f")
            else:
                result.configure(text=tr("up_to_date"), text_color=GREEN)

        def do_check():
            settings.set("github_repo", repo_entry.get().strip())
            result.configure(text="...", text_color=MUTED)
            self.check_updates(manual=True, on_result=on_result)
        ctk.CTkButton(cv, text=tr("check_updates"), command=do_check).pack(anchor="w", pady=(10, 4))
        result.pack(anchor="w")


    def pick_wallpaper(self):
        path = filedialog.askopenfilename(title=tr("change_walls"),
                                          filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp *.gif")])
        if not path:
            return
        self.wallpaper_path = path
        settings.set("wallpaper_path", path)
        self._render_wallpaper()

    def reset_wallpaper(self):
        self.wallpaper_path = ""
        settings.set("wallpaper_path", "")
        self._render_wallpaper()

    def on_wallpaper_slide(self, value):
        self.wallpaper_opacity = int(value)
        if self._wall_job:
            self.after_cancel(self._wall_job)
        self._wall_job = self.after(120, self._wallpaper_commit)

    def _wallpaper_commit(self):
        settings.set("wallpaper_opacity", self.wallpaper_opacity)
        self._render_wallpaper()

    def _render_wallpaper(self):
        if self.view != "home":
            return
        try:
            self._band_img = self._ctk_image(self._band_pil(), (WINDOW_W, BAND_H))
            self.band_label.configure(image=self._band_img)
        except Exception as e:
            print(f"[wallpaper] {e}")

    def on_language_change(self, label_value):
        code = next((k for k, v in translations.LANGUAGE_LABELS.items() if v == label_value), "en")
        translations.set_lang(code)
        settings.set("language", code)
        self._reopen_settings("main")

    def pick_pak_file(self):
        path = filedialog.askopenfilename(title=tr("import_lang_pkg"), filetypes=[(".pak files", "*.pak")])
        if not path:
            return
        try:
            code = translations.load_pak(path)
            translations.set_lang(code)
            settings.set("language", code)
            self._reopen_settings("main")
        except Exception as e:
            self.show_overlay_message("Import failed", f"Couldn't load .pak file:\n{e}")

    def on_discord_toggle(self, sw):
        active = bool(sw.get())
        settings.set("discord_activity", active)
        if active:
            discord_rpc.discord_activity.start()
        else:
            discord_rpc.discord_activity.stop()
        self._discord_status_later()

    def on_topmost_toggle(self, sw):
        active = bool(sw.get())
        settings.set("always_on_top", active)
        self.attributes("-topmost", active)

    def on_studio_toggle(self, sw):
        settings.set("show_studio", bool(sw.get()))


if __name__ == '__main__':
    SplashApp().run()

    app = JemperLauncher()
    app.mainloop()
