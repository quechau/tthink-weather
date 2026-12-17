#!/usr/bin/env python3
"""Generate the Weather Station screen (Brookesia JSON UI) and the JS path table.

Writes src/res/screens/main.json and src/app/ui_paths.js. Run tools/gen_icons.py first (it writes
tools/sky_layout.json, the positions of the hero sky layers). Run from the app root: python3 tools/gen_screen.py

Layout (1024 x 600, every node absolutely placed so mount animations can slide it):
  header (city, date, live pill, clock) | hero card with the animated sky, temperature, condition, location button
  | six metric tiles | 24 h line chart with rain bars | 7-day columns with temperature range bars.
  Below the fold (scroll): indoor air card (SEN66) and the six wireless sensor slots, both "--" without hardware.
Text, colours, image sources and positions that change at run time are bindings, so the app updates the whole
screen with one SystemGui.SetBindings call.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKY = json.loads((ROOT / "tools/sky_layout.json").read_text())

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
AIR = [("pm25", "PM2.5", "ug/m³"), ("pm10", "PM10", "ug/m³"), ("co2", "CO2", "ppm"), ("voc", "VOC", "index"),
       ("nox", "NOx", "index"), ("itemp", "Temp", "°C"), ("ihum", "Humidity", "%")]
HOURS, DAYS, SLOTS = 12, 7, 6
CHART = {"x": 24, "y": 398, "w": 560, "h": 190, "left": 20, "right": 540}
paths = {}


# ---------- node helpers ----------

def at(x, y, w="wrap", h="wrap"):
    def dim(v):
        return v if isinstance(v, str) else "%ddp" % v
    return {"mode": "absolute", "x": dim(x), "y": dim(y), "width": dim(w), "height": dim(h)}


def pinned(align, x, y, w="wrap", h="wrap"):
    def dim(v):
        return v if isinstance(v, str) else "%ddp" % v
    return {"mode": "relative", "align": align, "x": dim(x), "y": dim(y), "width": dim(w), "height": dim(h)}


def label(node_id, text, size, color=TEXT, placement=None, bind=None, center=False):
    node = {"type": "label", "id": node_id, "style": {"textColor": color, "fontSize": "%dsp" % size},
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
    return [anim(node_id + "_in", "y", y + 26, y, 460, "easeOut", delay)]


def button(node_id, text, action, placement, size=18, style=None, bind=None, sub=None, text_color=TEXT):
    children = [label(node_id + "_label", text, size, text_color, pinned("center", 0, -9 if sub else 0))]
    if sub:
        children.append(label(node_id + "_sub", sub, 13, "#A9B7CF", pinned("center", 0, 14)))
    node = {"type": "button", "id": node_id, "placement": placement, "children": children,
            "commonProps": {"clickable": True, "scrollable": False},
            "style": dict({"radius": "18dp", "padding": "0dp"}, **(style or {})),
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
               {"bgColor": CARD, "radius": "20dp", "borderColor": CARD_BORDER, "borderWidth": 1},
               anims=slide_in(node_id, y, delay))


# ---------- sections ----------

def header():
    pill = box("pill", pinned("topRight", -176, 22, 132, 32), [
        box("pill_dot", at(14, 11, 10, 10), style={"bgColor": WARM, "radius": "5dp"}, bind={"style.bgColor": "color"},
            anims=[anim("pulse", "opacity", 255, 60, 900, "easeInOut", loop="pingpong")]),
        label("pill_text", "Loading", 15, SOFT, at(32, 6), {"labelProps.text": "text"}),
    ], {"bgColor": "#1A2443", "radius": "16dp", "borderColor": CARD_BORDER, "borderWidth": 1})
    return [
        label("city", "--", 30, TEXT, at(24, 12), {"labelProps.text": "text"}),
        label("date", "--", 16, MUTED, at(26, 54), {"labelProps.text": "text"}),
        pill,
        label("clock", "--:--", 44, TEXT, pinned("topRight", -24, 6), {"labelProps.text": "text"}),
    ]


def sky():
    def layer(name, colour, opacity=255, anims=None, extra_bind=None):
        lay = SKY[name]
        bind = {"commonProps.hidden": "hidden"}
        bind.update(extra_bind or {})
        node = image("sky_" + name, "sky_" + name, at(lay.get("x", 0), lay.get("y", 0)), tinted(colour, opacity),
                     bind, anims)
        node["commonProps"]["hidden"] = True
        return node

    sun = layer("sun", "#FDB813", anims=[anim("spin", "angle", 0, 360, 30000, "linear", loop=True)],
                extra_bind={"placement.x": "x", "placement.y": "y"})
    sun["commonProps"].update({"pivotX": "50%", "pivotY": "50%"})
    glow = layer("glow", "#FDE68A", 150, [anim("breathe", "opacity", 255, 110, 2200, "easeInOut", loop="pingpong")],
                 {"placement.x": "x", "placement.y": "y"})
    moon = layer("moon", "#E8EEF8", anims=[anim("rock", "angle", -8, 8, 3200, "easeInOut", loop="pingpong")],
                 extra_bind={"placement.x": "x", "placement.y": "y"})
    moon["commonProps"].update({"pivotX": "50%", "pivotY": "50%"})
    cb, cf, fog = SKY["cloud_back"], SKY["cloud"], SKY["fog"]
    rain = image("sky_rain", "sky_rain", at(26, 124, 120, 40), tinted("#9CD3FF"), {"commonProps.hidden": "hidden"},
                 [anim("fall", "offsetY", 0, 40, 520, "linear", loop=True)])
    snow = image("sky_snow", "sky_snow", at(26, 124, 120, 40), tinted("#FFFFFF"), {"commonProps.hidden": "hidden"},
                 [anim("fall", "offsetY", 0, 40, 2600, "linear", loop=True)])
    for node in (rain, snow):
        node["commonProps"]["hidden"] = True
    layers = [
        glow, sun, moon,
        layer("cloud_back", "#AFC0D6", anims=[anim("drift", "x", cb["x"], cb["x"] + 10, 4200, "easeInOut",
                                                    loop="pingpong")]),
        rain, snow,
        layer("cloud", "#F8FAFC", anims=[anim("drift", "x", cf["x"], cf["x"] - 8, 5200, "easeInOut", loop="pingpong")],
              extra_bind={"style.imageRecolor": "tint"}),
        layer("bolt", "#FACC15", anims=[anim("flash", "opacity", 255, 30, 700, "easeIn", loop="pingpong")]),
        layer("fog", "#DCE3EC", anims=[anim("drift", "x", fog["x"], fog["x"] + 8, 3000, "easeInOut", loop="pingpong")]),
    ]
    return box("sky", at(232, 10, 180, 176), layers,
               anims=[anim("bob", "y", 6, 18, 2600, "easeInOut", loop="pingpong")])


def hero():
    node = box("hero", at(24, 88, 420, 296), [
        sky(),
        label("temp", "--", 88, TEXT, at(22, 8), {"labelProps.text": "text"}),
        label("cond", "--", 26, TEXT, at(26, 124), {"labelProps.text": "text"}),
        label("hilo", "H --   L --", 18, ON_HERO, at(26, 162), {"labelProps.text": "text"}),
        label("rain_today", "Rain today --", 15, ON_HERO, at(26, 192), {"labelProps.text": "text"}),
        button("location_btn", "Change location", "weather.picker.open", at(24, 228, 200, 46), 17,
               {"bgColor": "#FFFFFF", "radius": "23dp"}, text_color="#1E3A8A"),
        label("updated", "Updated --", 13, ON_HERO, pinned("bottomRight", -20, -18), {"labelProps.text": "text"}),
    ], {"bgColor": "#1E3A8A", "bgGradientColor": "#334155", "bgGradientDirection": "vertical", "radius": "24dp"},
        {"style.bgColor": "bg", "style.bgGradientColor": "bg2"}, slide_in("hero", 88, 0))
    return node


def tiles():
    nodes = []
    for i, (key, title, icon, accent) in enumerate(TILES):
        x, y = 456 + (i % 3) * 186, 88 + (i // 3) * 154
        children = [
            image("t_%s_icon" % key, "ic_" + icon, at(16, 16, 28, 28), tinted(accent)),
            label("t_%s_title" % key, title, 15, MUTED, at(52, 19)),
            label("t_%s_value" % key, "--", 30, TEXT, at(16, 52), {"labelProps.text": "text"}),
        ]
        if key == "humidity":
            children.append({"type": "progressBar", "id": "t_humidity_bar", "rangeProps": {"value": 0, "min": 0, "max": 100},
                             "style": {"bgColor": "#24304F", "radius": "4dp"},
                             "partStyles": {"indicator": {"bgColor": RAIN, "bgGradientColor": "#6366F1",
                                                          "bgGradientDirection": "horizontal", "radius": "4dp"}},
                             "placement": at(16, 108, 142, 8), "bindings": {"rangeProps.value": "value"},
                             "commonProps": {"clickable": False}})
        else:
            children.append(label("t_%s_sub" % key, "--", 14, MUTED, at(16, 102),
                                  {"labelProps.text": "text", "style.textColor": "color"}))
        nodes.append(card("t_" + key, x, y, 174, 142, children, 80 + 60 * i))
    return nodes


def chart():
    c = CHART
    step = (c["right"] - c["left"]) / HOURS
    kids = [label("chart_title", "Next 24 hours", 16, SOFT, at(20, 14)),
            box("lg_t", at(318, 21, 10, 10), style={"bgColor": WARM, "radius": "5dp"}),
            label("lg_t_text", "Temperature", 14, MUTED, at(334, 16)),
            box("lg_r", at(434, 21, 10, 10), style={"bgColor": RAIN, "radius": "5dp"}),
            label("lg_r_text", "Rain chance", 14, MUTED, at(450, 16))]
    for i in range(HOURS):
        px = round(c["left"] + step * (i + 0.5))
        kids.append(box("rb%d" % i, pinned("bottomLeft", px - 7, -40, 14, 2),
                        style={"bgColor": RAIN, "radius": "3dp"}, bind={"placement.height": "h"}))
    kids.append({"type": "line", "id": "line", "placement": at(0, 0, c["w"], c["h"]),
                 "lineProps": {"points": []}, "bindings": {"lineProps.points": "points"},
                 "style": {"lineColor": WARM, "lineWidth": 4}, "commonProps": {"clickable": False}})
    for i in range(HOURS):
        px = round(c["left"] + step * (i + 0.5))
        kids.append(label("ht%d" % i, "--", 15, TEXT, at(px - 22, 70, 44), {"labelProps.text": "text",
                                                                            "placement.y": "y"}, center=True))
        kids.append(label("hm%d" % i, "--", 13, MUTED, at(px - 22, 158, 44), {"labelProps.text": "text"}, center=True))
    kids.append(box("now_dot", at(0, 0, 14, 14), style={"bgColor": WARM, "radius": "7dp", "borderColor": CARD,
                                                         "borderWidth": 3},
                    bind={"placement.x": "x", "placement.y": "y", "commonProps.hidden": "hidden"},
                    anims=[anim("pulse", "opacity", 255, 90, 800, "easeInOut", loop="pingpong")]))
    kids[-1]["commonProps"]["hidden"] = True
    return card("chart", c["x"], c["y"], c["w"], c["h"], kids, 420)


def days():
    cols = []
    for i in range(DAYS):
        style = {"bgColor": "#1C2747", "radius": "14dp"} if i == 0 else None
        cols.append(box("c%d" % i, at(12 + i * 55, 40, 54, 146), [
            label("c%d_name" % i, "--", 14, SOFT, at(0, 4, 54), {"labelProps.text": "text"}, center=True),
            image("c%d_icon" % i, "day_cloudy", at(5, 22, 44, 42), bind={"commonProps.hidden": "hidden"}),
            label("c%d_hi" % i, "--", 16, TEXT, at(0, 64, 54), {"labelProps.text": "text"}, center=True),
            box("c%d_track" % i, at(24, 88, 6, 34), [
                box("c%d_fill" % i, at(0, 0, 6, 0), style={"bgColor": WARM, "bgGradientColor": RAIN,
                                                            "bgGradientDirection": "vertical", "radius": "3dp"},
                    bind={"placement.y": "y", "placement.height": "h"})],
                {"bgColor": "#24304F", "radius": "3dp"}),
            label("c%d_lo" % i, "--", 14, MUTED, at(0, 124, 54), {"labelProps.text": "text"}, center=True),
        ], style))
    for col in cols:   # icons stay hidden until a forecast arrives
        col["children"][1]["commonProps"]["hidden"] = True
    return card("days", 596, 398, 404, 190, [label("days_title", "7-day forecast", 16, SOFT, at(20, 14))] + cols, 480)


def below_fold():
    air = [label("air_title", "Indoor air (SEN66)", 16, SOFT, at(20, 14)),
           label("air_state", "Sensor not fitted", 14, MUTED, at(196, 16))]
    for i, (key, title, unit) in enumerate(AIR):
        x = 20 + i * 136
        air += [label("a_%s_t" % key, title, 14, MUTED, at(x, 48, 120), center=True),
                label("a_" + key, "--", 26, TEXT, at(x, 70, 120), center=True),
                label("a_%s_u" % key, unit, 13, MUTED, at(x, 104, 120), center=True)]
    sensors = [label("sens_title", "Wireless sensors", 16, SOFT, at(20, 14)),
               label("sens_state", "No receiver", 14, MUTED, at(170, 16))]
    for i in range(SLOTS):
        x = 20 + i * 158
        sensors += [label("s%d_name" % i, "Sensor %d" % (i + 1), 14, MUTED, at(x, 48, 140), center=True),
                    label("s%d_temp" % i, "--", 26, TEXT, at(x, 70, 140), center=True),
                    label("s%d_hum" % i, "--", 13, MUTED, at(x, 104, 140), center=True)]
    style = {"bgColor": CARD, "radius": "20dp", "borderColor": CARD_BORDER, "borderWidth": 1}
    return box("more", at(24, 604, 976, 320), [
        box("air", at(0, 0, 976, 136), air, style),
        box("sensors", at(0, 148, 976, 136), sensors, style),
        label("source", "Weather data: Open-Meteo.com  ·  scroll up for the forecast", 13, MUTED, at(4, 296)),
    ])


def picker():
    buttons = []
    for i, (name, country) in enumerate(CITIES):
        buttons.append(button("city%d" % i, name, "weather.city.%d" % i,
                              at((i % 4) * 240, (i // 4) * 100, 224, 84), 20,
                              {"bgColor": "#1A2443", "borderColor": CARD_BORDER, "borderWidth": 1},
                              {"style.bgColor": "bg", "style.borderColor": "border"}, sub=country))
    node = box("picker", at(0, 0, "match", "match"), [
        label("picker_title", "Choose location", 30, TEXT, at(40, 40)),
        label("picker_hint", "Forecast from Open-Meteo for the chosen city", 16, MUTED, at(42, 84)),
        box("cities", at(40, 130, 944, 300), buttons,
            anims=[anim("in", "y", 190, 130, 320, "easeOut", trigger="show")]),
        button("picker_close", "Close", "weather.picker.close", at(40, 470, 200, 52), 18,
               {"bgColor": ACCENT, "radius": "26dp"}),
    ], {"bgColor": BG}, {"commonProps.hidden": "hidden"})
    node["commonProps"]["hidden"] = True
    return node


def collect(node, prefix):
    path = prefix + "/" + node["id"]
    if node["id"] in paths and node.get("bindings"):
        raise SystemExit("duplicate bound id " + node["id"])
    if node.get("bindings") or node.get("animations") or node["type"] in ("container", "button"):
        paths.setdefault(node["id"], path)
    for child in node.get("children", []):
        collect(child, path)


def build():
    page = box("page", at(0, 0, "match", "match"),
               header() + [hero()] + tiles() + [chart(), days(), below_fold()])
    page["commonProps"].update({"scrollable": True, "clickable": True})   # a non-clickable page never gets the drag
    screen = {"type": "viewScreen", "id": "main", "commonProps": {"scrollable": False},
              "style": {"bgColor": BG},
              "children": [page, picker()]}
    for child in screen["children"]:
        collect(child, "/main")
    return screen


if __name__ == "__main__":
    screen = build()
    # compact: the board parses this file at every app start and LittleFS refused a 196 KB indented copy
    (ROOT / "src/res/screens/main.json").write_text(json.dumps(screen, separators=(",", ":"), ensure_ascii=False) + "\n")
    js = ("// Generated by tools/gen_screen.py: node id -> runtime path. Do not edit.\n"
          "export var PATHS = %s;\nexport var CHART = %s;\n" % (json.dumps(paths, indent=2, sort_keys=True),
                                                             json.dumps(CHART)))
    (ROOT / "src/app/ui_paths.js").write_text(js)
    print("wrote screen (%d paths)" % len(paths))
