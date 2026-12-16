import os

import customtkinter as ctk
from PIL import Image
from tkinter import filedialog

import config
import discord_rpc
import finders
import settings
import steam_art
import steam_scan
import translations
import updater
from translations import tr
from theme import *

TXT = {
    "s_general": ("General", "常规"), "s_general_d": ("Language, window and launchers", "语言、窗口与启动器"),
    "s_appearance": ("Appearance", "外观"), "s_appearance_d": ("Make Jemper look the way you like", "按你的喜好定制外观"),
    "s_behavior": ("Behavior", "行为"), "s_behavior_d": ("How Jemper acts around your games", "Jemper 在游戏中的行为"),
    "s_library": ("Library", "游戏库"), "s_library_d": ("Steam, scanning and images", "Steam、扫描与图片"),
    "s_discord": ("Discord", "Discord"), "s_discord_d": ("Show your game in your Discord profile", "在 Discord 资料中显示当前游戏"),
    "s_updates": ("Updates", "更新"), "s_updates_d": ("Keep Jemper up to date", "保持 Jemper 为最新版本"),
    "s_about": ("About", "关于"), "s_about_d": ("Jemper launcher", "Jemper 启动器"),
    "s_language": ("Interface language", "界面语言"), "s_language_d2": ("Choose the language of Jemper", "选择 Jemper 的语言"),
    "s_import_d": ("Load a .pak file with translations", "加载 .pak 翻译文件"),
    "s_ontop": ("Always on top", "窗口置顶"), "s_ontop_d": ("Keep Jemper above other windows", "让 Jemper 保持在其他窗口之上"),
    "s_studio": ("Roblox Studio card", "Roblox Studio 卡片"), "s_studio_d": ("Show Roblox Studio next to your launchers", "在启动器旁显示 Roblox Studio"),
    "s_data": ("Data folder", "数据文件夹"), "s_data_d": ("Settings, cache and library live here", "设置、缓存和游戏库存放于此"),
    "s_theme": ("Color theme", "颜色主题"), "s_theme_d": ("Background colors of the whole app", "整个应用的背景配色"),
    "s_accent": ("Accent color", "主题色"), "s_accent_d": ("Buttons, highlights and the active menu item", "按钮、高亮和当前菜单项"),
    "s_cardsize": ("Card size", "卡片大小"), "s_cardsize_d": ("How big game cards are on Home and Library", "主页和游戏库中游戏卡片的大小"),
    "s_radius": ("Corners", "圆角"), "s_radius_d": ("Roundness of cards and panels", "卡片和面板的圆角程度"),
    "s_scale": ("Interface scale", "界面缩放"), "s_scale_d": ("Make everything smaller or bigger", "整体缩小或放大"),
    "s_hero": ("Featured banner", "推荐横幅"), "s_hero_d": ("Big banner with your latest game on Home", "主页上显示最近游戏的大横幅"),
    "s_wall": ("Background image", "背景图片"), "s_wall_d": ("Shown behind the featured banner", "显示在推荐横幅后面"),
    "s_wall_op": ("Image brightness", "图片亮度"), "s_wall_op_d": ("How strongly the background image shows", "背景图片的显示强度"),
    "s_upd_start": ("Check for updates on launch", "启动时检查更新"), "s_upd_start_d": ("Looks for a newer Jemper on GitHub", "在 GitHub 上查找新版本"),
    "s_minimize": ("Minimize when a game starts", "启动游戏时最小化"), "s_minimize_d": ("Jemper steps out of the way", "让 Jemper 退到一边"),
    "s_confirm": ("Confirm before closing a game", "关闭游戏前确认"), "s_confirm_d": ("Asks first so you don't lose progress", "先询问，避免丢失进度"),
    "s_hide": ("Hide missing launchers", "隐藏未安装的启动器"), "s_hide_d": ("Roblox and Minecraft cards disappear if not installed", "未安装时隐藏 Roblox 和 Minecraft 卡片"),
    "s_steam": ("Steam folder", "Steam 文件夹"), "s_rescan": ("Rescan Steam", "重新扫描 Steam"),
    "s_rescan_d": ("Reads your Steam libraries again", "重新读取 Steam 游戏库"),
    "s_scandrv": ("Search all drives", "搜索所有磁盘"), "s_scandrv_d": ("Looks for Roblox, Minecraft, Bloxstrap and Steam", "查找 Roblox、Minecraft、Bloxstrap 和 Steam"),
    "s_sort": ("Default sort", "默认排序"), "s_sort_d": ("Order of games in Library", "游戏库中的排列顺序"),
    "s_cache": ("Image cache", "图片缓存"), "s_clear": ("Clear", "清除"),
    "s_dc_on": ("Discord activity", "Discord 状态"), "s_dc_on_d": ("Show what you play in your profile", "在资料中显示你正在玩的游戏"),
    "s_dc_id": ("Application ID", "应用 ID"), "s_dc_id_d": ("ID of your Discord application", "你的 Discord 应用 ID"),
    "s_dc_status": ("Status", "状态"),
    "s_ver": ("Current version", "当前版本"), "s_repo": ("GitHub repository", "GitHub 仓库"),
    "s_repo_d": ("owner/repo where updates are published", "发布更新的 owner/repo"),
    "s_check": ("Check now", "立即检查"), "s_check_d": ("Look for a newer version right now", "立即查找新版本"),
    "s_releases": ("Releases page", "发布页面"), "s_releases_d": ("Open all versions on GitHub", "在 GitHub 上打开所有版本"),
    "s_about_text": ("A game launcher for Roblox, Minecraft, Steam and your own games.", "Roblox、Minecraft、Steam 及自定义游戏的启动器。"),
    "s_restart_title": ("Restart needed", "需要重启"), "s_restart_q": ("Restart Jemper to apply this change?", "重启 Jemper 以应用此更改？"),
    "s_restart_now": ("Restart now", "立即重启"), "s_later": ("Later", "稍后"),
    "s_nav_library": ("Library", "游戏库"), "s_all": ("All", "全部"), "s_favs": ("Favorites", "收藏"),
    "s_launchers": ("Launchers", "启动器"), "s_steamf": ("Steam", "Steam"), "s_mine": ("My games", "我的游戏"),
    "s_recent": ("Recently played", "最近游玩"), "s_see_all": ("See all", "查看全部"), "s_your_library": ("Your library", "你的游戏库"),
    "s_games_count": ("games", "款游戏"), "s_browse": ("Browse", "浏览"), "s_set": ("Set", "设置"),
}
for _k, (_en, _zh) in TXT.items():
    translations.STRINGS["en"][_k] = _en
    translations.STRINGS["zh"][_k] = _zh

SECTIONS = [
    ("general", "⚙", "#4f8cff"), ("appearance", "◐", "#b06cff"), ("behavior", "⚡", "#ff9f43"),
    ("library", "▤", "#3ddc84"), ("discord", "✉", "#7289da"), ("updates", "⬇", "#33b5e5"),
    ("about", "ⓘ", "#8a93a6"),
]
ICON_FONT = ("Segoe UI Symbol", 17, "bold")


def chip(parent, glyph, color, size=42):
    return ctk.CTkLabel(parent, text=glyph, width=size, height=size, corner_radius=12,
                        fg_color=tint(color, PANEL_LIGHT, 0.2), text_color=color, font=ICON_FONT)


def row(parent, glyph, color, title, desc=""):
    r = ctk.CTkFrame(parent, fg_color=PANEL_LIGHT, corner_radius=RADIUS, border_width=1, border_color=BORDER)
    r.pack(fill="x", pady=5)
    chip(r, glyph, color).pack(side="left", padx=(14, 12), pady=12)
    col = ctk.CTkFrame(r, fg_color="transparent")
    col.pack(side="left", fill="x", expand=True, pady=10)
    ctk.CTkLabel(col, text=title, font=("Sans-Serif", 13, "bold"), anchor="w").pack(anchor="w")
    d = ctk.CTkLabel(col, text=desc, text_color=MUTED, font=("Sans-Serif", 11), anchor="w",
                     justify="left", wraplength=360)
    if desc:
        d.pack(anchor="w")
    ctl = ctk.CTkFrame(r, fg_color="transparent")
    ctl.pack(side="right", padx=14)
    ctl.desc = d
    return ctl


def btn(parent, text, cmd, primary=False, width=130):
    kw = dict(fg_color=HOLO_BLUE, text_color="black", hover_color=ACCENT_HOVER) if primary else \
        dict(fg_color=ELEVATED, hover_color=ELEVATED_HOVER, text_color="white", border_width=1, border_color=BORDER)
    b = ctk.CTkButton(parent, text=text, command=cmd, width=width, height=32, **kw)
    b.pack(side="left", padx=3)
    return b


def menu(parent, values, current, command, width=170):
    m = ctk.CTkOptionMenu(parent, values=values, command=command, width=width, height=32)
    m.set(current)
    m.pack(side="left")
    return m


def switch_row(app, host, glyph, color, title, desc, key, default=False, after=None):
    ctl = row(host, glyph, color, title, desc)
    sw = ctk.CTkSwitch(ctl, text="", width=46)

    def changed():
        settings.set(key, bool(sw.get()))
        if after:
            after(bool(sw.get()))

    sw.configure(command=changed)
    if settings.get(key, default):
        sw.select()
    sw.pack()
    return sw


def restart_menu(app, host, glyph, color, title, desc, key, options, default):
    ctl = row(host, glyph, color, title, desc)

    def changed(v):
        settings.set(key, v)
        app.ask_restart()

    menu(ctl, list(options), settings.get(key, default), changed)


def sec_general(app, host):
    ctl = row(host, "Aa", "#4f8cff", tr("s_language"), tr("s_language_d2"))
    labels = translations.LANGUAGE_LABELS
    menu(ctl, list(labels.values()), labels.get(translations.current_lang(), "English (EN)"), app.on_language_change)
    btn(row(host, "⭳", "#4f8cff", tr("import_lang_pkg"), tr("s_import_d")), tr("s_browse"), app.pick_pak_file)
    switch_row(app, host, "↑", "#4f8cff", tr("s_ontop"), tr("s_ontop_d"), "always_on_top",
               after=lambda v: app.attributes("-topmost", v))
    switch_row(app, host, "S", "#4f8cff", tr("s_studio"), tr("s_studio_d"), "show_studio")
    btn(row(host, "▣", "#4f8cff", tr("s_data"), tr("s_data_d")), tr("open_folder"),
        lambda: app.open_folder(settings.APP_DIR))


def sec_appearance(app, host):
    restart_menu(app, host, "◐", "#b06cff", tr("s_theme"), tr("s_theme_d"), "theme", THEMES, "Midnight")

    ctl = row(host, "●", HOLO_BLUE, tr("s_accent"), tr("s_accent_d"))
    current = (settings.get("accent_hex", "") or settings.get("accent", "Blue"))

    def pick(name):
        settings.set("accent", name)
        settings.set("accent_hex", "")
        app.ask_restart()

    for name, color in ACCENTS.items():
        on = current == name
        ctk.CTkButton(ctl, text="✓" if on else "", width=26, height=26, corner_radius=13, fg_color=color,
                      hover_color=shade(color, 1.25), text_color="black", border_width=2 if on else 0,
                      border_color="white", command=lambda n=name: pick(n)).pack(side="left", padx=2)
    hexbox = ctk.CTkEntry(ctl, width=86, height=30, placeholder_text="#RRGGBB")
    hexbox.pack(side="left", padx=(10, 4))
    if settings.get("accent_hex", ""):
        hexbox.insert(0, settings.get("accent_hex", ""))

    def set_hex():
        from theme import _hex_ok
        v = hexbox.get().strip()
        if _hex_ok(v):
            settings.set("accent_hex", v)
            app.ask_restart()
        else:
            app.show_overlay_message(tr("s_accent"), "Use the format #RRGGBB, for example #FF7A00")

    btn(ctl, tr("s_set"), set_hex, width=60)

    restart_menu(app, host, "▦", "#b06cff", tr("s_cardsize"), tr("s_cardsize_d"), "card_size", CARD_SIZES, "Medium")
    restart_menu(app, host, "◢", "#b06cff", tr("s_radius"), tr("s_radius_d"), "radius", RADII, "Rounded")
    restart_menu(app, host, "⤢", "#b06cff", tr("s_scale"), tr("s_scale_d"), "ui_scale", SCALES, "100%")
    switch_row(app, host, "▭", "#b06cff", tr("s_hero"), tr("s_hero_d"), "show_hero", True)

    ctl = row(host, "▨", "#b06cff", tr("s_wall"), tr("s_wall_d"))
    btn(ctl, tr("change_walls"), app.pick_wallpaper)
    btn(ctl, tr("reset"), app.reset_wallpaper, width=80)
    ctl = row(host, "◑", "#b06cff", tr("s_wall_op"), tr("s_wall_op_d"))
    slider = ctk.CTkSlider(ctl, from_=0, to=100, width=200, command=app.on_wallpaper_slide)
    slider.set(app.wallpaper_opacity)
    slider.pack()


def sec_behavior(app, host):
    switch_row(app, host, "⬇", "#ff9f43", tr("s_upd_start"), tr("s_upd_start_d"), "check_updates", True)
    switch_row(app, host, "–", "#ff9f43", tr("s_minimize"), tr("s_minimize_d"), "minimize_on_launch")
    switch_row(app, host, "?", "#ff9f43", tr("s_confirm"), tr("s_confirm_d"), "confirm_close_game")
    switch_row(app, host, "⊘", "#ff9f43", tr("s_hide"), tr("s_hide_d"), "hide_missing_launchers")


def sec_library(app, host):
    found = steam_scan.find_steam_path(deep=False)
    ctl = row(host, "▤", "#3ddc84", tr("s_steam"), found or "Steam not found")

    def browse():
        p = filedialog.askdirectory(title="Select Steam folder (the one with steamapps)")
        if not p:
            return
        if not os.path.isdir(os.path.join(p, "steamapps")):
            app.show_overlay_message("Not a Steam folder", "This folder has no 'steamapps' inside.")
            return
        settings.set("steam_path", os.path.normpath(p))
        app.rescan_steam()

    btn(ctl, tr("s_browse"), browse, width=90)
    btn(ctl, tr("reset"), lambda: (settings.set("steam_path", ""), app.show_settings("library")), width=80)
    btn(row(host, "⟳", "#3ddc84", tr("s_rescan"), tr("s_rescan_d")), tr("s_rescan"), app.rescan_steam, True, 150)
    btn(row(host, "⌕", "#3ddc84", tr("s_scandrv"), tr("s_scandrv_d")), tr("scan_drives"), app.deep_scan, width=150)
    labels = {"name": tr("sort_name"), "recent": tr("sort_recent"), "size": tr("sort_size")}
    ctl = row(host, "⇅", "#3ddc84", tr("s_sort"), tr("s_sort_d"))
    menu(ctl, list(labels.values()), labels.get(settings.get("sort", "name"), labels["name"]),
         lambda v: settings.set("sort", next(k for k, x in labels.items() if x == v)), 200)
    size_mb = steam_art.cache_size_bytes() / 1024 / 1024

    def clear():
        steam_art.clear_cache()
        app._ctk_cache.clear()
        app.show_settings("library")

    btn(row(host, "✖", "#3ddc84", tr("s_cache"), f"{size_mb:.1f} MB"), tr("s_clear"), clear, width=90)


def sec_discord(app, host):
    status = []
    sw = switch_row(app, host, "●", "#7289da", tr("s_dc_on"), tr("s_dc_on_d"), "discord_activity",
                    after=lambda v: (app.on_discord_toggle(v), app.after(1600, refresh)))
    ctl = row(host, "#", "#7289da", tr("s_dc_id"), tr("s_dc_id_d"))
    entry = ctk.CTkEntry(ctl, width=190, height=32, placeholder_text="1234567890")
    entry.pack(side="left")
    if settings.get("discord_client_id", "") or discord_rpc.client_id():
        entry.insert(0, discord_rpc.client_id() or "")

    def save():
        settings.set("discord_client_id", entry.get().strip())
        if settings.get("discord_activity", False):
            discord_rpc.discord_activity.stop()
            discord_rpc.discord_activity.start()
        app.after(1600, refresh)

    btn(ctl, tr("save"), save, width=70)
    sctl = row(host, "ℹ", "#7289da", tr("s_dc_status"), "")
    lbl = ctk.CTkLabel(sctl, text="", width=220, anchor="e")
    lbl.pack()

    def refresh():
        if not lbl.winfo_exists():
            return
        rpc = discord_rpc.discord_activity
        if not settings.get("discord_activity", False):
            lbl.configure(text="Off", text_color=MUTED)
        elif rpc.connected:
            lbl.configure(text="Connected ✓", text_color=GREEN)
        else:
            lbl.configure(text=rpc.last_error or "Connecting...", text_color="#d9822b")

    refresh()


def sec_updates(app, host):
    row(host, "v", "#33b5e5", tr("s_ver"), config.APP_VERSION)
    ctl = row(host, "/", "#33b5e5", tr("s_repo"), tr("s_repo_d"))
    entry = ctk.CTkEntry(ctl, width=200, height=32, placeholder_text="owner/repo")
    entry.pack(side="left")
    if updater.repo():
        entry.insert(0, updater.repo())
    btn(ctl, tr("save"), lambda: settings.set("github_repo", entry.get().strip()), width=70)
    ctl = row(host, "⟳", "#33b5e5", tr("s_check"), tr("s_check_d"))

    def on_result(info, err):
        d = ctl.desc
        if not d.winfo_exists():
            return
        if info:
            d.configure(text=f"{tr('update_found')}: {info['version']}", text_color=HOLO_BLUE)
        elif err:
            d.configure(text=f"Couldn't check: {err}", text_color="#d9534f")
        else:
            d.configure(text=tr("up_to_date"), text_color=GREEN)

    def check():
        settings.set("github_repo", entry.get().strip())
        ctl.desc.configure(text="...", text_color=MUTED)
        app.check_updates(manual=True, on_result=on_result)

    btn(ctl, tr("s_check"), check, True)
    btn(row(host, "➜", "#33b5e5", tr("s_releases"), tr("s_releases_d")), tr("s_releases"),
        lambda: finders.open_url(f"https://github.com/{updater.repo()}/releases"), width=140)


def sec_about(app, host):
    card = ctk.CTkFrame(host, fg_color=PANEL_LIGHT, corner_radius=RADIUS, border_width=1, border_color=BORDER)
    card.pack(fill="x", pady=5)
    try:
        img = ctk.CTkImage(Image.open(config.resource_path("logo.png")), size=(88, 88))
        ctk.CTkLabel(card, text="", image=img).pack(side="left", padx=22, pady=22)
    except Exception:
        pass
    col = ctk.CTkFrame(card, fg_color="transparent")
    col.pack(side="left", pady=22)
    ctk.CTkLabel(col, text="Jemper", font=("Sans-Serif", 26, "bold")).pack(anchor="w")
    ctk.CTkLabel(col, text=f"{tr('version')} {config.APP_VERSION}", text_color=HOLO_BLUE).pack(anchor="w")
    ctk.CTkLabel(col, text=tr("s_about_text"), text_color=MUTED, wraplength=520, justify="left").pack(anchor="w", pady=(6, 0))


BUILDERS = {"general": sec_general, "appearance": sec_appearance, "behavior": sec_behavior,
            "library": sec_library, "discord": sec_discord, "updates": sec_updates, "about": sec_about}


def build(app, parent, section):
    page = ctk.CTkFrame(parent, fg_color=BG_BLACK, corner_radius=0)
    page.pack(fill="both", expand=True)
    nav = ctk.CTkFrame(page, width=250, fg_color=BG_BLACK, corner_radius=0)
    nav.pack(side="left", fill="y", padx=(20, 0), pady=(8, 16))
    nav.pack_propagate(False)
    ctk.CTkLabel(nav, text=tr("nav_settings"), font=("Sans-Serif", 24, "bold")).pack(anchor="w", padx=6, pady=(4, 14))

    for key, glyph, color in SECTIONS:
        active = key == section
        item = ctk.CTkFrame(nav, fg_color=tint(color, BG_BLACK, 0.14) if active else "transparent",
                            corner_radius=RADIUS, height=52)
        item.pack(fill="x", pady=2)
        item.pack_propagate(False)
        c = chip(item, glyph, color, 36)
        c.pack(side="left", padx=(8, 10), pady=8)
        t = ctk.CTkLabel(item, text=tr("s_" + key), font=("Sans-Serif", 13, "bold" if active else "normal"),
                         text_color="white" if active else "#c7cedd")
        t.pack(side="left")
        for w in (item, c, t):
            w.bind("<Button-1>", lambda e, k=key: app.show_settings(k))
            try:
                w.configure(cursor="hand2")
            except Exception:
                pass

    host = ctk.CTkScrollableFrame(page, fg_color=BG_BLACK, corner_radius=0)
    host.pack(side="right", fill="both", expand=True, padx=(10, 18), pady=(8, 10))
    ctk.CTkLabel(host, text=tr("s_" + section), font=("Sans-Serif", 24, "bold")).pack(anchor="w", padx=4)
    ctk.CTkLabel(host, text=tr("s_" + section + "_d"), text_color=MUTED).pack(anchor="w", padx=4, pady=(0, 10))
    BUILDERS[section](app, host)
