#!/usr/bin/env python3
"""Draw the Weather Station images as LVGL v9 binaries in src/res/images (needs Pillow).

- Hero sky layers (A8 masks, tinted by the screen through imageProps.recolor): sun, moon, two clouds, rain and
  snow tiles (they loop through imageProps.offsetY), bolt, fog. One mask per layer keeps the package small and lets
  each layer animate on its own.
- Day icons (RGB565 on the card colour, 44 x 42): the same drawings composed in colour, one per condition.
- Tile icons (A8, 28 x 28, one set for every layout): thermometer, droplet, wind, UV, gauge, sunrise.
- Launcher icon (RGB565A8, 92 x 92).
LittleFS gives every file of more than about 512 bytes at least one 4 KB block, so the number of files counts as
much as their size: keep images few, and under 4 KB where it is cheap. Every image except the launcher and tile icons
is written twice: full size for the 1024 x 600 layout (images/full.json) and
scaled by SMALL_SCALE for the 800 x 480 and 480 x 480 layouts (images/small.json, files prefixed "s_"). Both sets use
the same image ids, and root.json loads only the set its variant needs, so the screens never scale images at run time
(software scaling is slow on the ESP32-S31).
Run from the app root: python3 tools/gen_icons.py  (also rewrites the image indexes and tools/sky_layout.json)
"""
import json
import math
import struct
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parent.parent / "src/res/images"
SS = 4                      # supersampling factor
SKY_W, SKY_H = 176, 168     # hero sky canvas (layers are cropped from it; offsets go to the screen)
CF_A8, CF_RGB565, CF_RGB565A8 = 0x0E, 0x12, 0x14
CARD = "#141C34"            # card colour of the 7-day forecast (tools/gen_screen.py)
SMALL_SCALE = 0.78          # must match SMALL["s"] in tools/gen_screen.py
SCALE, PREFIX = 1.0, ""     # set by main() for the pass that writes the small set


def scaled(im):
    if SCALE == 1.0:
        return im
    w, h = im.size
    return im.resize((max(1, round(w * SCALE)), max(1, round(h * SCALE))), Image.LANCZOS)


# ---------- LVGL binary writers ----------

def write_a8(name, im):
    a = scaled(im.getchannel("A") if im.mode == "RGBA" else im)
    w, h = a.size
    (OUT / (PREFIX + name + ".bin")).write_bytes(struct.pack("<BBHHHHH", 0x19, CF_A8, 0, w, h, w, 0) + a.tobytes())
    return {"id": name, "src": PREFIX + name + ".bin", "width": w, "height": h}


def write_rgb565(name, im, bg):
    """Opaque RGB565 on a fixed background: 2 bytes per pixel, so a 44 x 42 icon fits one 4 KB LittleFS block."""
    im = scaled(im.convert("RGBA"))
    w, h = im.size
    base = Image.new("RGBA", im.size, tuple(int(bg[i:i + 2], 16) for i in (1, 3, 5)) + (255,))
    rgb = bytearray()
    for r, g, b, _ in Image.alpha_composite(base, im).getdata():
        rgb += struct.pack("<H", ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3))
    (OUT / (PREFIX + name + ".bin")).write_bytes(struct.pack("<BBHHHHH", 0x19, CF_RGB565, 0, w, h, w * 2, 0) + bytes(rgb))
    return {"id": name, "src": PREFIX + name + ".bin", "width": w, "height": h}


def write_rgb565a8(name, im):
    im = scaled(im.convert("RGBA"))
    w, h = im.size
    rgb, alpha = bytearray(), bytearray()
    for r, g, b, a in im.getdata():
        rgb += struct.pack("<H", ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3))
        alpha.append(a)
    header = struct.pack("<BBHHHHH", 0x19, CF_RGB565A8, 0, w, h, w * 2, 0)
    (OUT / (PREFIX + name + ".bin")).write_bytes(header + bytes(rgb) + bytes(alpha))
    return {"id": name, "src": PREFIX + name + ".bin", "width": w, "height": h}


# ---------- drawing primitives (on a supersampled "L" mask) ----------

def canvas(w, h):
    return Image.new("L", (w * SS, h * SS), 0)


def down(mask, w, h):
    return mask.resize((w, h), Image.LANCZOS)


def disc(d, cx, cy, r, fill=255):
    d.ellipse([(cx - r) * SS, (cy - r) * SS, (cx + r) * SS, (cy + r) * SS], fill=fill)


def cloud_shape(d, cx, cy, w, fill=255):
    """A cloud of width w whose flat base sits at cy."""
    h = w * 0.36
    d.rounded_rectangle([(cx - w / 2) * SS, (cy - h) * SS, (cx + w / 2) * SS, cy * SS], radius=h / 2 * SS, fill=fill)
    disc(d, cx - w * 0.17, cy - h * 0.95, w * 0.22, fill)
    disc(d, cx + w * 0.12, cy - h * 1.15, w * 0.28, fill)


def sun_shape(d, cx, cy, r, rays=True):
    disc(d, cx, cy, r)
    if rays:
        for i in range(8):
            a = i * math.pi / 4
            x0, y0 = cx + math.cos(a) * (r + 9), cy + math.sin(a) * (r + 9)
            x1, y1 = cx + math.cos(a) * (r + 20), cy + math.sin(a) * (r + 20)
            d.line([x0 * SS, y0 * SS, x1 * SS, y1 * SS], fill=255, width=int(6 * SS))
            disc(d, x0, y0, 3)
            disc(d, x1, y1, 3)


def moon_shape(mask, cx, cy, r):
    d = ImageDraw.Draw(mask)
    disc(d, cx, cy, r)
    disc(d, cx + r * 0.55, cy - r * 0.35, r * 0.85, 0)


def drops(d, w, h, slant=True):
    """Rain streaks on a tile that wraps vertically (h is the loop height)."""
    cols = [(10, 0), (34, 18), (58, 6), (82, 24), (106, 12)]
    for x, y in cols:
        for k in (0, h):
            y0 = y - k
            d.line([x * SS, y0 * SS, (x - 4) * SS, (y0 + 14) * SS], fill=255, width=int(4 * SS))
            disc(d, x, y0, 2)
            disc(d, x - 4, y0 + 14, 2)


def flakes(d, w, h):
    pts = [(12, 4), (38, 22), (62, 8), (86, 26), (108, 14)]
    for x, y in pts:
        for k in (0, h):
            yy = y - k
            for a in range(3):
                ang = a * math.pi / 3
                dx, dy = math.cos(ang) * 6, math.sin(ang) * 6
                d.line([(x - dx) * SS, (yy - dy) * SS, (x + dx) * SS, (yy + dy) * SS], fill=255, width=int(3 * SS))
            disc(d, x, yy, 2)


def bolt_shape(d, ox, oy, s=1.0):
    p = [(14, 0), (0, 26), (11, 26), (5, 46), (26, 16), (14, 16), (22, 0)]
    d.polygon([((ox + x * s) * SS, (oy + y * s) * SS) for x, y in p], fill=255)


def fog_shape(d, x, y, w):
    for i, (dx, ww) in enumerate([(0, w), (14, w - 28), (6, w - 12)]):
        yy = y + i * 12
        d.rounded_rectangle([(x + dx) * SS, yy * SS, (x + dx + ww) * SS, (yy + 6) * SS], radius=3 * SS, fill=255)


def crop_layer(mask_ss, w, h):
    m = down(mask_ss, w, h)
    box = m.getbbox() or (0, 0, 1, 1)
    return m.crop(box), box[0], box[1]


# ---------- hero layers ----------

def hero_layers(images, layout):
    def layer(name, draw_fn, w=SKY_W, h=SKY_H):
        m = canvas(w, h)
        draw_fn(m, ImageDraw.Draw(m))
        cropped, x, y = crop_layer(m, w, h)
        images.append(write_a8("sky_" + name, cropped))
        layout[name] = {"x": x, "y": y, "w": cropped.size[0], "h": cropped.size[1]}

    layer("sun", lambda m, d: sun_shape(d, 60, 60, 30))   # the glow behind it is a shadowed circle in the screen
    layer("moon", lambda m, d: moon_shape(m, 60, 60, 36))
    layer("cloud_back", lambda m, d: cloud_shape(d, 112, 84, 104))
    layer("cloud", lambda m, d: cloud_shape(d, 82, 128, 148))
    layer("bolt", lambda m, d: bolt_shape(d, 70, 112, 1.05))
    layer("fog", lambda m, d: fog_shape(d, 14, 134, 136))

    # rain / snow tiles: 120 x 40, drawn twice (y and y - 40) so the pattern wraps on offsetY
    for name, fn in (("rain", drops), ("snow", flakes)):
        m = canvas(120, 40)
        fn(ImageDraw.Draw(m), 120, 40)
        images.append(write_a8("sky_" + name, down(m, 120, 40)))
        layout[name] = {"w": 120, "h": 40}


# ---------- colour icons ----------

SUN, CLOUD, CLOUD_BACK, RAIN, SNOW, BOLT, FOG, MOON = (
    "#FDB813", "#F8FAFC", "#AFC0D6", "#7CC4FF", "#FFFFFF", "#FACC15", "#DCE3EC", "#E8EEF8")


def colour(mask, hexcol):
    r, g, b = (int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
    im = Image.new("RGBA", mask.size, (r, g, b, 0))
    im.putalpha(mask)
    return im


def compose(parts, w=SKY_W, h=SKY_H):
    """parts: list of (draw_fn(mask, draw), colour) painted in order on a supersampled canvas."""
    out = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    for fn, col in parts:
        m = canvas(w, h)
        fn(m, ImageDraw.Draw(m))
        out = Image.alpha_composite(out, colour(m, col))
    return out


def sun_at(cx, cy, r):
    return lambda m, d: sun_shape(d, cx, cy, r)


DAY_ICONS = {
    "clear": [(sun_at(88, 84, 36), SUN)],
    "partly": [(sun_at(122, 50, 28), SUN), (lambda m, d: cloud_shape(d, 78, 136, 140), CLOUD)],
    "cloudy": [(lambda m, d: cloud_shape(d, 112, 92, 110), CLOUD_BACK), (lambda m, d: cloud_shape(d, 80, 136, 148), CLOUD)],
    "fog": [(lambda m, d: cloud_shape(d, 88, 104, 140), CLOUD), (lambda m, d: fog_shape(d, 20, 116, 136), FOG)],
    "drizzle": [(lambda m, d: cloud_shape(d, 88, 108, 148), CLOUD),
                (lambda m, d: [d.line([x * SS, 122 * SS, (x - 5) * SS, 140 * SS], fill=255, width=7 * SS)
                               for x in (60, 92, 124)], RAIN)],
    "rain": [(lambda m, d: cloud_shape(d, 88, 104, 148), CLOUD),
             (lambda m, d: [d.line([x * SS, 116 * SS, (x - 8) * SS, 150 * SS], fill=255, width=8 * SS)
                            for x in (50, 78, 106, 134)], RAIN)],
    "snow": [(lambda m, d: cloud_shape(d, 88, 104, 148), CLOUD),
             (lambda m, d: [disc(d, x, y, 7) for x, y in ((56, 128), (88, 146), (120, 128))], SNOW)],
    "thunder": [(lambda m, d: cloud_shape(d, 88, 104, 148), CLOUD_BACK), (lambda m, d: bolt_shape(d, 72, 100, 1.6), BOLT)],
}


def day_icons(images):
    for name, parts in DAY_ICONS.items():
        im = compose(parts).resize((44, 42), Image.LANCZOS)
        images.append(write_rgb565("day_" + name, im, CARD))


# ---------- tile icons (A8, 28 px) ----------

def tile_icons(images):
    S = 28

    def icon(name, fn):
        m = canvas(S, S)
        fn(m, ImageDraw.Draw(m))
        images.append(write_a8("ic_" + name, down(m, S, S)))

    def thermo(m, d):
        d.rounded_rectangle([11 * SS, 2 * SS, 17 * SS, 19 * SS], radius=3 * SS, fill=255)
        disc(d, 14, 21, 6)

    def droplet(m, d):
        d.polygon([(14 * SS, 2 * SS), (6 * SS, 16 * SS), (22 * SS, 16 * SS)], fill=255)
        disc(d, 14, 17, 8)

    def wind(m, d):
        for y, w in ((8, 20), (14, 24), (20, 16)):
            d.rounded_rectangle([2 * SS, (y - 1.5) * SS, (2 + w) * SS, (y + 1.5) * SS], radius=1.5 * SS, fill=255)

    def uv(m, d):
        sun_shape_small(d, 14, 14)

    def sun_shape_small(d, cx, cy):
        disc(d, cx, cy, 6)
        for i in range(8):
            a = i * math.pi / 4
            d.line([(cx + math.cos(a) * 9) * SS, (cy + math.sin(a) * 9) * SS,
                    (cx + math.cos(a) * 12.5) * SS, (cy + math.sin(a) * 12.5) * SS], fill=255, width=int(2.5 * SS))

    def gauge(m, d):
        d.arc([2 * SS, 4 * SS, 26 * SS, 28 * SS], 180, 360, fill=255, width=4 * SS)
        d.line([14 * SS, 16 * SS, 21 * SS, 9 * SS], fill=255, width=3 * SS)
        disc(d, 14, 16, 3)

    def sunrise(m, d):
        d.pieslice([5 * SS, 9 * SS, 23 * SS, 27 * SS], 180, 360, fill=255)
        d.rounded_rectangle([1 * SS, 19 * SS, 27 * SS, 22 * SS], radius=1.5 * SS, fill=255)
        d.polygon([(14 * SS, 0), (9 * SS, 6 * SS), (19 * SS, 6 * SS)], fill=255)

    for name, fn in (("thermo", thermo), ("droplet", droplet), ("wind", wind), ("uv", uv), ("gauge", gauge),
                     ("sunrise", sunrise)):
        icon(name, fn)


def launcher(images):
    S = 92
    bg = Image.new("RGBA", (S * SS, S * SS), (0, 0, 0, 0))
    grad = Image.new("RGBA", (1, 2))
    grad.putpixel((0, 0), (56, 152, 255, 255))
    grad.putpixel((0, 1), (37, 70, 200, 255))
    grad = grad.resize((S * SS, S * SS), Image.BILINEAR)
    m = Image.new("L", (S * SS, S * SS), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, S * SS - 1, S * SS - 1], radius=22 * SS, fill=255)
    bg.paste(grad, (0, 0), m)
    art = compose(DAY_ICONS["partly"]).resize((S * SS * 78 // 100, int(S * SS * 78 / 100 * SKY_H / SKY_W)), Image.LANCZOS)
    bg.alpha_composite(art, ((S * SS - art.size[0]) // 2, (S * SS - art.size[1]) // 2 + 2 * SS))
    images.append(write_rgb565a8("launcher_icon", bg.resize((S, S), Image.LANCZOS)))


def index(path, images):
    (OUT / path).write_text(json.dumps({"type": "imageSet", "images": images}, indent=2) + "\n")


def main():
    global SCALE, PREFIX
    OUT.mkdir(parents=True, exist_ok=True)
    for old in list(OUT.glob("*.bin")) + list(OUT.glob("*.png")) + list(OUT.glob("*.json")):
        old.unlink()
    icon = []
    launcher(icon)
    index("launcher.json", icon)
    layouts, total = {}, 0
    for name, scale, prefix in (("full", 1.0, ""), ("small", SMALL_SCALE, "s_")):
        SCALE, PREFIX = scale, prefix
        images, layout = [], {}
        hero_layers(images, layout)
        day_icons(images)
        if scale == 1.0:
            tile_icons(images)
            tiles = [i for i in images if i["id"].startswith("ic_")]
        else:   # 28 px tile icons are shared by every layout
            images += tiles
        if scale != 1.0:   # layer offsets and sizes in the small set
            layout = {k: {kk: round(vv * scale) for kk, vv in v.items()} for k, v in layout.items()}
            for img in images:
                key = img["id"][4:] if img["id"].startswith("sky_") else None
                if key in layout:
                    layout[key]["w"], layout[key]["h"] = img["width"], img["height"]
        index(name + ".json", images)
        layouts[name] = layout
        total += sum((OUT / i["src"]).stat().st_size for i in images)
    (Path(__file__).resolve().parent / "sky_layout.json").write_text(json.dumps(layouts, indent=2) + "\n")
    total += (OUT / icon[0]["src"]).stat().st_size
    print("wrote %d image files, %d KB" % (len(list(OUT.glob("*.bin"))), total // 1024))


if __name__ == "__main__":
    main()
