#!/usr/bin/env python3
"""Generate src/res/screens/main.json (Brookesia JSON UI) for the Weather Station app.

Layout follows the HarryVienna base station (current weather, 24 h chart, 7-day forecast,
indoor air card, wireless sensor slots), laid out for a 1024 x 600 System Super screen.
Run from the app root: python3 tools/gen_screen.py
"""
import json
from pathlib import Path

TEXT = "${color.text.default}"
MUTED = "${color.text.muted}"
CARD = {"bgColor": "${color.surface.raised}", "radius": "14dp", "padding": "12dp"}

HOURS = 12      # 24 h in 2 h steps
DAYS = 7
SLOTS = 6
CITIES = ["Ho Chi Minh City", "Hanoi", "Da Nang", "Singapore", "Bangkok", "Sydney",
          "Melbourne", "Tokyo", "Shanghai", "London", "Berlin", "New York"]
AIR = [("pm25", "PM2.5", "ug/m³"), ("pm10", "PM10", "ug/m³"), ("co2", "CO2", "ppm"),
       ("voc", "VOC", "index"), ("nox", "NOx", "index"), ("itemp", "Temp", "°C"), ("ihum", "Humidity", "%")]


def label(node_id, text, size, color=TEXT, width="wrap"):
    return {"type": "label", "id": node_id, "style": {"textColor": color, "fontSize": size},
            "labelProps": {"text": text}, "placement": {"mode": "flow", "width": width, "height": "wrap"}}


def box(node_id, children, flow="column", gap="6dp", width="match", height="wrap", style=None,
        grow=False, main=None, cross=None):
    node = {"type": "container", "id": node_id, "layout": {"type": "flex", "flexFlow": flow, "gap": gap},
            "placement": {"mode": "flow", "width": width, "height": height}, "children": children}
    if main:
        node["layout"]["mainAlign"] = main
    if cross:
        node["layout"]["crossAlign"] = cross
    if style:
        node["style"] = dict(style)
    if grow:
        node["placement"]["flexGrow"] = 1
    return node


def section_title(node_id, text):
    return label(node_id, text, "22sp", MUTED)


def bar(node_id, height="90dp"):
    return {"type": "progressBar", "id": node_id, "rangeProps": {"value": 0, "min": 0, "max": 100},
            "style": {"bgColor": "${color.surface.muted}", "radius": "6dp"},
            "partStyles": {"indicator": {"bgColor": "${color.primary.fill}", "radius": "6dp"}},
            "placement": {"mode": "flow", "width": "18dp", "height": height}}


def button(node_id, text, action, size="18sp", width="wrap"):
    return {"type": "button", "id": node_id, "events": [{"type": "clicked", "action": action}],
            "style": {"bgColor": "${color.surface.muted}", "radius": "10dp", "padding": "10dp"},
            "placement": {"mode": "flow", "width": width, "height": "wrap"},
            "commonProps": {"clickable": True},
            "children": [dict(label(node_id + "_label", text, size), commonProps={"clickable": False})]}


def picker():
    """Location picker overlay, hidden until the header button opens it."""
    rows = []
    for r in range(0, len(CITIES), 4):
        rows.append(box("row%d" % (r // 4), [button("city%d" % i, CITIES[i], "weather.city.%d" % i, width="0dp")
                                             for i in range(r, min(r + 4, len(CITIES)))],
                        flow="row", gap="10dp"))
        for child in rows[-1]["children"]:
            child["placement"]["flexGrow"] = 1
    node = box("picker", [
        box("picker_head", [label("picker_title", "Choose location", "28sp"),
                            label("picker_hint", "Forecast from Open-Meteo for the chosen city", "16sp", MUTED)],
            gap="4dp"),
        box("cities", rows, gap="10dp"),
        button("picker_close", "Close", "weather.picker.close", "20sp"),
    ], gap="18dp", style={"bgColor": "${color.bg.base}", "padding": "28dp"})
    node["placement"] = {"mode": "absolute", "x": "0dp", "y": "0dp", "width": "match", "height": "match"}
    node["commonProps"] = {"hidden": True, "scrollable": False}
    node["bindings"] = {"commonProps.hidden": "hidden"}
    return node


def build():
    header = box("header", [
        label("title", "Weather Station", "30sp"),
        label("location", "--", "20sp", MUTED),
        label("clock", "--", "20sp", MUTED),
        label("status", "Waiting for Wi-Fi", "18sp", MUTED),
    ], flow="row", gap="18dp", cross="center")

    tiles = [box("t_" + key, [label(key + "_title", title, "16sp", MUTED), label(key, "--", "24sp")],
                 gap="2dp", width="0dp", style=CARD, grow=True)
             for key, title in [("feels", "Feels like"), ("humidity", "Humidity"), ("wind", "Wind"),
                                ("pressure", "Pressure"), ("precip", "Rain today")]]
    current = box("current", [
        box("hero", [label("temp", "--", "60sp"),
                     box("now", [label("condition", "--", "26sp"), label("hilo", "H -- / L --", "20sp", MUTED)],
                         gap="4dp", width="0dp", grow=True),
                     button("location_btn", "Change location", "weather.picker.open", "18sp")],
            flow="row", gap="28dp", style=CARD, cross="center"),
        box("details", tiles, flow="row", gap="10dp"),
    ], gap="10dp")

    hours = [box("h%d" % i, [label("h%d_t" % i, "--", "16sp"), bar("h%d_bar" % i),
                             label("h%d_time" % i, "--", "15sp", MUTED), label("h%d_rain" % i, "--", "14sp", MUTED)],
                 gap="4dp", width="0dp", grow=True, cross="center")
             for i in range(HOURS)]
    hourly = box("hourly", [section_title("hourly_title", "Next 24 hours (temperature, rain chance)"),
                            box("hours", hours, flow="row", gap="4dp")], style=CARD)

    days = [box("d%d" % i, [label("d%d_day" % i, "--", "18sp", MUTED), label("d%d_cond" % i, "--", "15sp"),
                            label("d%d_temp" % i, "-- / --", "18sp"), label("d%d_rain" % i, "--", "14sp", MUTED)],
                gap="3dp", width="0dp", style=CARD, grow=True, cross="center")
            for i in range(DAYS)]
    daily = box("daily", [section_title("daily_title", "7-day forecast"), box("days", days, flow="row", gap="8dp")])

    air_cells = [box("a_" + key, [label(key + "_title", title, "15sp", MUTED), label(key, "--", "22sp"),
                                  label(key + "_unit", unit, "13sp", MUTED)],
                     gap="2dp", width="0dp", grow=True, cross="center")
                 for key, title, unit in AIR]
    air = box("air", [box("air_head", [section_title("air_title", "Indoor air (SEN66)"),
                                       label("air_state", "Sensor not fitted", "16sp", MUTED)],
                          flow="row", gap="16dp", cross="center"),
                      box("air_cells", air_cells, flow="row", gap="6dp")], style=CARD)

    slots = [box("s%d" % i, [label("s%d_name" % i, "Sensor %d" % (i + 1), "17sp", MUTED),
                             label("s%d_temp" % i, "--", "24sp"), label("s%d_hum" % i, "--", "15sp", MUTED),
                             label("s%d_state" % i, "No receiver", "13sp", MUTED)],
                 gap="2dp", width="0dp", style=CARD, grow=True, cross="center")
             for i in range(SLOTS)]
    sensors = box("sensors", [section_title("sensors_title", "Wireless sensors"),
                              box("slots", slots, flow="row", gap="8dp")])

    footer = box("footer", [label("updated", "Updated --", "15sp", MUTED),
                            label("source", "Weather data: Open-Meteo.com", "15sp", MUTED)],
                 flow="row", gap="24dp")

    page = box("page", [header, current, hourly, daily, air, sensors, footer], gap="12dp",
               style={"padding": "16dp"})
    page["placement"] = {"mode": "absolute", "x": "0dp", "y": "0dp", "width": "match", "height": "match"}
    page["commonProps"] = {"scrollable": True}
    return {"type": "viewScreen", "id": "main", "styleRefs": ["app.page"], "commonProps": {"scrollable": False},
            "children": [page, picker()]}


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "src/res/screens/main.json"
    out.write_text(json.dumps(build(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote", out)
