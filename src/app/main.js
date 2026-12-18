/*
 * tthink-weather - an ESP-Brookesia JS app (System Super, LVGL JSON UI) for 1024 x 600, 800 x 480 and 480 x 480 screens.
 * Current conditions with an animated sky, six metric tiles, a 24 h line chart with rain bars and a 7-day forecast
 * with temperature range bars, from Open-Meteo (no API key).
 *
 * Every run-time value is a binding of the screen (tools/gen_screen.py), so one SystemGui.SetBindings call updates
 * the whole screen; entrance and data animations are started in one SystemGui.ExecuteBatch call.
 * Network calls are asynchronous (Http RequestAsync + events); the location is chosen in an overlay and kept in the
 * app's own storage. Every value without a real source shows "--".
 */

import http from "@brookesia/service/http";
import { PATHS, LAYOUTS } from "./ui_paths.js";

// Same order as CITIES in tools/gen_screen.py (button "cityN" fires action "weather.city.N").
var CITIES = [
    { name: "Ho Chi Minh City", latitude: 10.82, longitude: 106.63 },
    { name: "Hanoi", latitude: 21.03, longitude: 105.85 },
    { name: "Da Nang", latitude: 16.05, longitude: 108.22 },
    { name: "Singapore", latitude: 1.29, longitude: 103.85 },
    { name: "Bangkok", latitude: 13.75, longitude: 100.50 },
    { name: "Sydney", latitude: -33.87, longitude: 151.21 },
    { name: "Melbourne", latitude: -37.81, longitude: 144.96 },
    { name: "Tokyo", latitude: 35.68, longitude: 139.69 },
    { name: "Shanghai", latitude: 31.23, longitude: 121.47 },
    { name: "London", latitude: 51.51, longitude: -0.13 },
    { name: "Berlin", latitude: 52.52, longitude: 13.41 },
    { name: "New York", latitude: 40.71, longitude: -74.01 }
];
var LOCATION = CITIES[0];
var LOCATION_FILE = { kind: "AppFiles", relative_path: "location.json" };
var REQUEST_TIMEOUT_MS = 20000;    // give up on an async request that never reports back
var REFRESH_MS = 15 * 60 * 1000;   // Open-Meteo updates its model every 15 min
var RETRY_MS = 60 * 1000;          // while there is no network
var CLOCK_MS = 20 * 1000;
var HOURS = 12;                    // 24 h chart in 2 h steps
var DAYS = 7;
var WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
var MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
    "November", "December"];
var COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];

// WMO weather interpretation codes (Open-Meteo docs) -> text and sky kind
var WMO = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Rime fog",
    51: "Light drizzle", 53: "Drizzle", 55: "Dense drizzle", 56: "Freezing drizzle", 57: "Freezing drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain", 67: "Freezing rain",
    71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains",
    80: "Showers", 81: "Showers", 82: "Violent showers", 85: "Snow showers", 86: "Snow showers",
    95: "Thunderstorm", 96: "Storm, hail", 99: "Storm, hail"
};

function kindOf(code) {
    if (code <= 1) return "clear";
    if (code === 2) return "partly";
    if (code === 3) return "cloudy";
    if (code === 45 || code === 48) return "fog";
    if (code >= 51 && code <= 57) return "drizzle";
    if ((code >= 61 && code <= 67) || (code >= 80 && code <= 82)) return "rain";
    if ((code >= 71 && code <= 77) || code === 85 || code === 86) return "snow";
    if (code >= 95) return "thunder";
    return "cloudy";
}

// Hero card gradient per sky kind (top, bottom); night only changes the clear and partly skies.
var HERO = {
    clear: ["#1D4ED8", "#38BDF8"], partly: ["#2563EB", "#64748B"], cloudy: ["#475569", "#1E293B"],
    fog: ["#64748B", "#334155"], drizzle: ["#1E40AF", "#334155"], rain: ["#1E3A8A", "#1E293B"],
    snow: ["#3B82F6", "#94A3B8"], thunder: ["#312E81", "#111827"],
    clear_night: ["#0F172A", "#3730A3"], partly_night: ["#1E1B4B", "#334155"], empty: ["#1E293B", "#334155"]
};
// Visible sky layers per kind; the sun / moon / glow positions depend on whether a cloud shares the sky.
var SKY = {
    clear: ["glow", "sun"], partly: ["glow", "sun", "cloud"], cloudy: ["cloud_back", "cloud"],
    fog: ["cloud", "fog"], drizzle: ["cloud", "rain"], rain: ["cloud_back", "cloud", "rain"],
    snow: ["cloud", "snow"], thunder: ["cloud_back", "cloud", "bolt", "rain"]
};
var SKY_LAYERS = ["glow", "sun", "moon", "cloud_back", "cloud", "rain", "snow", "bolt", "fog"];
// Geometry of the layout root.json picked for this screen (L 1024 x 600, M 800 x 480, S 480 x 480 class).
var G = LAYOUTS.L;
var UV_LEVELS = [[3, "Low", "#34D399"], [6, "Moderate", "#FACC15"], [8, "High", "#FB923C"],
    [11, "Very high", "#F87171"], [1000, "Extreme", "#C084FC"]];
var MUTED = "#8B9BB8";

var utcOffsetSec = null;   // from Open-Meteo (timezone=auto); null until the first answer
var nextFetchAt = 0;
var pending = null;        // { id, startedAt } while an async request is in flight
var subscriptions = [];
var shown = false;         // true once real data is on screen

function log() {
    brookesia.print.apply(null, ["[weather]"].concat(Array.prototype.slice.call(arguments)));
}

function callService(service, fn, params, timeoutMs) {
    var result = JSON.parse(brookesia.call_service_function(service, fn, JSON.stringify(params || {}), timeoutMs || 3000));
    if (!result.success) throw new Error(service + "." + fn + ": " + (result.error || "failed"));
    return result.data;
}

// ---- batched bindings and animations ----

var cache = {};
var updates = [];
var animations = [];

function set(id, key, value) {
    var path = PATHS[id];
    if (!path) { log("no path", id); return; }
    var v = String(value), k = path + "|" + key;
    if (cache[k] === v) return;
    cache[k] = v;
    updates.push({ Path: path, Key: key, Value: v });
}

function text(id, value) { set(id, "text", value); }

function animate(id, property, from, to, duration, easing, delay) {
    animations.push({ Name: "StartViewAnimation", Params: { Path: PATHS[id], Animation: {
        property: property, fromMode: "Absolute", from: Math.round(from), toMode: "Absolute", to: Math.round(to),
        duration: duration, delay: delay || 0, easing: easing || "EaseOut" } } });
}

var sources = {};          // image path -> image id, applied with SetViewSrc in the same batch
var srcCommands = [];

function setSrc(id, image) {
    if (sources[id] === image) return;
    sources[id] = image;
    srcCommands.push({ Name: "SetViewSrc", Params: { Path: PATHS[id], Src: image } });
}

// Bindings go in one SetBindings call; image sources and animations, which return results, in one ExecuteBatch
// (a batch of those cannot run from an action handler while LVGL renders, so actions only send bindings).
function flush() {
    if (updates.length) {
        try { callService("SystemGui", "SetBindings", { Updates: updates }, 5000); }
        catch (e) { log("bindings", String(e)); }
        updates = [];
    }
    var commands = srcCommands.concat(animations);
    srcCommands = [];
    animations = [];
    if (!commands.length) return;
    try { callService("SystemGui", "ExecuteBatch", { Commands: commands }, 5000); }
    catch (e) { log("gui batch", String(e)); }
}

// ---- formatting ----

function ok(v) { return v !== null && v !== undefined && !isNaN(v); }
function fmt(v, unit, digits) { return ok(v) ? Number(v).toFixed(digits || 0) + unit : "--"; }
function pad2(n) { return n < 10 ? "0" + n : String(n); }
function hhmm(iso) { return typeof iso === "string" && iso.length >= 16 ? iso.slice(11, 16) : "--"; }

// Local time at the location: device UTC clock (SNTP) + the offset Open-Meteo reports.
function paintClock() {
    var now = Date.now();
    if (utcOffsetSec === null || now < 1700000000000) { text("clock", "--:--"); text("date", "--"); return; }
    var t = new Date(now + utcOffsetSec * 1000);
    text("clock", pad2(t.getUTCHours()) + ":" + pad2(t.getUTCMinutes()));
    text("date", WEEKDAYS[t.getUTCDay()] + ", " + t.getUTCDate() + " " + MONTHS[t.getUTCMonth()]);
}

function setStatus(kind, label) {
    set("pill_dot", "color", kind === "live" ? "#34D399" : kind === "busy" ? "#FBBF24" : "#F87171");
    text("pill_text", label);
}

function paintSky(kind, isDay) {
    var visible = {};
    var layers = kind ? SKY[kind].slice() : [];
    if (!isDay && kind) {   // night: the moon replaces sun and glow
        layers = layers.filter(function (l) { return l !== "sun" && l !== "glow"; });
        if (kind === "clear" || kind === "partly") layers.unshift("moon");
    }
    layers.forEach(function (l) { visible[l] = true; });
    SKY_LAYERS.forEach(function (l) { set("sky_" + l, "hidden", visible[l] ? "false" : "true"); });
    var pos = layers.indexOf("cloud") >= 0 ? G.sky.behind : G.sky.alone;
    ["sun", "glow", "moon"].forEach(function (l) {
        set("sky_" + l, "x", pos[l][0]);
        set("sky_" + l, "y", pos[l][1]);
    });
    set("sky_cloud", "tint", kind === "rain" || kind === "thunder" ? "#CBD5E1" : "#F8FAFC");
    var hero = !kind ? HERO.empty : (!isDay && HERO[kind + "_night"]) || HERO[kind];
    set("hero", "bg", hero[0]);
    set("hero", "bg2", hero[1]);
}

function paintPicker() {
    for (var i = 0; i < CITIES.length; i++) {
        var on = CITIES[i] === LOCATION;
        set("city" + i, "bg", on ? "#2563EB" : "#1A2443");
        set("city" + i, "border", on ? "#60A5FA" : "#243052");
    }
}

function showEmpty(status, statusKind) {
    text("city", LOCATION.name);
    setStatus(statusKind || "off", status);
    if (shown) {
        shown = false;
        paintSky(null, true);
        text("temp", "--"); text("cond", "--"); text("hilo", "H --   L --"); text("rain_today", "Rain today --");
        text("updated", "Updated --");
        ["feels", "wind", "uv", "pressure", "sun"].forEach(function (k) {
            text("t_" + k + "_value", "--"); text("t_" + k + "_sub", "--"); set("t_" + k + "_sub", "color", MUTED);
        });
        text("t_humidity_value", "--"); set("t_humidity_bar", "value", 0);
        set("line", "points", "[]"); set("now_dot", "hidden", "true");
        for (var i = 0; i < HOURS; i++) { text("ht" + i, "--"); text("hm" + i, "--"); set("rb" + i, "h", 2); }
        for (var d = 0; d < DAYS; d++) {
            text("c" + d + "_name", "--"); text("c" + d + "_hi", "--"); text("c" + d + "_lo", "--");
            set("c" + d + "_icon", "hidden", "true"); set("c" + d + "_fill", "y", 0); set("c" + d + "_fill", "h", 0);
        }
    }
    flush();
}

// ---- rendering ----

function buildUrl() {
    return "https://api.open-meteo.com/v1/forecast" +
        "?latitude=" + LOCATION.latitude + "&longitude=" + LOCATION.longitude +
        "&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m," +
        "wind_direction_10m,pressure_msl,is_day" +
        "&hourly=temperature_2m,precipitation_probability" +
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum," +
        "precipitation_probability_max,sunrise,sunset,uv_index_max" +
        "&timezone=auto&forecast_days=" + DAYS + "&wind_speed_unit=kmh";
}

function renderCurrent(c, d) {
    var code = ok(c.weather_code) ? Number(c.weather_code) : null;
    var kind = code === null ? null : kindOf(code);
    paintSky(kind, c.is_day !== 0);
    text("temp", fmt(c.temperature_2m, "°"));
    text("cond", code === null ? "--" : (WMO[code] || "Code " + code));
    var max = d.temperature_2m_max || [], min = d.temperature_2m_min || [];
    var rain = d.precipitation_sum || [], rainP = d.precipitation_probability_max || [];
    text("hilo", "H " + fmt(max[0], "°") + "   L " + fmt(min[0], "°"));
    text("rain_today", "Rain today " + fmt(rain[0], " mm", 1) + (ok(rainP[0]) ? "  ·  " + rainP[0] + "%" : ""));

    text("t_feels_value", fmt(c.apparent_temperature, "°"));
    text("t_feels_sub", "Actual " + fmt(c.temperature_2m, "°", 1));
    text("t_humidity_value", fmt(c.relative_humidity_2m, "%"));
    set("t_humidity_bar", "value", ok(c.relative_humidity_2m) ? Math.round(c.relative_humidity_2m) : 0);
    text("t_wind_value", fmt(c.wind_speed_10m, " km/h"));
    text("t_wind_sub", ok(c.wind_direction_10m) ? "from " + COMPASS[Math.round(c.wind_direction_10m / 45) % 8] : "--");
    var uv = (d.uv_index_max || [])[0];
    text("t_uv_value", fmt(uv, "", 1));
    var level = null;
    if (ok(uv)) for (var i = 0; i < UV_LEVELS.length; i++) { if (uv < UV_LEVELS[i][0]) { level = UV_LEVELS[i]; break; } }
    text("t_uv_sub", level ? level[1] + " (max today)" : "--");
    set("t_uv_sub", "color", level ? level[2] : MUTED);
    text("t_pressure_value", fmt(c.pressure_msl, ""));
    text("t_pressure_sub", ok(c.pressure_msl) ? "hPa at sea level" : "--");
    text("t_sun_value", hhmm((d.sunrise || [])[0]));
    text("t_sun_sub", "Sunset " + hhmm((d.sunset || [])[0]));
    ["feels", "wind", "pressure", "sun"].forEach(function (k) { set("t_" + k + "_sub", "color", MUTED); });
    return kind;
}

function renderHourly(h, currentTime, animate_) {
    var times = h.time || [], temps = h.temperature_2m || [], rain = h.precipitation_probability || [];
    // first hourly slot at or after the current local hour ("YYYY-MM-DDTHH:00")
    var start = 0, key = typeof currentTime === "string" ? currentTime.slice(0, 13) : "";
    for (var k = 0; k < times.length; k++) { if (times[k].slice(0, 13) >= key) { start = k; break; } }
    var idx = [], lo = Infinity, hi = -Infinity;
    for (var i = 0; i < HOURS; i++) {
        idx.push(start + i * 2);
        var t = temps[start + i * 2];
        if (ok(t)) { lo = Math.min(lo, t); hi = Math.max(hi, t); }
    }
    var c = G.chart, span = hi - lo, points = [];
    idx.forEach(function (n, i) {
        var t = temps[n], px = Math.round(c.left + c.step * (i + 0.5));
        var py = ok(t) ? Math.round(c.top + (span > 0 ? (hi - t) / span : 0.5) * c.span) : null;
        if (py !== null) points.push({ x: px, y: py });
        text("ht" + i, fmt(t, "°"));
        set("ht" + i, "y", (py === null ? c.label_default : py) - c.label_dy);
        text("hm" + i, i === 0 ? "Now" : hhmm(times[n]));
        var bar = ok(rain[n]) ? Math.max(2, Math.round(rain[n] * c.bar_scale)) : 2;
        set("rb" + i, "h", bar);
        if (i === 0 && py !== null) { set("now_dot", "x", px - c.dot); set("now_dot", "y", py - c.dot); }
        if (animate_) {
            animate("rb" + i, "Height", 0, bar, 600, "EaseOut", 200 + i * 45);
            if (py !== null) animate("ht" + i, "Y", py - c.label_dy + c.label_rise, py - c.label_dy, 450, "EaseOut",
                                     150 + i * 45);
        }
    });
    set("now_dot", "hidden", points.length ? "false" : "true");
    set("line", "points", JSON.stringify(points));
}

function renderDaily(d, animate_) {
    var times = d.time || [], codes = d.weather_code || [], max = d.temperature_2m_max || [],
        min = d.temperature_2m_min || [];
    var lo = Infinity, hi = -Infinity;
    for (var i = 0; i < DAYS; i++) {
        if (ok(min[i])) lo = Math.min(lo, min[i]);
        if (ok(max[i])) hi = Math.max(hi, max[i]);
    }
    var span = hi > lo ? hi - lo : 1;
    for (var n = 0; n < DAYS; n++) {
        var name = "--";
        if (times[n]) {
            var dt = new Date(times[n] + "T12:00:00Z");
            name = n === 0 ? "Today" : (isNaN(dt.getTime()) ? "--" : WEEKDAYS[dt.getUTCDay()].slice(0, 3));
        }
        text("c" + n + "_name", name);
        setSrc("c" + n + "_icon", "day_" + (ok(codes[n]) ? kindOf(Number(codes[n])) : "cloudy"));
        set("c" + n + "_icon", "hidden", ok(codes[n]) ? "false" : "true");
        text("c" + n + "_hi", fmt(max[n], "°"));
        text("c" + n + "_lo", fmt(min[n], "°"));
        if (ok(max[n]) && ok(min[n])) {
            set("c" + n + "_fill", "y", Math.round((hi - max[n]) / span * G.days.track));
            set("c" + n + "_fill", "h", Math.max(4, Math.round((max[n] - min[n]) / span * G.days.track)));
        }
        if (animate_) animate("c" + n, "Y", G.days.col_from, G.days.col_y, 560, "Overshoot", 120 + n * 60);
    }
}

function render(data, animate_) {
    var c = data.current || {}, d = data.daily || {};
    if (ok(data.utc_offset_seconds)) utcOffsetSec = data.utc_offset_seconds;
    text("city", LOCATION.name);
    renderCurrent(c, d);
    renderHourly(data.hourly || {}, c.time, animate_);
    renderDaily(d, animate_);
    text("updated", "Updated " + hhmm(c.time));
    setStatus("live", "Live");
    if (animate_) animate("temp", "Y", Math.round(30 * G.s), Math.round(8 * G.s), 520, "Overshoot", 0);
    paintClock();
    shown = true;
    flush();
}

function handleResponse(res, animate_) {
    if (!res || (res.error && res.error !== "Ok") || res.status_code !== 200 || !res.body) {
        log("bad response", res && res.status_code, res && res.error, res && res.error_message);
        showEmpty("Service error");
        return false;
    }
    try { render(JSON.parse(res.body), animate_); return true; }
    catch (e) { log("parse failed", String(e)); showEmpty("Bad data"); return false; }
}

// ---- networking ----

var animateNext = true;    // play the data animations on the first answer and after a city change

function failed(status) {
    pending = null;
    showEmpty(status);
    nextFetchAt = Date.now() + RETRY_MS;
}

// Fire-and-forget: the answer arrives as an Http RequestCompleted / RequestFailed event,
// so on_start returns at once and the GUI never waits for the network.
function startFetch() {
    try {
        if (!http.available()) throw new Error("HTTP service is not available");
        var id = http.requestAsync({ url: buildUrl(), method: "Get", timeout_ms: 15000, use_crt_bundle: true,
                                     max_response_size: 40960, retry_count: 1 });
        pending = { id: Number(typeof id === "object" && id !== null ? id.RequestId : id), startedAt: Date.now() };
        setStatus("busy", "Updating");
        flush();
    } catch (e) {
        log("request failed", String(e));
        failed("Offline");
    }
}

function onHttpEvent(eventName, items) {
    if (!pending || Number(items.RequestId) !== pending.id) return;
    pending = null;
    if (eventName === "RequestCompleted") {
        var good = handleResponse(items.Response, animateNext);
        if (good) animateNext = false;
        nextFetchAt = Date.now() + (good ? REFRESH_MS : RETRY_MS);
    } else {
        var r = items.Response || {};
        log("request", eventName, r.error, r.error_message);
        failed(eventName === "RequestCanceled" ? "Canceled" : "Offline");
    }
}

// One periodic timer drives the clock; the weather is fetched when it is due.
function tick() {
    var now = Date.now();
    if (pending && now - pending.startedAt > REQUEST_TIMEOUT_MS) {
        try { http.cancelRequest(pending.id); } catch (e) { /* already finished */ }
        log("request timed out", pending.id);
        failed("Offline");
    }
    if (!pending && now >= nextFetchAt) startFetch();
    paintClock();
    flush();
}

function startTimer() {
    try { callService("SystemTimer", "StartPeriodic", { Name: "weather_tick", IntervalMs: CLOCK_MS }); }
    catch (e) { log("timer", String(e)); }
}

function subscribe() {
    ["RequestCompleted", "RequestFailed", "RequestCanceled"].forEach(function (ev) {
        try { subscriptions.push(brookesia.subscribe_service_event("Http", ev)); }
        catch (e) { log("subscribe", ev, String(e)); }
    });
    var actions = ["weather.picker.open", "weather.picker.close"];
    for (var i = 0; i < CITIES.length; i++) actions.push("weather.city." + i);
    actions.forEach(function (a) {
        try { callService("SystemGui", "SubscribeAction", { Action: a }); }
        catch (e) { log("action", a, String(e)); }
    });
}

function unsubscribe() {
    subscriptions.forEach(function (h) { try { brookesia.unsubscribe_event(h); } catch (e) { /* gone */ } });
    subscriptions = [];
}

// ---- location (picker overlay + persisted choice) ----

function showPicker(visible) {
    if (visible) paintPicker();
    set("picker", "hidden", visible ? "false" : "true");
    flush();
}

function loadLocation() {
    try {
        var saved = JSON.parse(callService("SystemCore", "StorageRead", { Location: LOCATION_FILE }));
        for (var i = 0; i < CITIES.length; i++) {
            if (CITIES[i].name === saved.name) { LOCATION = CITIES[i]; return; }
        }
    } catch (e) { /* first run: keep the default */ }
}

function saveLocation() {
    try { callService("SystemCore", "StorageWrite", { Location: LOCATION_FILE, Data: JSON.stringify({ name: LOCATION.name }) }); }
    catch (e) { log("save location", String(e)); }
}

function chooseCity(index) {
    var city = CITIES[index];
    showPicker(false);
    if (!city || city === LOCATION) return;
    LOCATION = city;
    saveLocation();
    utcOffsetSec = null;
    if (pending) { try { http.cancelRequest(pending.id); } catch (e) { /* done */ } pending = null; }
    showEmpty("Loading", "busy");
    animateNext = true;
    nextFetchAt = 0;
    tick();
}

// The layout root.json loaded: from the constant its variant sets, or (older firmware without GetConstant) from the
// screen size, with the same ranges as the variants in root.json.
function pickLayout() {
    var name = null;
    try {
        var r = callService("SystemGui", "GetConstant", { Path: "tthink.layout" });
        name = r && (r.Value !== undefined ? r.Value : r.value);
    } catch (e) { log("layout constant", String(e)); }
    if (!LAYOUTS[name]) {
        try {
            var f = callService("SystemGui", "GetViewFrame", { Path: "/main" });
            var w = Number(f.width), h = Number(f.height);
            name = w >= 1000 && h >= 560 ? "L" : (w >= 780 && h >= 460 ? "M" : "S");
        } catch (e2) { log("layout frame", String(e2)); name = "L"; }
    }
    G = LAYOUTS[name];
    log("layout", name);
}

globalThis.brookesia_app = {
    on_start: function () {
        pickLayout();
        loadLocation();
        // The screen JSON already shows "--" everywhere: only the header needs filling here.
        text("city", LOCATION.name);
        setStatus("busy", "Loading");
        paintSky(null, true);
        subscribe();
        nextFetchAt = 0;
        tick();
        startTimer();
        return true;
    },
    on_resume: function () { if (!pending) nextFetchAt = 0; tick(); return true; },
    on_timer: function () { tick(); return true; },
    on_event: function (service, eventName, itemsJson) {
        if (service !== "Http") return true;
        try { onHttpEvent(eventName, JSON.parse(itemsJson || "{}")); }
        catch (e) { log("event", eventName, String(e)); }
        return true;
    },
    on_action: function (action) {
        if (action === "weather.picker.open") showPicker(true);
        else if (action === "weather.picker.close") showPicker(false);
        else if (action.indexOf("weather.city.") === 0) chooseCity(Number(action.slice(13)));
        return true;
    },
    on_stop: function () {
        unsubscribe();
        if (pending) { try { http.cancelRequest(pending.id); } catch (e) { /* done */ } pending = null; }
        return true;
    }
};

log("loaded");
