import hashlib
import random
import colorsys

from PIL import Image, ImageDraw, ImageFont, ImageOps


def vgrad(w, h, top, bottom):
    col = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(h - 1, 1)
        col.putpixel((0, y), tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3)))
    return col.resize((w, h))


def cover(img, w, h):
    return ImageOps.fit(img.convert("RGB"), (w, h), Image.LANCZOS, centering=(0.5, 0.5))


def round_corners(img, radius):
    img = img.convert("RGBA")
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.size[0] - 1, img.size[1] - 1), radius, fill=255)
    img.putalpha(mask)
    return img


def square_icon(img, size, radius=None):
    out = cover(img, size, size)
    return round_corners(out, radius if radius is not None else size // 6)


def contain_icon(img, size):
    img = img.convert("RGBA")
    img.thumbnail((size, size), Image.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(img, ((size - img.width) // 2, (size - img.height) // 2), img)
    return canvas


def fade_bottom(img, bg=(0, 0, 0), start=0.35, end=1.0):
    w, h = img.size
    mask = Image.new("L", (1, h))
    for y in range(h):
        t = min(1.0, max(0.0, (y / h - start) / (end - start)))
        mask.putpixel((0, y), int(255 * min(1.0, t ** 1.4)))
    mask = mask.resize((w, h))
    return Image.composite(Image.new("RGB", (w, h), bg), img.convert("RGB"), mask)


def roblox_art(w, h):
    img = vgrad(w, h, (30, 30, 36), (8, 8, 10))
    s = 4
    big = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    side = int(min(w, h) * 0.52) * s
    cx, cy = w * s // 2, h * s // 2
    import math
    ang = math.radians(-14)

    def sq(scale):
        pts = []
        for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            x, y = dx * side * scale / 2, dy * side * scale / 2
            pts.append((cx + x * math.cos(ang) - y * math.sin(ang), cy + x * math.sin(ang) + y * math.cos(ang)))
        return pts

    d.polygon(sq(1.0), fill=(226, 35, 26, 255))
    d.polygon(sq(0.34), fill=(14, 14, 17, 255))
    big = big.resize((w, h), Image.LANCZOS)
    img = img.convert("RGBA")
    img.alpha_composite(big)
    return img.convert("RGB")


def minecraft_art(w, h):
    cell = max(6, h // 14)
    cols, rows = w // cell + 1, h // cell + 1
    rnd = random.Random(7)
    small = Image.new("RGB", (cols, rows))
    ground = int(rows * 0.58)
    sky = vgrad(cols, rows, (104, 170, 244), (176, 214, 255))
    for y in range(rows):
        for x in range(cols):
            if y < ground:
                small.putpixel((x, y), sky.getpixel((x, y)))
            elif y == ground:
                g = rnd.choice([(93, 156, 58), (84, 146, 52), (103, 168, 66)])
                small.putpixel((x, y), g)
            elif y < ground + max(2, rows // 6):
                d = rnd.choice([(122, 82, 48), (112, 74, 42), (134, 92, 56)])
                small.putpixel((x, y), d)
            else:
                st = rnd.choice([(112, 112, 112), (100, 100, 100), (125, 125, 125)])
                small.putpixel((x, y), st)
    return small.resize((cols * cell, rows * cell), Image.NEAREST).crop((0, 0, w, h))


def _name_color(name, s=0.45, v=0.32):
    hue = int(hashlib.md5((name or "?").encode("utf-8")).hexdigest()[:4], 16) / 0xFFFF
    return tuple(int(c * 255) for c in colorsys.hsv_to_rgb(hue, s, v))


def _font(size):
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return None


def generic_art(name, w, h):
    base = _name_color(name)
    img = vgrad(w, h, base, tuple(max(0, c // 4) for c in base))
    ch = (name or "?").strip()[:1].upper()
    if ch.isascii() and ch.isalnum():
        f = _font(int(h * 0.55))
        if f:
            d = ImageDraw.Draw(img)
            d.text((w / 2, h / 2), ch, font=f, anchor="mm", fill=tuple(min(255, c + 70) for c in base))
    return img


def placeholder(kind, name, w, h):
    if kind in ("roblox", "studio"):
        img = roblox_art(w, h)
        if kind == "studio":
            img = Image.blend(img, Image.new("RGB", (w, h), (20, 70, 140)), 0.35)
        return img
    if kind == "minecraft":
        return minecraft_art(w, h)
    return generic_art(name, w, h)


def round_top(img, radius):
    img = img.convert("RGBA")
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.size[0] - 1, img.size[1] - 1 + radius), radius, fill=255)
    img.putalpha(mask)
    return img
