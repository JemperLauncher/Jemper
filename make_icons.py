import math
from PIL import Image, ImageDraw, ImageFilter

S = 1024


def gradient(size, c1, c2):
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        for x in range(size):
            t = (x + y) / (2 * size - 2)
            px[x, y] = tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3))
    return img


def star(draw, cx, cy, r, fill):
    pts = []
    for i in range(8):
        ang = math.pi / 4 * i - math.pi / 2
        rad = r if i % 2 == 0 else r * 0.28
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    draw.polygon(pts, fill=fill)


def build():
    base = gradient(S, (42, 190, 240), (122, 92, 255)).convert("RGBA")
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, S - 1, S - 1), 230, fill=255)
    base.putalpha(mask)

    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((-200, -300, 800, 500), fill=(255, 255, 255, 55))
    glow = glow.filter(ImageFilter.GaussianBlur(60))
    base.alpha_composite(Image.composite(glow, Image.new("RGBA", (S, S), (0, 0, 0, 0)), mask))

    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    letter = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    for layer, color, off in ((shadow, (20, 10, 70, 150), 18), (letter, (255, 255, 255, 255), 0)):
        d = ImageDraw.Draw(layer)
        w = 128
        x = 610 + off
        d.line((x, 250 + off, x, 640 + off), fill=color, width=w)
        d.ellipse((x - w / 2, 190 + off, x + w / 2, 190 + w + off), fill=color)
        cx, cy, r = 440 + off, 640 + off, 170
        d.arc((cx - r, cy - r, cx + r, cy + r), 0, 180, fill=color, width=w)
        d.ellipse((cx - r - w / 2, cy - w / 2, cx - r + w / 2, cy + w / 2), fill=color)
        d.ellipse((cx + r - w / 2, cy - w / 2, cx + r + w / 2, cy + w / 2), fill=color)
    shadow = shadow.filter(ImageFilter.GaussianBlur(22))
    base.alpha_composite(shadow)
    base.alpha_composite(letter)
    star(ImageDraw.Draw(base), 290, 300, 95, (255, 255, 255, 235))
    return base


if __name__ == "__main__":
    icon = build()
    icon.resize((256, 256), Image.LANCZOS).save("logo.png")
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    icon.save("icon.ico", sizes=sizes)
    icon.save("iconstandart.ico", sizes=sizes)
