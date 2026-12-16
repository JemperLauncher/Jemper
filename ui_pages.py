import os
import tkinter as tk

import customtkinter as ctk
from tkinter import filedialog

import art_gen
import customart
import steam_art
import finders
import games as gm
import minecraft
import settings
from translations import tr
from theme import *


def _btn(parent, text, cmd, primary=False, danger=False, width=190, state="normal"):
    kw = dict(width=width, command=cmd, state=state)
    if primary:
        kw.update(fg_color=HOLO_BLUE, text_color="black")
    elif danger:
        kw.update(fg_color="transparent", border_width=1, border_color="#7a2a24", hover_color="#3a1512")
    else:
        kw.update(fg_color=ELEVATED, hover_color=ELEVATED_HOVER, border_width=1, border_color=BORDER, text_color="white")
    return ctk.CTkButton(parent, text=text, **kw)


def _panel(page, title):
    ctk.CTkLabel(page, text=title, text_color=HOLO_BLUE, font=("Sans-Serif", 11, "bold")).pack(
        anchor="w", padx=28, pady=(20, 6))
    p = ctk.CTkFrame(page, fg_color=PANEL_LIGHT, corner_radius=RADIUS, border_width=1, border_color=BORDER)
    p.pack(fill="x", padx=24)
    return p


def _row(panel):
    r = ctk.CTkFrame(panel, fg_color="transparent")
    r.pack(fill="x", padx=12, pady=8)
    return r


def _kv(panel, key, value):
    r = ctk.CTkFrame(panel, fg_color="transparent")
    r.pack(fill="x", padx=14, pady=3)
    ctk.CTkLabel(r, text=key, width=150, anchor="w", text_color=MUTED).pack(side="left")
    ctk.CTkLabel(r, text=value or "—", anchor="w", justify="left", wraplength=760).pack(side="left")


def _buttons(panel, specs):
    wrap = ctk.CTkFrame(panel, fg_color="transparent")
    wrap.pack(fill="x", padx=10, pady=8)
    for i, (text, cmd, kw) in enumerate(specs):
        _btn(wrap, text, cmd, **kw).grid(row=i // 4, column=i % 4, padx=4, pady=4, sticky="w")


def _reload(app, game):
    if game.kind in ("roblox", "studio", "minecraft"):
        for g in gm.launcher_games(True):
            if g.id == game.id:
                game = g
    app.show_game(game)


def build_game_page(app, game, parent):
    page = ctk.CTkScrollableFrame(parent, fg_color=BG_BLACK, corner_radius=0)
    page.pack(fill="both", expand=True)

    hero = ctk.CTkLabel(page, text="", width=HERO_W, height=HERO_H)
    hero.pack(padx=10)
    head = ctk.CTkFrame(page, fg_color="transparent")
    icon = ctk.CTkLabel(head, text="", width=72, height=72)
    ctk.CTkButton(page, text=tr("back"), width=90, height=30, fg_color="#000000", hover_color="#1a1a1a",
                  border_width=1, border_color="#333333", command=app.go_back).place(in_=hero, x=14, y=14)

    def paint_art():
        if not hero.winfo_exists():
            return
        src = app._custom_pil(game, "banner") or app._steam_pil(game, "hero") or app._steam_pil(game, "header")
        w2, h2 = HERO_W * 2, HERO_H * 2
        base = art_gen.cover(src, w2, h2) if src else art_gen.placeholder(game.kind, game.name, w2, h2)
        hero.configure(image=app._ctk_image(art_gen.fade_bottom(base, bg=BG_RGB, start=0.3, end=0.95), (HERO_W, HERO_H)))
        icon.configure(image=app.icon_ctk(game, 72))

    head.pack(fill="x", padx=28, pady=(0, 0))
    icon.pack(side="left")
    titles = ctk.CTkFrame(head, fg_color="transparent")
    titles.pack(side="left", padx=16)
    ctk.CTkLabel(titles, text=game.name, font=("Sans-Serif", 26, "bold"), anchor="w").pack(anchor="w")
    color = MUTED if game.installed else "#d9822b"
    ctk.CTkLabel(titles, text=game.subtitle, text_color=color, anchor="w").pack(anchor="w")
    fav_on = game.id in (settings.get("favorites", []) or [])
    _btn(titles, ("\u2605 " + tr("favorite")) if fav_on else ("\u2606 " + tr("add_fav")),
         lambda: app.toggle_favorite(game), width=170).pack(anchor="w", pady=(6, 0))
    play_btn = ctk.CTkButton(head, text="", width=220, height=50, corner_radius=14, font=("Sans-Serif", 16, "bold"))
    play_btn.pack(side="right")
    app.bind_play_button(game, play_btn)

    paint_art()
    app.request_art(game, ("hero", "header", "poster"), paint_art)

    {"steam": _steam_page, "roblox": _roblox_page, "studio": _roblox_page,
     "minecraft": _minecraft_page, "custom": _custom_page}[game.kind](app, game, page)
    _appearance(app, game, page)
    ctk.CTkLabel(page, text="", height=20).pack()


def _steam_page(app, game, page):
    info = game.extra
    p = _panel(page, tr("info"))
    _kv(p, "Source", "Steam")
    _kv(p, "AppID", game.appid)
    _kv(p, "Install folder", game.path)
    _kv(p, "Library", info.get("library", ""))
    _kv(p, "Size on disk", gm.fmt_size(info.get("size", 0)))
    _kv(p, "Last updated", gm.fmt_date(info.get("last_updated", 0)))
    ctk.CTkLabel(p, text="", height=4).pack()

    def uninstall():
        app.show_confirm_overlay(
            tr("uninstall"), f'Steam will ask to uninstall "{game.name}".',
            lambda: finders.launch_custom("shortcut", f"steam://uninstall/{game.appid}"),
            ok_text=tr("uninstall"), accent="#d9534f")

    a = _panel(page, "")
    _buttons(a, [
        (tr("install_folder"), lambda: app.open_folder(game.path), {}),
        (tr("steam_store"), lambda: finders.open_url(f"https://store.steampowered.com/app/{game.appid}"), {}),
        (tr("steam_props"), lambda: finders.launch_custom("shortcut", f"steam://nav/games/details/{game.appid}"), {}),
        (tr("uninstall"), uninstall, {"danger": True}),
    ])


def _pick_file(title, types):
    return filedialog.askopenfilename(title=title, filetypes=types)


def _roblox_page(app, game, page):
    is_studio = game.kind == "studio"
    key = "studio" if is_studio else "roblox"
    exe = "RobloxStudioBeta.exe" if is_studio else "RobloxPlayerBeta.exe"
    bs = finders.get("bloxstrap")

    p = _panel(page, tr("info"))
    _kv(p, "Studio" if is_studio else "Player", game.path or "not found")
    _kv(p, "Bloxstrap / Fishstrap", bs or "not found (Roblox is started directly)")
    ctk.CTkLabel(p, text="", height=4).pack()

    def locate():
        path = _pick_file(f"Select {exe}", [(exe, exe), ("Executable", "*.exe")])
        if path:
            if key == "roblox":
                settings.set("roblox_path", path)
            else:
                finders._remember("studio", path)
            _reload(app, game)

    def bs_settings():
        try:
            finders.open_bloxstrap_settings()
        except Exception as e:
            app.show_overlay_message("Bloxstrap", str(e))

    specs = [(tr("install_folder"), lambda: app.open_folder(os.path.dirname(game.path)),
              {"state": "normal" if game.path else "disabled"})]
    if not is_studio:
        specs.append((tr("bloxstrap_settings"), bs_settings, {"state": "normal" if bs else "disabled"}))
    specs += [(tr("locate"), locate, {}), (tr("scan_drives"), app.deep_scan, {})]
    _buttons(_panel(page, ""), specs)


def _minecraft_page(app, game, page):
    p = _panel(page, tr("folders"))
    row = _row(p)

    def open_mc(key):
        try:
            app.open_folder(minecraft.ensure_folder(key))
        except FileNotFoundError as e:
            app.show_overlay_message("Not found", str(e))

    def choose_dir():
        path = filedialog.askdirectory(title="Select .minecraft folder", initialdir=minecraft.get_dir())
        if path:
            settings.set("minecraft_dir", os.path.normpath(path))
            _reload(app, game)

    menu_btn = _btn(row, tr("open_folder_menu"), None, primary=True, width=200)

    def popup():
        m = tk.Menu(app, tearoff=0, bg="#111214", fg="white", activebackground=HOLO_BLUE,
                    activeforeground="black", bd=0, relief="flat")
        for key, _sub, label in minecraft.FOLDERS:
            n = minecraft.count_items(key) if key != "main" else 0
            m.add_command(label=label + (f"   ({n})" if n else ""), command=lambda k=key: open_mc(k))
        m.add_separator()
        m.add_command(label="Choose .minecraft folder...", command=choose_dir)
        try:
            m.tk_popup(menu_btn.winfo_rootx(), menu_btn.winfo_rooty() + menu_btn.winfo_height())
        finally:
            m.grab_release()

    menu_btn.configure(command=popup)
    menu_btn.pack(side="left", padx=4)
    for key, label in (("mods", "Mods"), ("saves", "Worlds"), ("screenshots", "Screenshots"), ("resourcepacks", "Packs")):
        n = minecraft.count_items(key)
        _btn(row, f"{label} ({n})" if n else label, lambda k=key: open_mc(k), width=130).pack(side="left", padx=4)

    s = _panel(page, tr("settings"))
    _kv(s, tr("mc_dir"), minecraft.get_dir() + ("" if minecraft.exists() else "   (not found)"))
    r1 = _row(s)
    _btn(r1, tr("browse"), choose_dir, width=110).pack(side="left", padx=4)
    _btn(r1, tr("reset"), lambda: (settings.set("minecraft_dir", ""), _reload(app, game)), width=80).pack(side="left", padx=4)

    _kv(s, tr("launcher_path"), game.path or "not found")
    r2 = _row(s)

    def pick_launcher():
        path = _pick_file("Select Minecraft launcher", [("Executable", "*.exe"), ("All files", "*.*")])
        if path:
            settings.set("minecraft_launcher", path)
            _reload(app, game)

    _btn(r2, tr("browse"), pick_launcher, width=110).pack(side="left", padx=4)
    _btn(r2, tr("reset"), lambda: (settings.set("minecraft_launcher", ""), _reload(app, game)), width=80).pack(side="left", padx=4)
    _btn(r2, tr("scan_drives"), app.deep_scan, width=150).pack(side="left", padx=4)

    profiles = minecraft.read_profiles()
    ctk.CTkLabel(s, text=tr("memory"), text_color=MUTED).pack(anchor="w", padx=14, pady=(10, 0))
    if not profiles:
        ctk.CTkLabel(s, text="No launcher profiles found (launcher_profiles.json). "
                             "Run the Minecraft Launcher once.", text_color="#666666").pack(anchor="w", padx=14, pady=(2, 10))
    else:
        by_label = {f"{v['label']} [{pid[:6]}]": pid for pid, v in profiles.items()}
        labels = list(by_label)
        mem_row = _row(s)
        combo = ctk.CTkComboBox(mem_row, values=labels, width=240, state="readonly")
        combo.set(labels[0])
        combo.pack(side="left", padx=4)
        max_gb = max(4, min(32, minecraft.total_ram_gb() - 1))
        slider = ctk.CTkSlider(mem_row, from_=1, to=max_gb, number_of_steps=max_gb - 1, width=220)
        value_lbl = ctk.CTkLabel(mem_row, text="", width=60)

        def show_val(v):
            value_lbl.configure(text=f"{int(round(v))} GB")

        def load_profile(_=None):
            gb = minecraft.ram_gb_from_args(profiles[by_label[combo.get()]]["java_args"])
            slider.set(min(max(gb, 1), max_gb))
            show_val(slider.get())

        combo.configure(command=load_profile)
        slider.configure(command=show_val)
        slider.pack(side="left", padx=10)
        value_lbl.pack(side="left")
        load_profile()

        def apply():
            try:
                minecraft.set_profile_ram(by_label[combo.get()], int(round(slider.get())))
                app.show_overlay_message(
                    "Saved", f"Memory set to {int(round(slider.get()))} GB.\n"
                             "Close the Minecraft Launcher before changing this — otherwise it overwrites the file.")
            except Exception as e:
                app.show_overlay_message("Couldn't save", str(e))

        _btn(mem_row, tr("apply"), apply, width=90).pack(side="left", padx=10)

    i = _panel(page, tr("info"))
    versions = minecraft.list_versions()
    _kv(i, "Installed versions", ", ".join(versions[:10]) + (f" (+{len(versions) - 10})" if len(versions) > 10 else "")
        if versions else "none found")
    _kv(i, "Mods", str(minecraft.count_items("mods")))
    _kv(i, "Worlds", str(minecraft.count_items("saves")))
    ctk.CTkLabel(i, text="", height=4).pack()


def _custom_page(app, game, page):
    e = game.extra["entry"]
    p = _panel(page, tr("info"))
    _kv(p, "Type", game.subtitle)
    _kv(p, "Target", e.target)
    _kv(p, "Steam AppID (art)", e.steam_appid if e.steam_appid not in ("", "-") else
        ("not found in Steam" if e.steam_appid == "-" else "searching..."))
    ctk.CTkLabel(p, text="", height=4).pack()
    folder = gm.folder_of(game)
    _buttons(_panel(page, ""), [
        (tr("open_folder"), lambda: app.open_folder(folder), {"state": "normal" if folder else "disabled"}),
        (tr("edit"), lambda: app.open_add_game_dialog(e), {}),
        (tr("remove"), lambda: app.remove_custom(game), {"danger": True}),
    ])


IMG_TYPES = [("Images", "*.png *.jpg *.jpeg *.bmp *.gif *.webp"), ("All files", "*.*")]


def _choose(app, game, kind):
    path = filedialog.askopenfilename(title=tr("choose_image"), filetypes=IMG_TYPES)
    if not path:
        return
    try:
        customart.set_image(game, kind, path)
    except Exception as e:
        app.show_overlay_message("Couldn't use this image", str(e))
        return
    app.show_game(game)


def _reset(app, game, kind):
    customart.clear(game.id, kind)
    app.show_game(game)


def _appearance(app, game, page):
    p = _panel(page, tr("appearance"))
    for kind in ("banner", "logo"):
        custom = customart.has(game.id, kind)
        steam = (not custom) and game.appid and any(steam_art.cached(game.appid, k) for k in customart.STEAM_KINDS[kind])
        status = tr("custom_image") if custom else (tr("steam_image") if steam else tr("default_image"))
        r = _row(p)
        ctk.CTkLabel(r, text=tr(kind), width=90, anchor="w").pack(side="left")
        ctk.CTkLabel(r, text=status, width=140, anchor="w", text_color=HOLO_BLUE if custom else MUTED).pack(side="left")
        _btn(r, tr("choose_image"), lambda k=kind: _choose(app, game, k), width=160).pack(side="left", padx=4)
        _btn(r, tr("reset"), lambda k=kind: _reset(app, game, k), width=90,
             state="normal" if custom else "disabled").pack(side="left", padx=4)
    ctk.CTkLabel(p, text=tr("appearance_hint"), text_color="#666666").pack(anchor="w", padx=14, pady=(0, 10))
