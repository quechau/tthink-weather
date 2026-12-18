#!/usr/bin/env python3
"""Generate the tthink-weather screens (Brookesia JSON UI), one per layout, and the JS path / geometry tables.

Writes src/res/screens/main_<layout>.json, src/res/constants/<layout>.json, src/res/root.json and src/app/ui_paths.js.
Run tools/gen_icons.py first (it writes tools/sky_layout.json, the positions of the hero sky layers).
Run from the app root: python3 tools/gen_screen.py

Layouts (root.json picks one at app start from the screen size, see VARIANTS):
  L  1024 x 600 and larger: header | hero card with the animated sky | six metric tiles in a 3 x 2 grid
     | 24 h line chart with rain bars | 7-day columns. Wider screens show it centred.
  M  800 x 480 up to L: the L layout scaled by 0.78, with the small image set.
  S  smaller than M (480 x 480 class): one column that scrolls: header, hero, tiles in 3 x 2, chart, 7 days.
Every layout has the same node ids and tree, so ui_paths.js has one path table; the geometry the app needs at run
time (chart and bar positions, sky layer positions) is in LAYOUTS, chosen by the constant tthink.layout.
Text, colours, image sources and positions that change at run time are bindings, so the app updates the whole
screen with one SystemGui.SetBindings call.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKY_ALL = json.loads((ROOT / "tools/sky_layout.json").read_text())

# palette
BG = "#0B1222"
CARD, CARD_BORDER = "#141C34", "#243052"
TEXT, SOFT, MUTED = "#F1F5F9", "#CBD5E1", "#8B9BB8"
ACCENT, WARM, RAIN = "#3B82F6", "#FBBF24", "#38BDF8"
ON_HERO = "#E0E7FF"
FOREVER = 1000000          # animation repeat count used as "forever"

CITIES = [("Ho Chi Minh City", "Vietnam"), ("Hanoi", "Vietnam"), ("Da Nang", "Vietnam"), ("Singapore", "Singapore"),
          ("Bangkok", "Thailand"), ("Sydney", "Australia"), ("Melbourne", "Australia"), ("Tokyo", "Japan"),
          ("Shanghai", "China"), ("London", "United Kingdom"), ("Berlin", "Germany"), ("New York", "United States")]
TILES = [("feels", "Feels like", "thermo", "#FB923C"), ("humidity", "Humidity", "droplet", RAIN),
         ("wind", "Wind", "wind", "#99F6E4"), ("uv", "UV index", "uv", "#FACC15"),
         ("pressure", "Pressure", "gauge", "#C4B5FD"), ("sun", "Sunrise", "sunrise", "#FDBA74")]
HOURS, DAYS = 12, 7
GLOW = 64                  # sun glow circle, design units
SMALL_SCALE = 0.78         # must match SMALL_SCALE in tools/gen_icons.py


def scale_box(box, s):
    return tuple(round(v * s) for v in box)


# Page-level boxes in screen pixels (x, y, w, h); everything inside a card is in design units scaled by "s".
LARGE = {
    "name": "L", "w": 1024, "s": 1.0, "images": "full",
    "header": {"city": (24, 12), "date": (26, 54), "pill": (-176, 22), "clock": (-24, 6), "clock_size": 44},
    "hero": (24, 88, 420, 296),
    "tiles": {"x": 456, "y": 88, "cols": 3, "w": 174, "h": 142, "dx": 186, "dy": 154},
    "chart": (24, 398, 560, 190), "days": (596, 398, 404, 190),
    "picker": {"title": (40, 40), "hint": (42, 84), "grid": (40, 130), "cols": 4, "cell": (224, 84),
               "pitch": (240, 100), "close": (40, 470, 200, 52), "sub": True},
}


def scaled_layout(base, name, s, width):
    h = base["header"]
    t = base["tiles"]
    p = base["picker"]
    return {
        "name": name, "w": width, "s": s, "images": "small",
        "header": {"city": scale_box(h["city"], s), "date": scale_box(h["date"], s), "pill": scale_box(h["pill"], s),
                   "clock": scale_box(h["clock"], s), "clock_size": round(h["clock_size"] * s)},
        "hero": scale_box(base["hero"], s),
        "tiles": dict({k: round(v * s) for k, v in t.items() if k != "cols"}, cols=t["cols"]),
        "chart": scale_box(base["chart"], s), "days": scale_box(base["days"], s),
        "picker": {"title": scale_box(p["title"], s), "hint": scale_box(p["hint"], s), "grid": scale_box(p["grid"], s),
                   "cols": p["cols"], "cell": scale_box(p["cell"], s), "pitch": scale_box(p["pitch"], s),
                   "close": scale_box(p["close"], s), "sub": True},
    }


MEDIUM = scaled_layout(LARGE, "M", SMALL_SCALE, 800)

SMALL = {   # 480 px wide, one scrolling column
    "name": "S", "w": 480, "s": SMALL_SCALE, "images": "small",
    "header": {"city": (16, 8), "date": (17, 44), "pill": (-16, 48), "clock": (-16, 2), "clock_size": 34},
    "hero": (16, 82, 448, 231),
    "tiles": {"x": 16, "y": 325, "cols": 3, "w": 144, "h": 111, "dx": 152, "dy": 119},
    "chart": (16, 567, 448, 148), "days": (16, 727, 448, 148),
    "picker": {"title": (16, 12), "hint": (17, 46), "grid": (16, 76), "cols": 2, "cell": (220, 50),
               "pitch": (228, 56), "close": (16, 420, 160, 44), "sub": True},
}

LAYOUTS = [LARGE, MEDIUM, SMALL]
# Ranges in dp, matching each layout's minimum size; the app checks the same ranges when the constant is missing.
# The expression parser has no parentheses; && binds tighter than ||, so the ranges are written out in full.
W_, H_ = "${env.widthDp}", "${env.heightDp}"
MID = "%s >= 780dp && %s >= 460dp" % (W_, H_)
VARIANTS = {
    "L": "${expr(%s >= 1000dp && %s >= 560dp)}" % (W_, H_),
    "M": "${expr(%s && %s < 1000dp || %s && %s < 560dp)}" % (MID, W_, MID, H_),
    "S": "${expr(%s < 780dp || %s < 460dp)}" % (W_, H_),
}

paths = {}
L = LARGE        # the layout being generated (set by build())


def u(v):
    """Design units -> pixels for the current layout."""
    return round(v * L["s"])


def sp(v):
    return "%dsp" % max(9, round(v * L["s"]))


# ---------- node helpers ----------

def dim(v):
    return v if isinstance(v, str) else "%ddp" % v


def at(x, y, w="wrap", h="wrap"):
    return {"mode": "absolute", "x": dim(x), "y": dim(y), "width": dim(w), "height": dim(h)}


def pinned(align, x, y, w="wrap", h="wrap"):
    return {"mode": "relative", "align": align, "x": dim(x), "y": dim(y), "width": dim(w), "height": dim(h)}


def label(node_id, text, size, color=TEXT, placement=None, bind=None, center=False):
    """size is in design units; it is scaled with the layout."""
    node = {"type": "label", "id": node_id, "style": {"textColor": color, "fontSize": sp(size)},
            "labelProps": {"text": text}, "placement": placement or at(0, 0),
            "commonProps": {"clickable": False}}
    if center:
        node["style"]["textAlign"] = "center"
    if bind:
        node["bindings"] = bind
    return node


def box(node_id, placement, children=(), style=None, bind=None, anims=None):
    node = {"type": "container", "id": node_id, "placement": placement, "children": list(children),
            "commonProps": {"scrollable": False, "clickable": False}, "style": {"padding": "0dp"}}
    if style:
        node["style"].update(style)
    if bind:
        node["bindings"] = bind
    if anims:
        node["animations"] = anims
    return node


def image(node_id, src, placement, style=None, bind=None, anims=None, props=None):
    node = {"type": "image", "id": node_id, "imageProps": dict({"src": "${image.%s}" % src}, **(props or {})),
            "placement": placement, "commonProps": {"clickable": False}}
    if style:
        node["style"] = style
    if bind:
        node["bindings"] = bind
    if anims:
        node["animations"] = anims
    return node


def tinted(colour, opacity=255):
    style = {"imageRecolor": colour, "imageRecolorOpacity": 255}
    if opacity != 255:
        style["imageOpacity"] = opacity
    return style


def radius(v):
    return "%ddp" % u(v)


def anim(anim_id, prop, frm, to, duration, easing="easeOut", delay=0, trigger="mount", loop=False):
    a = {"id": anim_id, "trigger": trigger, "property": prop, "from": frm, "to": to, "duration": duration,
         "easing": easing}
    if delay:
        a["delay"] = delay
    if loop:
        a["repeat"] = FOREVER
        if loop == "pingpong":
            a["playback"] = True
    return a


def slide_in(node_id, y, delay):
    return [anim(node_id + "_in", "y", y + u(26), y, 460, "easeOut", delay)]


def button(node_id, text, action, placement, size=18, style=None, bind=None, sub=None, text_color=TEXT):
    children = [label(node_id + "_label", text, size, text_color, pinned("center", 0, -u(9) if sub else 0))]
    if sub:
        children.append(label(node_id + "_sub", sub, 13, "#A9B7CF", pinned("center", 0, u(14))))
    node = {"type": "button", "id": node_id, "placement": placement, "children": children,
            "commonProps": {"clickable": True, "scrollable": False},
            "style": dict({"radius": radius(18), "padding": "0dp"}, **(style or {})),
            "animations": [anim("press_down", "scale", 256, 238, 90, "easeOut", trigger="manual"),
                           anim("press_up", "scale", 238, 256, 220, "overshoot", trigger="manual")],
            "events": [{"type": "clicked", "action": action},
                       {"type": "pressed", "effects": [{"type": "startAnimation", "target": "self",
                                                        "animationId": "press_down"}]},
                       {"type": "released", "effects": [{"type": "startAnimation", "target": "self",
                                                         "animationId": "press_up"}]}]}
    if bind:
        node["bindings"] = bind
    return node


def card(node_id, x, y, w, h, children, delay):
    return box(node_id, at(x, y, w, h), children,
               {"bgColor": CARD, "radius": radius(20), "borderColor": CARD_BORDER, "borderWidth": 1},
               anims=slide_in(node_id, y, delay))


# ---------- sections ----------

def header():
    h = L["header"]
    pill_w, pill_h = u(132), u(32)
    pill = box("pill", pinned("topRight", h["pill"][0], h["pill"][1], pill_w, pill_h), [
        box("pill_dot", at(u(14), (pill_h - u(10)) // 2, u(10), u(10)), style={"bgColor": WARM, "radius": radius(5)},
            bind={"style.bgColor": "color"},
            anims=[anim("pulse", "opacity", 255, 60, 900, "easeInOut", loop="pingpong")]),
        label("pill_text", "Loading", 15, SOFT, at(u(32), u(6)), {"labelProps.text": "text"}),
    ], {"bgColor": "#1A2443", "radius": radius(16), "borderColor": CARD_BORDER, "borderWidth": 1})
    clock = label("clock", "--:--", 44, TEXT, pinned("topRight", h["clock"][0], h["clock"][1]),
                  {"labelProps.text": "text"})
    clock["style"]["fontSize"] = "%dsp" % h["clock_size"]
    return [
        label("city", "--", 30, TEXT, at(*h["city"]), {"labelProps.text": "text"}),
        label("date", "--", 16, MUTED, at(*h["date"]), {"labelProps.text": "text"}),
        pill,
        clock,
    ]


def sky_geometry():
    """Sky box size and the sun / glow / moon positions for the current image set (JS moves those three)."""
    sky = SKY_ALL[L["images"]]
    sun, moon = sky["sun"], sky["moon"]
    glow = u(GLOW)
    # alone: centred in the box; behind: up and to the right, so the cloud covers the lower left part
    box_w, box_h = u(180), u(176)

    def centred(lay, dx=0, dy=0):
        return [round((box_w - lay["w"]) / 2) + dx, round((box_h - lay["h"]) / 2) + dy]

    def around_sun(pos):   # the glow circle shares the sun's centre
        return [pos[0] + (sun["w"] - glow) // 2, pos[1] + (sun["h"] - glow) // 2]
    alone, behind = centred(sun, 0, -u(6)), centred(sun, u(24), -u(30))
    return {
        "box": [box_w, box_h],
        "alone": {"sun": alone, "glow": around_sun(alone), "moon": centred(moon, 0, -u(6))},
        "behind": {"sun": behind, "glow": around_sun(behind), "moon": centred(moon, u(26), -u(36))},
    }


def sky(hero_w):
    lay_all = SKY_ALL[L["images"]]
    geo = sky_geometry()

    def layer(name, colour, opacity=255, anims=None, extra_bind=None):
        lay = lay_all[name]
        bind = {"commonProps.hidden": "hidden"}
        bind.update(extra_bind or {})
        pos = geo["alone"].get(name, [lay.get("x", 0), lay.get("y", 0)])
        node = image("sky_" + name, "sky_" + name, at(pos[0], pos[1]), tinted(colour, opacity), bind, anims)
        node["commonProps"]["hidden"] = True
        return node

    # Glow: a soft-shadowed circle, not an image. A glow image cannot turn with the sun (LVGL rotates the half-transparent
    # pixels of an A8 image into a dark ring) and a separate one costs ~30 KB of LittleFS blocks.
    gs = u(GLOW)
    gp = geo["alone"]["glow"]
    glow = box("sky_glow", at(gp[0], gp[1], gs, gs),
               style={"bgColor": "#FDE68A", "radius": "%ddp" % (gs // 2), "shadowColor": "#FDE68A",
                      "shadowWidth": u(56), "opacity": 150},
               bind={"commonProps.hidden": "hidden", "placement.x": "x", "placement.y": "y"},
               anims=[anim("breathe", "opacity", 150, 60, 2200, "easeInOut", loop="pingpong")])
    glow["commonProps"]["hidden"] = True
    sun = layer("sun", "#FDB813", anims=[anim("spin", "angle", 0, 360, 30000, "linear", loop=True)],
                extra_bind={"placement.x": "x", "placement.y": "y"})
    sun["commonProps"].update({"pivotX": "50%", "pivotY": "50%"})
    moon = layer("moon", "#E8EEF8", anims=[anim("rock", "angle", -8, 8, 3200, "easeInOut", loop="pingpong")],
                 extra_bind={"placement.x": "x", "placement.y": "y"})
    moon["commonProps"].update({"pivotX": "50%", "pivotY": "50%"})
    cb, cf, fog = lay_all["cloud_back"], lay_all["cloud"], lay_all["fog"]
    tile = lay_all["rain"]
    rain = image("sky_rain", "sky_rain", at(u(26), u(124), tile["w"], tile["h"]), tinted("#9CD3FF"),
                 {"commonProps.hidden": "hidden"}, [anim("fall", "offsetY", 0, tile["h"], 520, "linear", loop=True)])
    snow = image("sky_snow", "sky_snow", at(u(26), u(124), tile["w"], tile["h"]), tinted("#FFFFFF"),
                 {"commonProps.hidden": "hidden"}, [anim("fall", "offsetY", 0, tile["h"], 2600, "linear", loop=True)])
    for node in (rain, snow):
        node["commonProps"]["hidden"] = True
    layers = [
        glow, sun, moon,
        layer("cloud_back", "#AFC0D6", anims=[anim("drift", "x", cb["x"], cb["x"] + u(10), 4200, "easeInOut",
                                                    loop="pingpong")]),
        rain, snow,
        layer("cloud", "#F8FAFC", anims=[anim("drift", "x", cf["x"], cf["x"] - u(8), 5200, "easeInOut",
                                              loop="pingpong")],
              extra_bind={"style.imageRecolor": "tint"}),
        layer("bolt", "#FACC15", anims=[anim("flash", "opacity", 255, 30, 700, "easeIn", loop="pingpong")]),
        layer("fog", "#DCE3EC", anims=[anim("drift", "x", fog["x"], fog["x"] + u(8), 3000, "easeInOut",
                                            loop="pingpong")]),
    ]
    bw, bh = geo["box"]
    return box("sky", at(hero_w - u(188), u(10), bw, bh), layers,
               anims=[anim("bob", "y", u(6), u(18), 2600, "easeInOut", loop="pingpong")])


def hero():
    x, y, w, h = L["hero"]
    node = box("hero", at(x, y, w, h), [
        sky(w),
        label("temp", "--", 88, TEXT, at(u(22), u(8)), {"labelProps.text": "text"}),
        label("cond", "--", 26, TEXT, at(u(26), u(124)), {"labelProps.text": "text"}),
        label("hilo", "H --   L --", 18, ON_HERO, at(u(26), u(162)), {"labelProps.text": "text"}),
        label("rain_today", "Rain today --", 15, ON_HERO, at(u(26), u(192)), {"labelProps.text": "text"}),
        button("location_btn", "Change location", "weather.picker.open", at(u(24), u(228), u(200), u(46)), 17,
               {"bgColor": "#FFFFFF", "radius": radius(23)}, text_color="#1E3A8A"),
        label("updated", "Updated --", 13, ON_HERO, pinned("bottomRight", -u(20), -u(18)), {"labelProps.text": "text"}),
    ], {"bgColor": "#1E3A8A", "bgGradientColor": "#334155", "bgGradientDirection": "vertical", "radius": radius(24)},
        {"style.bgColor": "bg", "style.bgGradientColor": "bg2"}, slide_in("hero", y, 0))
    return node


def tiles():
    t = L["tiles"]
    nodes = []
    for i, (key, title, icon, accent) in enumerate(TILES):
        x, y = t["x"] + (i % t["cols"]) * t["dx"], t["y"] + (i // t["cols"]) * t["dy"]
        children = [
            image("t_%s_icon" % key, "ic_" + icon, at(u(16), u(16)), tinted(accent)),   # 28 px in every layout
            label("t_%s_title" % key, title, 15, MUTED, at(u(16) + 28 + u(8), u(16) + 14 - u(10))),
            label("t_%s_value" % key, "--", 30, TEXT, at(u(16), u(52)), {"labelProps.text": "text"}),
        ]
        if key == "humidity":
            children.append({"type": "progressBar", "id": "t_humidity_bar", "rangeProps": {"value": 0, "min": 0, "max": 100},
                             "style": {"bgColor": "#24304F", "radius": radius(4)},
                             "partStyles": {"indicator": {"bgColor": RAIN, "bgGradientColor": "#6366F1",
                                                          "bgGradientDirection": "horizontal", "radius": radius(4)}},
                             "placement": at(u(16), u(108), t["w"] - 2 * u(16), u(8)),
                             "bindings": {"rangeProps.value": "value"}, "commonProps": {"clickable": False}})
        else:
            children.append(label("t_%s_sub" % key, "--", 14, MUTED, at(u(16), u(102)),
                                  {"labelProps.text": "text", "style.textColor": "color"}))
        nodes.append(card("t_" + key, x, y, t["w"], t["h"], children, 80 + 60 * i))
    return nodes


def chart_geometry():
    x, y, w, h = L["chart"]
    left, right = u(20), w - u(20)
    step = (right - left) / HOURS
    return {"left": left, "right": right, "step": step, "w": w, "h": h,
            "top": u(66), "span": u(44), "label_dy": u(30), "label_rise": u(14), "label_default": u(88),
            "bar_scale": round(0.3 * L["s"], 3), "bar_bottom": u(40), "dot": u(7)}


def chart():
    x, y, w, h = L["chart"]
    g = chart_geometry()
    kids = [label("chart_title", "Next 24 hours", 16, SOFT, at(u(20), u(14))),
            box("lg_t", at(w - u(242), u(21), u(10), u(10)), style={"bgColor": WARM, "radius": radius(5)}),
            label("lg_t_text", "Temperature", 14, MUTED, at(w - u(226), u(16))),
            box("lg_r", at(w - u(126), u(21), u(10), u(10)), style={"bgColor": RAIN, "radius": radius(5)}),
            label("lg_r_text", "Rain chance", 14, MUTED, at(w - u(110), u(16)))]
    for i in range(HOURS):
        px = round(g["left"] + g["step"] * (i + 0.5))
        kids.append(box("rb%d" % i, pinned("bottomLeft", px - u(7), -g["bar_bottom"], u(14), 2),
                        style={"bgColor": RAIN, "radius": radius(3)}, bind={"placement.height": "h"}))
    kids.append({"type": "line", "id": "line", "placement": at(0, 0, w, h),
                 "lineProps": {"points": []}, "bindings": {"lineProps.points": "points"},
                 "style": {"lineColor": WARM, "lineWidth": max(3, u(4))}, "commonProps": {"clickable": False}})
    lw = max(u(44), round(g["step"]) + 4)
    for i in range(HOURS):
        px = round(g["left"] + g["step"] * (i + 0.5))
        kids.append(label("ht%d" % i, "--", 15, TEXT, at(px - lw // 2, u(70), lw),
                          {"labelProps.text": "text", "placement.y": "y"}, center=True))
        kids.append(label("hm%d" % i, "--", 13, MUTED, at(px - lw // 2, h - u(32), lw), {"labelProps.text": "text"},
                          center=True))
    d = 2 * g["dot"]
    kids.append(box("now_dot", at(0, 0, d, d), style={"bgColor": WARM, "radius": "%ddp" % g["dot"],
                                                      "borderColor": CARD, "borderWidth": 3},
                    bind={"placement.x": "x", "placement.y": "y", "commonProps.hidden": "hidden"},
                    anims=[anim("pulse", "opacity", 255, 90, 800, "easeInOut", loop="pingpong")]))
    kids[-1]["commonProps"]["hidden"] = True
    return card("chart", x, y, w, h, kids, 420)


def days_geometry():
    x, y, w, h = L["days"]
    pitch = (w - 2 * u(12)) / DAYS
    return {"pitch": pitch, "col_w": int(pitch) - 1, "col_y": u(40), "col_from": u(70), "track": u(34)}


def days():
    x, y, w, h = L["days"]
    g = days_geometry()
    cw = g["col_w"]
    k = 1 if L["images"] == "full" else SMALL_SCALE
    iw, ih = round(44 * k), round(42 * k)   # day icons are 44 x 42 in the full image set
    cols = []
    for i in range(DAYS):
        # today: an outline, not a fill, because the day icons are opaque on the card colour
        style = {"borderColor": "#33426B", "borderWidth": 1, "radius": radius(14)} if i == 0 else None
        cols.append(box("c%d" % i, at(u(12) + round(i * g["pitch"]), g["col_y"], cw, h - g["col_y"] - u(4)), [
            label("c%d_name" % i, "--", 14, SOFT, at(0, u(4), cw), {"labelProps.text": "text"}, center=True),
            image("c%d_icon" % i, "day_cloudy", at((cw - iw) // 2, u(22), iw, ih), bind={"commonProps.hidden": "hidden"}),
            label("c%d_hi" % i, "--", 16, TEXT, at(0, u(64), cw), {"labelProps.text": "text"}, center=True),
            box("c%d_track" % i, at((cw - u(6)) // 2, u(88), u(6), g["track"]), [
                box("c%d_fill" % i, at(0, 0, u(6), 0), style={"bgColor": WARM, "bgGradientColor": RAIN,
                                                              "bgGradientDirection": "vertical", "radius": radius(3)},
                    bind={"placement.y": "y", "placement.height": "h"})],
                {"bgColor": "#24304F", "radius": radius(3)}),
            label("c%d_lo" % i, "--", 14, MUTED, at(0, u(124), cw), {"labelProps.text": "text"}, center=True),
        ], style))
    for col in cols:   # icons stay hidden until a forecast arrives
        col["children"][1]["commonProps"]["hidden"] = True
    title = [label("days_title", "7-day forecast", 16, SOFT, at(u(20), u(14))),
             # Open-Meteo asks for attribution next to its data
             label("source", "Open-Meteo.com", 12, MUTED, pinned("topRight", -u(20), u(17)))]
    return card("days", x, y, w, h, title + cols, 480)


def picker():
    p = L["picker"]
    gx, gy = p["grid"]
    cw, ch = p["cell"]
    dx, dy = p["pitch"]
    cols = p["cols"]
    rows = (len(CITIES) + cols - 1) // cols
    buttons = []
    for i, (name, country) in enumerate(CITIES):
        buttons.append(button("city%d" % i, name, "weather.city.%d" % i,
                              at((i % cols) * dx, (i // cols) * dy, cw, ch), 20,
                              {"bgColor": "#1A2443", "borderColor": CARD_BORDER, "borderWidth": 1},
                              {"style.bgColor": "bg", "style.borderColor": "border"},
                              sub=country if p["sub"] else None))
    cx, cy, bw, bh = p["close"]
    panel = box("picker_panel", pinned("topMid", 0, 0, L["w"], "match"), [
        label("picker_title", "Choose location", 30, TEXT, at(*p["title"])),
        label("picker_hint", "Forecast from Open-Meteo for the chosen city", 16, MUTED, at(*p["hint"])),
        box("cities", at(gx, gy, (cols - 1) * dx + cw, (rows - 1) * dy + ch), buttons,
            anims=[anim("in", "y", gy + u(60), gy, 320, "easeOut", trigger="show")]),
        button("picker_close", "Close", "weather.picker.close", at(cx, cy, bw, bh), 18,
               {"bgColor": ACCENT, "radius": "%ddp" % (bh // 2)}),
    ])
    node = box("picker", at(0, 0, "match", "match"), [panel], {"bgColor": BG}, {"commonProps.hidden": "hidden"})
    node["commonProps"]["hidden"] = True
    node["commonProps"]["clickable"] = True    # swallow taps so the page under the overlay never sees them
    return node


def collect(node, prefix, out):
    path = prefix + "/" + node["id"]
    if node["id"] in out and node.get("bindings"):
        raise SystemExit("duplicate bound id " + node["id"])
    if node.get("bindings") or node.get("animations") or node["type"] in ("container", "button"):
        out.setdefault(node["id"], path)
    for child in node.get("children", []):
        collect(child, path, out)


def build(layout):
    global L
    L = layout
    # The content column has the layout's width and is centred, so a wider screen shows it in the middle.
    content = box("content", pinned("topMid", 0, 0, L["w"], "wrap"),
                  header() + [hero()] + tiles() + [chart(), days()])
    page = box("page", at(0, 0, "match", "match"), [content])
    page["commonProps"].update({"scrollable": True, "clickable": True})   # a non-clickable page never gets the drag
    screen = {"type": "viewScreen", "id": "main", "commonProps": {"scrollable": False},
              "style": {"bgColor": BG},
              "children": [page, picker()]}
    out = {}
    for child in screen["children"]:
        collect(child, "/main", out)
    geometry = {"chart": chart_geometry(), "days": days_geometry(), "sky": sky_geometry(), "s": L["s"]}
    return screen, out, geometry


def strip_defaults(node):
    """Drop fields equal to the parser defaults (absolute placement, wrap size, 0 offset, not scrollable)."""
    pl = node.get("placement")
    if pl:
        if pl.get("mode") == "absolute":
            del pl["mode"]
        for k in ("width", "height"):
            if pl.get(k) == "wrap":
                del pl[k]
        for k in ("x", "y"):
            if pl.get(k) == "0dp":
                del pl[k]
    cp = node.get("commonProps")
    if cp is not None and cp.get("scrollable") is False:
        del cp["scrollable"]
        if not cp:
            del node["commonProps"]
    for child in node.get("children", []):
        strip_defaults(child)
    return node


def merge(trees):
    """One tree for every layout: a value that differs between layouts becomes ${constant.g.<key>}.

    Returns the merged tree and, per layout, the constants it needs. The layouts must have the same shape."""
    consts = [dict() for _ in trees]
    seen = {}

    def ref(values):
        key = seen.setdefault(tuple(json.dumps(v) for v in values), "k%x" % len(seen))
        for c, v in zip(consts, values):
            c[key] = v
        return "${constant.g.%s}" % key

    def walk(values, where):
        first = values[0]
        if isinstance(first, dict):
            keys = list(first)
            if any(list(v) != keys for v in values):
                raise SystemExit("layouts differ in keys at " + where)
            return {k: walk([v[k] for v in values], where + "." + k) for k in keys}
        if isinstance(first, list):
            if any(len(v) != len(first) for v in values):
                raise SystemExit("layouts differ in list length at " + where)
            return [walk([v[i] for v in values], "%s[%d]" % (where, i)) for i in range(len(first))]
        if all(v == first for v in values):
            return first
        return ref(values)

    return walk(trees, "main"), consts


def write_json(rel, data, compact=False):
    path = ROOT / "src/res" / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, separators=(",", ":"), ensure_ascii=False) if compact else json.dumps(data, indent=2)
    path.write_text(text + "\n")


if __name__ == "__main__":
    for old in list((ROOT / "src/res/screens").glob("*.json")) + list((ROOT / "src/res/constants").glob("*.json")):
        old.unlink()
    geometry_by_layout, path_table, trees = {}, None, []
    for layout in LAYOUTS:
        screen, layout_paths, geometry = build(layout)
        if path_table is not None and layout_paths != path_table:
            raise SystemExit("layout %s has a different node tree" % layout["name"])
        path_table = layout_paths
        geometry_by_layout[layout["name"]] = geometry
        trees.append(screen)
    screen, consts = merge(trees)
    strip_defaults(screen)   # after the merge: a field that is a default in one layout only stays
    # compact: the board parses this file at every app start and LittleFS refused a 196 KB indented copy
    write_json("screens/main.json", screen, compact=True)
    for layout, c in zip(LAYOUTS, consts):
        write_json("constants/%s.json" % layout["name"],
                   {"type": "constant", "data": {"tthink": {"layout": layout["name"]}, "g": c}}, compact=True)
    root = {
        "version": "0.1.0",
        "assets": ["images/launcher.json", "flows/main.json", "screens/main.json"],
        "variants": [{"when": VARIANTS[lay["name"]],
                      "assets": ["constants/%s.json" % lay["name"], "images/%s.json" % lay["images"]]}
                     for lay in LAYOUTS],
    }
    write_json("root.json", root)
    js = ("// Generated by tools/gen_screen.py: node id -> runtime path, and per-layout geometry. Do not edit.\n"
          "export var PATHS = %s;\nexport var LAYOUTS = %s;\n" % (json.dumps(path_table, indent=2, sort_keys=True),
                                                                json.dumps(geometry_by_layout, indent=2)))
    (ROOT / "src/app/ui_paths.js").write_text(js)
    size = lambda rel: (ROOT / "src/res" / rel).stat().st_size // 1024
    print("wrote screen %d KB + constants %s, %d values per layout, %d paths" % (
        size("screens/main.json"), ", ".join("%s %d KB" % (l["name"], size("constants/%s.json" % l["name"]))
                                              for l in LAYOUTS), len(consts[0]), len(path_table)))
