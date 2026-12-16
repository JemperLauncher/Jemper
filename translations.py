import json
import os
import shutil

from settings import APP_DIR

PAK_DIR = os.path.join(APP_DIR, "lang")

STRINGS = {
    "en": {
        "your_games": "YOUR GAMES", "add_game": "+  Add game", "rescan": "↻ Rescan",
        "search": "Search your library...", "launchers": "LAUNCHERS", "steam": "STEAM",
        "my_games": "MY GAMES", "no_games": "No games yet — add one, or install Steam.",
        "no_match": "No games matching",
        "settings_header": "SETTINGS", "tab_main": "Main", "tab_library": "Library", "tab_about": "About",
        "close": "Close", "back": "← Back", "play": "PLAY", "nav_home": "Home", "nav_add": "Add game", "nav_rescan": "Rescan", "nav_settings": "Settings", "now_playing": "NOW PLAYING", "continue_playing": "CONTINUE PLAYING", "featured": "FEATURED", "details": "Details", "welcome": "Add a game or install Steam to get started.", "appearance": "APPEARANCE", "banner": "Banner", "logo": "Logo",
        "choose_image": "Choose image...", "custom_image": "Custom", "steam_image": "From Steam",
        "default_image": "Default", "appearance_hint": "A custom image replaces (and deletes) the Steam one. Reset brings Steam art back.",
        "favorites": "FAVORITES", "favorite": "Favorite", "add_fav": "Add to favorites", "tab_behavior": "Behavior",
        "minimize_on_launch": "Minimize Jemper when a game starts", "confirm_close": "Ask before closing a game",
        "check_updates_start": "Check for updates on startup", "hide_missing": "Hide launchers that aren't installed",
        "sort_name": "Sort: Name", "sort_recent": "Sort: Recently updated", "sort_size": "Sort: Size",
        "accent": "Accent color", "restart_note": "Restart Jemper to apply the new accent color.",
        "close_game_q": "Close this game? Unsaved progress will be lost.", "close_game": "CLOSE GAME", "launching": "LAUNCHING...", "closing": "CLOSING...", "running": "Running", "installed": "Installed",
        "not_detected": "Not detected", "checking": "Checking...",
        "main_title": "Main", "change_walls": "Change walls", "language": "Language",
        "import_lang_pkg": "Import language package (.pak)",
        "wallpaper_transparency": "Wallpaper transparency",
        "enable_discord": "Enable Discord activity", "discord_id": "Discord Application ID",
        "always_on_top": "Always on top", "show_studio": "Show Roblox Studio card",
        "open_data": "Open Jemper data folder",
        "open_folder": "Open folder", "open_folder_menu": "Open folder  ▾",
        "install_folder": "Open install folder", "steam_store": "Steam store page",
        "steam_props": "Properties in Steam", "uninstall": "Uninstall (via Steam)",
        "remove": "Remove from Jemper", "edit": "Edit", "save": "Save", "cancel": "Cancel",
        "bloxstrap_settings": "Bloxstrap settings", "locate": "Locate manually...",
        "scan_drives": "Scan all drives", "rescan_steam": "Rescan Steam",
        "info": "INFO", "settings": "SETTINGS", "folders": "FOLDERS",
        "memory": "Memory (RAM)", "apply": "Apply", "profile": "Profile",
        "mc_dir": ".minecraft folder", "launcher_path": "Launcher path",
        "browse": "Browse...", "reset": "Reset",
        "update_found": "Update found", "update_download": "Download",
        "update_notes": "What's new", "update_later": "Skip this version",
        "check_updates": "Check for updates", "up_to_date": "You have the latest version.",
        "version": "Version", "github_repo": "GitHub repository (owner/repo)",
        "clear_art": "Clear image cache", "steam_path": "Steam folder",
    },
    "zh": {
        "your_games": "我的游戏", "add_game": "+  添加游戏", "rescan": "↻ 重新扫描",
        "search": "搜索游戏库...", "launchers": "启动器", "steam": "STEAM",
        "my_games": "我添加的游戏", "no_games": "还没有游戏 — 添加一个，或安装 Steam。",
        "no_match": "没有匹配的游戏",
        "settings_header": "设置", "tab_main": "主页", "tab_library": "游戏库", "tab_about": "关于",
        "close": "关闭", "back": "← 返回", "play": "开始游戏", "nav_home": "主页", "nav_add": "添加游戏", "nav_rescan": "重新扫描", "nav_settings": "设置", "now_playing": "正在运行", "continue_playing": "继续游戏", "featured": "推荐", "details": "详情", "welcome": "添加游戏或安装 Steam 开始使用。", "appearance": "外观", "banner": "横幅", "logo": "图标",
        "choose_image": "选择图片...", "custom_image": "自定义", "steam_image": "来自 Steam",
        "default_image": "默认", "appearance_hint": "自定义图片会替换并删除 Steam 图片。重置可恢复 Steam 图片。",
        "favorites": "收藏", "favorite": "已收藏", "add_fav": "加入收藏", "tab_behavior": "行为",
        "minimize_on_launch": "启动游戏时最小化 Jemper", "confirm_close": "关闭游戏前询问",
        "check_updates_start": "启动时检查更新", "hide_missing": "隐藏未安装的启动器",
        "sort_name": "排序：名称", "sort_recent": "排序：最近更新", "sort_size": "排序：大小",
        "accent": "主题色", "restart_note": "重启 Jemper 以应用新的主题色。",
        "close_game_q": "关闭此游戏？未保存的进度将丢失。", "close_game": "关闭游戏", "launching": "启动中...", "closing": "关闭中...", "running": "运行中", "installed": "已安装",
        "not_detected": "未检测到", "checking": "检测中...",
        "main_title": "主页", "change_walls": "更换壁纸", "language": "语言",
        "import_lang_pkg": "导入语言包 (.pak)", "wallpaper_transparency": "壁纸透明度",
        "enable_discord": "启用 Discord 状态显示", "discord_id": "Discord 应用 ID",
        "always_on_top": "窗口置顶", "show_studio": "显示 Roblox Studio 卡片",
        "open_data": "打开 Jemper 数据文件夹",
        "open_folder": "打开文件夹", "open_folder_menu": "打开文件夹  ▾",
        "install_folder": "打开安装目录", "steam_store": "Steam 商店页面",
        "steam_props": "在 Steam 中查看属性", "uninstall": "卸载（通过 Steam）",
        "remove": "从 Jemper 移除", "edit": "编辑", "save": "保存", "cancel": "取消",
        "bloxstrap_settings": "Bloxstrap 设置", "locate": "手动选择...",
        "scan_drives": "扫描所有磁盘", "rescan_steam": "重新扫描 Steam",
        "info": "信息", "settings": "设置", "folders": "文件夹",
        "memory": "内存 (RAM)", "apply": "应用", "profile": "配置文件",
        "mc_dir": ".minecraft 文件夹", "launcher_path": "启动器路径",
        "browse": "浏览...", "reset": "重置",
        "update_found": "发现新版本", "update_download": "下载",
        "update_notes": "更新内容", "update_later": "跳过此版本",
        "check_updates": "检查更新", "up_to_date": "已是最新版本。",
        "version": "版本", "github_repo": "GitHub 仓库 (owner/repo)",
        "clear_art": "清除图片缓存", "steam_path": "Steam 文件夹",
    },
}

LANGUAGE_LABELS = {"en": "English (EN)", "zh": "中文 (Chinese)"}

_current_lang = "en"


def set_lang(code: str) -> None:
    global _current_lang
    if code in STRINGS:
        _current_lang = code


def current_lang() -> str:
    return _current_lang


def tr(key: str) -> str:
    table = STRINGS.get(_current_lang, STRINGS["en"])
    return table.get(key, STRINGS["en"].get(key, key))


def _register(data: dict, fallback_code: str) -> str:
    lang_code = str(data.get("lang_code") or fallback_code)
    STRINGS[lang_code] = dict(data.get("strings", {}))
    LANGUAGE_LABELS[lang_code] = data.get("label", f"Imported ({lang_code})")
    return lang_code


def load_pak(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data.get("strings", {}), dict):
        raise ValueError('"strings" must be an object')
    code = _register(data, os.path.splitext(os.path.basename(path))[0])
    os.makedirs(PAK_DIR, exist_ok=True)
    safe = "".join(c for c in code if c.isalnum() or c in "-_") or "lang"
    shutil.copyfile(path, os.path.join(PAK_DIR, safe + ".pak"))
    return code


def load_saved_paks() -> None:
    if not os.path.isdir(PAK_DIR):
        return
    for name in sorted(os.listdir(PAK_DIR)):
        if name.endswith(".pak"):
            try:
                with open(os.path.join(PAK_DIR, name), "r", encoding="utf-8") as f:
                    _register(json.load(f), os.path.splitext(name)[0])
            except (OSError, ValueError):
                continue
