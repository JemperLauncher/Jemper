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
import subprocess
import ui_settings
import json
import customart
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


def apply_theme():
    try:
        base = os.path.join(os.path.dirname(ctk.__file__), "assets", "themes", "blue.json")
        with open(base, encoding="utf-8") as f:
            t = json.load(f)
        acc, hov = [HOLO_BLUE, HOLO_BLUE], [ACCENT_HOVER, ACCENT_HOVER]
        t["CTkButton"].update(fg_color=acc, hover_color=hov, corner_radius=max(6, RADIUS - 4))
        t["CTkSegmentedButton"].update(selected_color=acc, selected_hover_color=hov, fg_color=[ELEVATED] * 2,
                                      unselected_color=[ELEVATED] * 2, unselected_hover_color=[ELEVATED_HOVER] * 2)
        t["CTkEntry"].update(fg_color=[PANEL_DARK] * 2, border_color=["#2a3040"] * 2, corner_radius=10)
        t["CTkOptionMenu"].update(fg_color=["#1a1f2b"] * 2, button_color=["#232a38"] * 2,
                                  button_hover_color=["#2d3647"] * 2, corner_radius=10)
        t["CTkComboBox"].update(fg_color=[PANEL_DARK] * 2, border_color=["#2a3040"] * 2,
                                button_color=["#232a38"] * 2, button_hover_color=["#2d3647"] * 2, corner_radius=10)
        t["CTkSwitch"].update(progress_color=acc, button_color=["#e8ecf5"] * 2,
                              button_hover_color=["#ffffff"] * 2, fg_color=["#2a3040"] * 2)
        t["CTkSlider"].update(progress_color=acc, button_color=acc, button_hover_color=hov, fg_color=["#2a3040"] * 2)
        t["CTkScrollbar"].update(button_color=["#2a3040"] * 2, button_hover_color=["#3a4256"] * 2)
        path = os.path.join(settings.APP_DIR, "theme.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(t, f)
        ctk.set_default_color_theme(path)
    except Exception as e:
        print(f"[theme] {e}")


apply_theme()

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
        super().__init__(master, width=CARD_W, height=CARD_BANNER_H + 64, fg_color=PANEL_DARK,
                         border_width=1, border_color=BORDER, corner_radius=RADIUS)
        self.app, self.game = app, game
        self.pack_propagate(False)
        self.grid_propagate(False)

        self.banner = ctk.CTkLabel(self, text="", width=CARD_W - 2, height=CARD_BANNER_H, fg_color=PANEL_DARK)
        self.banner.pack(padx=1, pady=(1, 0))
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=(8, 0))
        self.icon = None
        if CARD_W >= 200:
            self.icon = ctk.CTkLabel(row, text="", width=34, height=34)
            self.icon.pack(side="left", padx=(0, 8))
        col = ctk.CTkFrame(row, fg_color="transparent")
        col.pack(side="left")
        limit = max(12, CARD_W // 10 - (4 if self.icon else 0))
        name = ("\u2605 " if game.id in (settings.get("favorites", []) or []) else "") + game.name
        name = name if len(name) <= limit else name[:limit - 1] + "\u2026"
        ctk.CTkLabel(col, text=name, font=("Sans-Serif", 13, "bold"), anchor="w").pack(anchor="w")
        self.sub = ctk.CTkLabel(col, text=game.subtitle, font=("Sans-Serif", 11), anchor="w")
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
            self.banner.configure(image=self.app.art_ctk(self.game, "header", CARD_W - 2, CARD_BANNER_H,
                                                         round_top=max(4, RADIUS - 1)))
            if self.icon is not None:
                self.icon.configure(image=self.app.icon_ctk(self.game, 34))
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
        self._prev_view = "home"
        self._lib_filter = "all"
        self._settings_section = "general"
        self.hero_label = None
        self.nav = {}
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

        self.main_container = ctk.CTkFrame(self, fg_color=BG_BLACK, corner_radius=0)
        self.main_container.pack(expand=True, fill="both")
        self.sidebar = ctk.CTkFrame(self.main_container, width=SIDEBAR_W, fg_color=SIDEBAR, corner_radius=0)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        self.right = ctk.CTkFrame(self.main_container, fg_color=BG_BLACK, corner_radius=0)
        self.right.pack(side="left", expand=True, fill="both")

        self.protocol("WM_DELETE_WINDOW", self.exit_app)
        self.bind("<Escape>", self._on_escape)
        self.after(60, self._poll_ui_queue)

        self.apply_saved_settings()
        self._build_sidebar()
        self._build_topbar()
        self.body = ctk.CTkFrame(self.right, fg_color=BG_BLACK, corner_radius=0)
        self.body.pack(expand=True, fill="both")
        self.page_host = ctk.CTkFrame(self.body, fg_color=BG_BLACK, corner_radius=0)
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
        if settings.get("check_updates", True):
            self.check_updates()
        if not finders.deep_scan_done() and not (finders.get("roblox") and finders.get("minecraft")):
            def job():
                finders.detect_all(deep=True, deadline=time.time() + 30)
                self.ui(self._after_scan_refresh)
            self.pool.submit(job)

    def _after_scan_refresh(self):
        if self.view in ("home", "library") and not self._overlay_stack_alive():
            self.refresh_view()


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
            self.go_back() if self.view == "game" else self.show_home()

    def _make_overlay(self, accent=HOLO_BLUE, full=True):
        overlay = ctk.CTkFrame(self.body, fg_color=PANEL_DARKER, corner_radius=0)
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
        self.topbar = ctk.CTkFrame(self.right, height=40, fg_color=BG_BLACK, corner_radius=0)
        self.topbar.pack(side="top", fill="x")
        self.topbar.bind("<B1-Motion>", self.move_window)
        self.topbar.bind("<Button-1>", self.get_pos)
        ctk.CTkButton(self.topbar, text="\u2715", width=46, height=40, corner_radius=0, fg_color="transparent",
                      hover_color=RED, command=self.exit_app).pack(side="right")
        ctk.CTkButton(self.topbar, text="\u2014", width=46, height=40, corner_radius=0, fg_color="transparent",
                      hover_color="#1a1f2b", command=self.minimize_app).pack(side="right")

    def _nav_btn(self, key, glyph, text, cmd, bottom=False):
        b = ctk.CTkButton(self.sidebar, text=f"{glyph}     {text}", anchor="w", height=42, corner_radius=RADIUS,
                          fg_color="transparent", hover_color=ELEVATED, text_color="#c7cedd",
                          font=("Sans-Serif", 13, "bold"), command=cmd)
        if bottom:
            b.pack(side="bottom", fill="x", padx=12, pady=(2, 14))
        else:
            b.pack(fill="x", padx=12, pady=2)
        self.nav[key] = b
        return b

    def _build_sidebar(self):
        self.nav = {}
        self.sidebar.bind("<B1-Motion>", self.move_window)
        self.sidebar.bind("<Button-1>", self.get_pos)
        logo = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        logo.pack(fill="x", padx=16, pady=(18, 22))
        logo.bind("<B1-Motion>", self.move_window)
        logo.bind("<Button-1>", self.get_pos)
        try:
            img = ctk.CTkImage(Image.open(config.resource_path("logo.png")), size=(42, 42))
            ctk.CTkLabel(logo, text="", image=img).pack(side="left", padx=(0, 10))
        except Exception:
            ctk.CTkLabel(logo, text="\u25C6", text_color=HOLO_BLUE, font=("Sans-Serif", 22)).pack(side="left", padx=(0, 8))
        col = ctk.CTkFrame(logo, fg_color="transparent")
        col.pack(side="left")
        ctk.CTkLabel(col, text="JEMPER", font=("Sans-Serif", 18, "bold")).pack(anchor="w")
        ctk.CTkLabel(col, text=APP_VERSION, text_color="#4b5366", font=("Sans-Serif", 10)).pack(anchor="w")
        self._nav_btn("home", "\u2302", tr("nav_home"), self.show_home)
        self._nav_btn("library", "\u25A4", tr("s_nav_library"), self.show_library)
        self._nav_btn("settings", "\u2699", tr("nav_settings"), self.show_settings, bottom=True)
        ctk.CTkButton(self.sidebar, text="+   " + tr("nav_add"), height=42, corner_radius=RADIUS, fg_color=HOLO_BLUE,
                      hover_color=ACCENT_HOVER, text_color="black", font=("Sans-Serif", 13, "bold"),
                      command=self.open_add_game_dialog).pack(side="bottom", fill="x", padx=12, pady=(2, 6))
        self.now_frame = ctk.CTkFrame(self.sidebar, fg_color=PANEL_LIGHT, corner_radius=RADIUS,
                                      border_width=1, border_color=BORDER)

    def _rebuild_sidebar(self):
        for w in self.sidebar.winfo_children():
            w.destroy()
        self._build_sidebar()
        self._set_nav_active()
        self._update_now_playing()

    def _set_nav_active(self):
        key = self.view if self.view in self.nav else self._prev_view
        for k, b in self.nav.items():
            on = k == key
            b.configure(fg_color=tint(HOLO_BLUE, SIDEBAR, 0.16) if on else "transparent",
                        text_color=HOLO_BLUE if on else "#c7cedd")

    def _update_now_playing(self):
        for w in self.now_frame.winfo_children():
            w.destroy()
        game = None
        if self.running:
            gid = next(iter(self.running))
            game = next((g for g in self._all_games() if g.id == gid), None)
        if game is None:
            self.now_frame.pack_forget()
            return
        ctk.CTkLabel(self.now_frame, text=tr("now_playing"), text_color=GREEN,
                     font=("Sans-Serif", 10, "bold")).pack(anchor="w", padx=12, pady=(10, 4))
        row = ctk.CTkFrame(self.now_frame, fg_color="transparent")
        row.pack(fill="x", padx=12)
        ctk.CTkLabel(row, text="", image=self.icon_ctk(game, 30), width=30, height=30).pack(side="left")
        name = game.name if len(game.name) <= 16 else game.name[:15] + "\u2026"
        lbl = ctk.CTkLabel(row, text=name, font=("Sans-Serif", 12, "bold"))
        lbl.pack(side="left", padx=8)
        for w in (row, lbl):
            w.bind("<Button-1>", lambda e, g=game: self.show_game(g))
        ctk.CTkButton(self.now_frame, text="\u25A0  " + tr("close_game"), height=30, fg_color=RED,
                      hover_color="#e04a3a", text_color="white", font=("Sans-Serif", 11, "bold"),
                      command=lambda g=game: self.stop_game(g)).pack(fill="x", padx=12, pady=(8, 12))
        self.now_frame.pack(side="bottom", fill="x", padx=12, pady=(0, 8))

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

    def _custom_pil(self, game, kind):
        p = customart.get(game.id, kind)
        if not p:
            return None
        try:
            with Image.open(p) as im:
                return im.convert("RGBA" if kind == "logo" else "RGB")
        except Exception:
            return None

    def art_ctk(self, game, kind, w, h, round_top=0):
        src = self._custom_pil(game, "banner") or self._steam_pil(game, kind)
        pil = art_gen.cover(src, w * 2, h * 2) if src else art_gen.placeholder(game.kind, game.name, w * 2, h * 2)
        if round_top:
            pil = art_gen.round_top(pil, round_top * 2)
        return self._ctk_image(pil, (w, h))

    def icon_ctk(self, game, size):
        logo = self._custom_pil(game, "logo")
        src = self._steam_pil(game, "poster") or self._steam_pil(game, "header") or self._custom_pil(game, "banner")
        if logo:
            pil = art_gen.contain_icon(logo, size * 2)
        elif src:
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
            todo = [k for k in kinds if not customart.blocks_steam(game.id, k)]
            for k in todo:
                if steam_art.cached(appid, k) is None and steam_art.fetch(appid, k):
                    got = True
            if got or entry is not None:
                self.ui(on_done)
        self.pool.submit(job)


    def _clear_page(self):
        for w in self.page_host.winfo_children():
            w.destroy()

    def show_game(self, game):
        if self.view in ("home", "library"):
            self._prev_view = self.view
        self.view, self.current_game = "game", game
        self._clear_page()
        self._set_nav_active()
        ui_pages.build_game_page(self, game, self.page_host)

    def refresh_view(self):
        v = self.view
        if v == "game" and self.current_game:
            self.show_game(self.current_game)
        elif v == "library":
            self.show_library()
        elif v == "settings":
            self.show_settings()
        else:
            self.show_home()

    def go_back(self):
        if self._prev_view == "library":
            self.show_library()
        else:
            self.show_home()

    def _featured_game(self):
        games_ = self._all_games()
        if not games_:
            return None
        by = {g.id: g for g in games_}
        for gid in self.running:
            if gid in by:
                return by[gid]
        last = [(t, gid) for gid, t in (settings.get("last_played", {}) or {}).items() if gid in by]
        if last:
            return by[max(last)[1]]
        for gid in settings.get("favorites", []) or []:
            if gid in by:
                return by[gid]
        return next((g for g in games_ if g.installed), games_[0])

    def _hero_pil(self, game, w, h):
        w2, h2 = w * 2, h * 2
        base = None
        if self.wallpaper_path and os.path.exists(self.wallpaper_path):
            try:
                img = art_gen.cover(Image.open(self.wallpaper_path), w2, h2)
                alpha = max(0.0, min(1.0, self.wallpaper_opacity / 100))
                base = Image.blend(Image.new("RGB", (w2, h2), (0, 0, 0)), img, alpha)
            except Exception as e:
                print(f"[wallpaper] render failed: {e}")
        if base is None and game is not None:
            src = self._custom_pil(game, "banner") or self._steam_pil(game, "hero") or self._steam_pil(game, "header")
            base = art_gen.cover(src, w2, h2) if src else art_gen.placeholder(game.kind, game.name, w2, h2)
        if base is None:
            base = art_gen.vgrad(w2, h2, (18, 32, 52), BG_RGB)
        faded = art_gen.fade_bottom(base, bg=BG_RGB, start=0.12, end=0.7)
        return art_gen.round_corners(faded, 36)

    def _paint_hero(self):
        try:
            if not self.hero_label.winfo_exists():
                return
            img = self._ctk_image(self._hero_pil(self._hero_game, HERO_W, HERO_H), (HERO_W, HERO_H))
            self.hero_label.configure(image=img)
        except Exception as e:
            print(f"[hero] {e}")

    def _paint_hero(self):
        try:
            if not self.hero_label or not self.hero_label.winfo_exists():
                return
            img = self._ctk_image(self._hero_pil(self._hero_game, HERO_W, HERO_H), (HERO_W, HERO_H))
            self.hero_label.configure(image=img)
        except Exception as e:
            print(f"[hero] {e}")

    def _sort_games(self, lst):
        mode = settings.get("sort", "name")
        lp = settings.get("last_played", {}) or {}
        if mode == "recent":
            return sorted(lst, key=lambda g: -(lp.get(g.id) or g.extra.get("last_updated", 0)))
        if mode == "size":
            return sorted(lst, key=lambda g: -g.extra.get("size", 0))
        return sorted(lst, key=lambda g: g.name.lower())

    def _cards_grid(self, parent, lst, cols=None):
        cols = cols or COLUMNS
        grid = ctk.CTkFrame(parent, fg_color="transparent")
        grid.pack(fill="x", anchor="w")
        for i, g in enumerate(lst):
            card = GameCard(grid, self, g)
            card.grid(row=i // cols, column=i % cols, padx=8, pady=8)
            self._cards.setdefault(g.id, []).append(card)
            if g.kind in ("steam", "custom"):
                self.request_art(g, ("header", "poster"), card.set_art)
        return grid

    def _row_header(self, parent, title, count=None, on_all=None):
        hdr = ctk.CTkFrame(parent, fg_color="transparent")
        hdr.pack(fill="x", padx=10, pady=(16, 0))
        ctk.CTkLabel(hdr, text=title, font=("Sans-Serif", 17, "bold")).pack(side="left")
        if count is not None:
            ctk.CTkLabel(hdr, text=str(count), text_color="#4b5366").pack(side="left", padx=8)
        if on_all:
            ctk.CTkButton(hdr, text=tr("s_see_all") + "  \u279C", width=110, height=28, fg_color="transparent",
                          hover_color=ELEVATED, text_color=HOLO_BLUE, command=on_all).pack(side="right")

    def show_home(self):
        self.view, self.current_game = "home", None
        self._clear_page()
        self._set_nav_active()
        self._cards = {}
        page = ctk.CTkScrollableFrame(self.page_host, fg_color=BG_BLACK, corner_radius=0)
        page.pack(fill="both", expand=True, padx=(8, 0))
        games_ = self._all_games()
        fav = set(settings.get("favorites", []) or [])
        lp = settings.get("last_played", {}) or {}

        game = self._hero_game = self._featured_game() if settings.get("show_hero", True) else None
        self.hero_label = None
        if game is not None:
            self.hero_label = ctk.CTkLabel(page, text="", width=HERO_W, height=HERO_H, fg_color=BG_BLACK)
            self.hero_label.pack(padx=16, pady=(0, 0), anchor="w")
            self._paint_hero()
            info = ctk.CTkFrame(page, fg_color=BG_BLACK, corner_radius=0)
            info.place(in_=self.hero_label, relx=0, rely=1.0, x=26, y=-14, anchor="sw")
            self.request_art(game, ("hero", "header"), self._paint_hero)
            seen = game.id in self.running or game.id in lp
            ctk.CTkLabel(page, text="  " + (tr("continue_playing") if seen else tr("featured")) + "  ",
                         font=("Sans-Serif", 10, "bold"), text_color="black", fg_color=HOLO_BLUE,
                         corner_radius=6, height=24).place(in_=self.hero_label, x=26, y=22)
            ctk.CTkLabel(info, text=game.name, font=("Sans-Serif", 28, "bold"), anchor="w").pack(anchor="w")
            ctk.CTkLabel(info, text=game.subtitle, text_color=MUTED, anchor="w").pack(anchor="w")
            actions = ctk.CTkFrame(page, fg_color=BG_BLACK, corner_radius=0)
            actions.place(in_=self.hero_label, relx=1.0, rely=1.0, x=-26, y=-18, anchor="se")
            ctk.CTkButton(actions, text=tr("details"), width=110, height=46, corner_radius=RADIUS, fg_color=ELEVATED,
                          hover_color=ELEVATED_HOVER, border_width=1, border_color=BORDER, text_color="white",
                          command=lambda: self.show_game(game)).pack(side="left", padx=(0, 10))
            play = ctk.CTkButton(actions, text="", width=200, height=46, corner_radius=RADIUS,
                                 font=("Sans-Serif", 15, "bold"))
            play.pack(side="left")
            self.bind_play_button(game, play)
        else:
            ctk.CTkLabel(page, text="Jemper", font=("Sans-Serif", 28, "bold")).pack(anchor="w", padx=16, pady=(20, 0))

        if not games_:
            ctk.CTkLabel(page, text=tr("welcome"), text_color=MUTED).pack(anchor="w", padx=16, pady=10)
            return
        recent = sorted([g for g in games_ if lp.get(g.id)], key=lambda g: -lp[g.id])[:COLUMNS]
        favs = [g for g in games_ if g.id in fav][:COLUMNS]
        rest = [g for g in self._sort_games(games_) if g.installed][:COLUMNS * 2]
        if recent:
            self._row_header(page, tr("s_recent"))
            self._cards_grid(page, recent)
        if favs:
            self._row_header(page, tr("favorites").title(), on_all=lambda: self.show_library("favs"))
            self._cards_grid(page, favs)
        self._row_header(page, tr("s_your_library"), len(games_), on_all=lambda: self.show_library("all"))
        self._cards_grid(page, rest)

    def _filter_labels(self):
        return {"all": tr("s_all"), "favs": tr("s_favs"), "launchers": tr("s_launchers"),
                "steam": tr("s_steamf"), "mine": tr("s_mine")}

    def show_library(self, filt=None):
        if filt:
            self._lib_filter = filt
        self.view, self.current_game = "library", None
        self._clear_page()
        self._set_nav_active()
        self._cards = {}
        page = ctk.CTkFrame(self.page_host, fg_color=BG_BLACK, corner_radius=0)
        page.pack(fill="both", expand=True)
        head = ctk.CTkFrame(page, fg_color="transparent")
        head.pack(fill="x", padx=28, pady=(16, 0))
        ctk.CTkLabel(head, text=tr("s_nav_library"), font=("Sans-Serif", 26, "bold")).pack(side="left")
        self.lib_count = ctk.CTkLabel(head, text="", text_color=MUTED)
        self.lib_count.pack(side="left", padx=12)
        ctk.CTkButton(head, text="\u27F3  " + tr("nav_rescan"), width=120, height=34, fg_color=ELEVATED,
                      hover_color=ELEVATED_HOVER, border_width=1, border_color=BORDER, text_color="white",
                      command=self.rescan_steam).pack(side="right")

        tools = ctk.CTkFrame(page, fg_color="transparent")
        tools.pack(fill="x", padx=28, pady=(12, 4))
        labels = self._filter_labels()
        seg = ctk.CTkSegmentedButton(tools, values=list(labels.values()), height=34,
                                     command=lambda v: self._on_filter(v, labels))
        seg.set(labels.get(self._lib_filter, labels["all"]))
        seg.pack(side="left")
        sort_labels = {"name": tr("sort_name"), "recent": tr("sort_recent"), "size": tr("sort_size")}
        sort_menu = ctk.CTkOptionMenu(tools, values=list(sort_labels.values()), width=190, height=34,
                                      command=lambda v: self._on_sort(v, sort_labels))
        sort_menu.set(sort_labels.get(settings.get("sort", "name"), sort_labels["name"]))
        sort_menu.pack(side="right")
        self.library_search = ctk.CTkEntry(tools, placeholder_text=tr("search"), width=230, height=34, corner_radius=17)
        self.library_search.pack(side="right", padx=10)
        if self._filter:
            self.library_search.insert(0, self._filter)
        self.library_search.bind("<KeyRelease>", self._on_search)

        self.library_scroll = ctk.CTkScrollableFrame(page, fg_color=BG_BLACK, corner_radius=0)
        self.library_scroll.pack(fill="both", expand=True, padx=(20, 8), pady=(4, 8))
        self.refresh_library()

    def _on_filter(self, label, labels):
        self._lib_filter = next(k for k, v in labels.items() if v == label)
        self.refresh_library()

    def _on_sort(self, label, labels):
        settings.set("sort", next(k for k, v in labels.items() if v == label))
        self.refresh_library()

    def toggle_favorite(self, game):
        favs = list(settings.get("favorites", []) or [])
        if game.id in favs:
            favs.remove(game.id)
        else:
            favs.append(game.id)
        settings.set("favorites", favs)
        self.show_game(game)

    def _on_search(self, _e=None):
        if self._search_job:
            self.after_cancel(self._search_job)
        self._search_job = self.after(200, self._apply_search)

    def _apply_search(self):
        self._filter = self.library_search.get().strip().lower()
        self.refresh_library()

    def refresh_library(self):
        if self.view != "library":
            return
        sf = self.library_scroll
        for w in sf.winfo_children():
            w.destroy()
        self._cards = {}
        games_ = self._all_games()
        if settings.get("hide_missing_launchers", False):
            games_ = [g for g in games_ if g.installed or g.kind not in ("roblox", "studio", "minecraft")]
        fav = set(settings.get("favorites", []) or [])
        f = self._lib_filter
        keep = {"all": lambda g: True, "favs": lambda g: g.id in fav,
                "launchers": lambda g: g.kind in ("roblox", "studio", "minecraft"),
                "steam": lambda g: g.kind == "steam", "mine": lambda g: g.kind == "custom"}.get(f, lambda g: True)
        q = self._filter
        lst = self._sort_games([g for g in games_ if keep(g) and (not q or q in g.name.lower())])
        self.lib_count.configure(text=f"{len(lst)} {tr('s_games_count')}")
        if not lst:
            msg = f'{tr("no_match")} "{q}".' if q else (tr("no_games") if not games_ else "\u2014")
            ctk.CTkLabel(sf, text=msg, text_color="#555555").pack(anchor="w", padx=8, pady=20)
            return
        self._cards_grid(sf, lst)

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
        lp = dict(settings.get("last_played", {}) or {})
        lp[game.id] = time.time()
        settings.set("last_played", lp)
        if settings.get("minimize_on_launch", False):
            self.minimize_app()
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
            self._update_now_playing()
            for gid in set(old) | set(result):
                for card in self._cards.get(gid, []):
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
                              hover_color=ACCENT_HOVER, text_color="black", command=lambda: self.play(game))
        except Exception as e:
            print(f"[play button] {e}")

    def stop_game(self, game):
        if settings.get("confirm_close_game", False):
            self.show_confirm_overlay(game.name, tr("close_game_q"), lambda: self._do_stop_game(game),
                                      ok_text=tr("close_game"), accent="#d9534f")
        else:
            self._do_stop_game(game)

    def _do_stop_game(self, game):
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
                old_id, new_id = f"custom:{entry.name}|{entry.target}", f"custom:{name}|{target}"
                customart.rename(old_id, new_id)
                settings.set("favorites", [new_id if x == old_id else x for x in settings.get("favorites", [])])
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
        bar = ctk.CTkFrame(self.body, fg_color="#0c2733", border_width=1,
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


    def show_settings(self, section=None):
        if section:
            self._settings_section = section
        self.view, self.current_game = "settings", None
        self._clear_page()
        self._set_nav_active()
        ui_settings.build(self, self.page_host, self._settings_section)

    def open_settings(self):
        self.show_settings()

    def ask_restart(self):
        self.show_confirm_overlay(tr("s_restart_title"), tr("s_restart_q"), self.restart_app,
                                  ok_text=tr("s_restart_now"), cancel_text=tr("s_later"))

    def restart_app(self):
        args = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, os.path.abspath(sys.argv[0])]
        try:
            subprocess.Popen(args)
        finally:
            self.exit_app()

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
        if self.view == "home":
            self._paint_hero()

    def on_language_change(self, label_value):
        code = next((k for k, v in translations.LANGUAGE_LABELS.items() if v == label_value), "en")
        translations.set_lang(code)
        settings.set("language", code)
        self._rebuild_sidebar()
        self.show_settings("general")

    def pick_pak_file(self):
        path = filedialog.askopenfilename(title=tr("import_lang_pkg"), filetypes=[(".pak files", "*.pak")])
        if not path:
            return
        try:
            code = translations.load_pak(path)
            translations.set_lang(code)
            settings.set("language", code)
            self._rebuild_sidebar()
            self.show_settings("general")
        except Exception as e:
            self.show_overlay_message("Import failed", f"Couldn't load .pak file:\n{e}")

    def on_discord_toggle(self, active):
        if active:
            discord_rpc.discord_activity.start()
        else:
            discord_rpc.discord_activity.stop()


if __name__ == '__main__':
    SplashApp().run()
    ctk.set_widget_scaling(UI_SCALE)
    ctk.set_window_scaling(UI_SCALE)

    app = JemperLauncher()
    app.mainloop()
