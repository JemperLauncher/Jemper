import re

import settings

ACCENTS = {"Blue": "#33B5E5", "Green": "#3DDC84", "Purple": "#A78BFA",
           "Orange": "#FF9F43", "Red": "#FF5C5C", "Pink": "#FF7EB6", "Yellow": "#FFD84D", "Teal": "#2DD4BF"}

THEMES = {
    "Midnight": dict(bg="#0a0c10", side="#0d1016", panel="#12151c", light="#141821", border="#1f2430"),
    "Graphite": dict(bg="#0f0f11", side="#131315", panel="#19191c", light="#1c1c20", border="#2a2a30"),
    "Ocean": dict(bg="#06101a", side="#08141f", panel="#0d1b2a", light="#10202f", border="#1b3045"),
    "Forest": dict(bg="#080f0b", side="#0a130e", panel="#101c15", light="#12211a", border="#1d3326"),
    "Plum": dict(bg="#0f0a14", side="#120c18", panel="#191122", light="#1c1326", border="#2c1f3a"),
    "Pitch": dict(bg="#000000", side="#050505", panel="#0b0b0b", light="#101010", border="#222222"),
}
CARD_SIZES = {"Small": (172, 80), "Medium": (222, 105), "Large": (300, 142)}
RADII = {"Sharp": 6, "Rounded": 14, "Pill": 22}
SCALES = {"90%": 0.9, "100%": 1.0, "110%": 1.1}


def _hex_ok(value):
    return bool(re.fullmatch(r"#[0-9a-fA-F]{6}", (value or "").strip()))


def _rgb(hex_color):
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))


def shade(hex_color, k):
    r, g, b = _rgb(hex_color)
    if k >= 1:
        r, g, b = (min(255, int(c + (255 - c) * (k - 1))) for c in (r, g, b))
    else:
        r, g, b = (int(c * k) for c in (r, g, b))
    return "#%02x%02x%02x" % (r, g, b)


def tint(hex_color, base, amount):
    a, b = _rgb(hex_color), _rgb(base)
    return "#%02x%02x%02x" % tuple(int(b[i] * (1 - amount) + a[i] * amount) for i in range(3))


_custom = (settings.get("accent_hex", "") or "").strip()
HOLO_BLUE = _custom if _hex_ok(_custom) else ACCENTS.get(settings.get("accent", "Blue"), "#33B5E5")
ACCENT_HOVER = shade(HOLO_BLUE, 0.82)
GOLD = "#e6b422"

_t = THEMES.get(settings.get("theme", "Midnight"), THEMES["Midnight"])
BG_BLACK = _t["bg"]
BG_RGB = _rgb(BG_BLACK)
SIDEBAR = _t["side"]
PANEL_DARK = _t["panel"]
PANEL_DARKER = _t["side"]
PANEL_LIGHT = _t["light"]
BORDER = _t["border"]
ELEVATED = shade(_t["light"], 1.12)
ELEVATED_HOVER = shade(_t["light"], 1.22)
MUTED = "#8a93a6"
GREEN = "#4CAF50"
RED = "#C42B1C"
STEAM_BLUE = "#66c0f4"

WINDOW_W, WINDOW_H = 1240, 720
SIDEBAR_W = 220
CONTENT_W = WINDOW_W - SIDEBAR_W - 50

CARD_W, _bh = CARD_SIZES.get(settings.get("card_size", "Medium"), CARD_SIZES["Medium"])
CARD_BANNER_H = _bh
COLUMNS = max(2, CONTENT_W // (CARD_W + 16))
RADIUS = RADII.get(settings.get("radius", "Rounded"), 14)
HERO_W, HERO_H = 1000, 250
UI_SCALE = SCALES.get(settings.get("ui_scale", "100%"), 1.0)
