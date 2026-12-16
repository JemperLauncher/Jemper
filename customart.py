import os
import hashlib

from PIL import Image

import settings
import steam_art

DIR = os.path.join(settings.APP_DIR, "custom_art")
os.makedirs(DIR, exist_ok=True)

STEAM_KINDS = {"banner": ("header", "hero"), "logo": ("poster",)}
MAX_SIDE = {"banner": 1920, "logo": 512}


def _key(gid):
    return hashlib.md5(gid.encode("utf-8")).hexdigest()[:12]


def _map():
    return dict(settings.get("custom_art", {}) or {})


def get(gid, kind):
    p = _map().get(gid, {}).get(kind)
    return p if p and os.path.exists(p) else None


def has(gid, kind):
    return get(gid, kind) is not None


def blocks_steam(gid, steam_kind):
    return any(steam_kind in STEAM_KINDS[k] and has(gid, k) for k in STEAM_KINDS)


def set_image(game, kind, src):
    with Image.open(src) as im:
        im.load()
        side = MAX_SIDE[kind]
        im = im.convert("RGBA" if kind == "logo" else "RGB")
        im.thumbnail((side, side), Image.LANCZOS)
        ext = "png" if kind == "logo" else "jpg"
        dest = os.path.join(DIR, f"{_key(game.id)}_{kind}.{ext}")
        if ext == "jpg":
            im.save(dest, quality=92)
        else:
            im.save(dest)
    data = _map()
    data.setdefault(game.id, {})[kind] = dest
    settings.set("custom_art", data)
    if game.appid:
        for k in STEAM_KINDS[kind]:
            steam_art.remove(game.appid, k)


def clear(gid, kind):
    data = _map()
    path = data.get(gid, {}).pop(kind, None)
    if not data.get(gid):
        data.pop(gid, None)
    settings.set("custom_art", data)
    if path:
        try:
            os.remove(path)
        except OSError:
            pass


def rename(old_gid, new_gid):
    data = _map()
    if old_gid in data and old_gid != new_gid:
        moved = {}
        for kind, path in data.pop(old_gid).items():
            ext = os.path.splitext(path)[1]
            dest = os.path.join(DIR, f"{_key(new_gid)}_{kind}{ext}")
            try:
                os.replace(path, dest)
                moved[kind] = dest
            except OSError:
                pass
        if moved:
            data[new_gid] = moved
        settings.set("custom_art", data)
