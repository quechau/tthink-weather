/*
 * Weather Station - an ESP-Brookesia JS app (System Super, LVGL JSON UI).
 * Port of the HarryVienna ESP32 weather station base station UI as a Brookesia app:
 * current weather, next 24 h chart, 7-day forecast (Open-Meteo, no API key), plus the indoor
 * air card and the six wireless sensor slots. Every value without a real source shows "--".
 * Network calls are asynchronous (Http RequestAsync + events); the location is chosen in an overlay
 * and kept in the app's own storage.
 */

import http from "@brookesia/service/http";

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
var CLOCK_MS = 30 * 1000;
var HOURS = 12;                    // 24 h chart in 2 h steps
var DAYS = 7;
var WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

// WMO weather interpretation codes (Open-Meteo docs)
var WMO = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Rime fog",
    51: "Light drizzle", 53: "Drizzle", 55: "Dense drizzle", 56: "Freezing drizzle", 57: "Freezing drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain", 67: "Freezing rain",
    71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains",
    80: "Showers", 81: "Showers", 82: "Violent showers", 85: "Snow showers", 86: "Snow showers",
    95: "Thunderstorm", 96: "Storm, hail", 99: "Storm, hail"
};

var P = "/main/page";
var PICKER = "/main/picker";
var PATH = {
    location: P + "/header/location", clock: P + "/header/clock", status: P + "/header/status",
    temp: P + "/current/hero/temp", condition: P + "/current/hero/now/condition", hilo: P + "/current/hero/now/hilo",
    updated: P + "/footer/updated"
};
var TILES = ["feels", "humidity", "wind", "pressure", "precip"];

var utcOffsetSec = null;   // from Open-Meteo (timezone=auto); null until the first answer
var nextFetchAt = 0;
var pending = null;        // { id, startedAt } while an async request is in flight
var subscriptions = [];

function log() {
    brookesia.print.apply(null, ["[weather]"].concat(Array.prototype.slice.call(arguments)));
}

function callService(service, fn, params, timeoutMs) {
    var result = JSON.parse(brookesia.call_service_function(service, fn, JSON.stringify(params || {}), timeoutMs || 3000));
    if (!result.success) throw new Error(service + "." + fn + ": " + (result.error || "failed"));
    return result.data;
}

function setText(path, text) {
    try { callService("SystemGui", "SetText", { Path: path, Text: String(text) }); }
    catch (e) { log("SetText", path, String(e)); }
}

function setValue(path, value) {
    try { callService("SystemGui", "SetValue", { Path: path, Value: Math.round(value) }); }
    catch (e) { log("SetValue", path, String(e)); }
}

function ok(v) { return v !== null && v !== undefined && !isNaN(v); }
function fmt(v, unit, digits) { return ok(v) ? Number(v).toFixed(digits || 0) + unit : "--"; }
function describe(code) { return ok(code) ? (WMO[code] || "Code " + code) : "--"; }
function pad2(n) { return n < 10 ? "0" + n : String(n); }
function tile(key) { return P + "/current/details/t_" + key + "/" + key; }
function hour(i, part) { return P + "/hourly/hours/h" + i + "/h" + i + part; }
function day(i, part) { return P + "/daily/days/d" + i + "/d" + i + part; }

// Local time at the location: device UTC clock (SNTP) + the offset Open-Meteo reports.
function paintClock() {
    var now = Date.now();
    if (utcOffsetSec === null || now < 1700000000000) { setText(PATH.clock, "--"); return; }
    var t = new Date(now + utcOffsetSec * 1000);
    setText(PATH.clock, WEEKDAYS[t.getUTCDay()] + " " + t.getUTCDate() + " " + MONTHS[t.getUTCMonth()] + "  " +
        pad2(t.getUTCHours()) + ":" + pad2(t.getUTCMinutes()));
}

var shown = false;         // true once real data is on screen; otherwise the "--" defaults are still there

function showEmpty(status) {
    setText(PATH.location, LOCATION.name);
    setText(PATH.status, status);
    if (!shown) return;
    shown = false;
    ["temp", "condition"].forEach(function (k) { setText(PATH[k], "--"); });
    setText(PATH.hilo, "H -- / L --");
    TILES.forEach(function (k) { setText(tile(k), "--"); });
    for (var i = 0; i < HOURS; i++) {
        setText(hour(i, "_t"), "--"); setText(hour(i, "_time"), "--"); setText(hour(i, "_rain"), "--");
        setValue(hour(i, "_bar"), 0);
    }
    for (var d = 0; d < DAYS; d++) {
        setText(day(d, "_day"), "--"); setText(day(d, "_cond"), "--");
        setText(day(d, "_temp"), "-- / --"); setText(day(d, "_rain"), "--");
    }
}

function buildUrl() {
    return "https://api.open-meteo.com/v1/forecast" +
        "?latitude=" + LOCATION.latitude + "&longitude=" + LOCATION.longitude +
        "&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,pressure_msl" +
        "&hourly=temperature_2m,precipitation_probability" +
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum" +
        "&timezone=auto&forecast_days=" + DAYS + "&wind_speed_unit=kmh";
}

function renderHourly(h, currentTime) {
    var times = h.time || [], temps = h.temperature_2m || [], rain = h.precipitation_probability || [];
    // first hourly slot at or after the current local hour ("YYYY-MM-DDTHH:00")
    var start = 0, key = typeof currentTime === "string" ? currentTime.slice(0, 13) : "";
    for (var k = 0; k < times.length; k++) { if (times[k].slice(0, 13) >= key) { start = k; break; } }
    var picked = [];
    for (var i = 0; i < HOURS; i++) picked.push(start + i * 2);
    var lo = Infinity, hi = -Infinity;
    picked.forEach(function (idx) { if (ok(temps[idx])) { lo = Math.min(lo, temps[idx]); hi = Math.max(hi, temps[idx]); } });
    var span = hi - lo;
    picked.forEach(function (idx, i) {
        var t = temps[idx];
        setText(hour(i, "_t"), fmt(t, "°"));
        setText(hour(i, "_time"), times[idx] ? times[idx].slice(11, 16) : "--");
        setText(hour(i, "_rain"), fmt(rain[idx], "%"));
        // bar height: lowest temperature of the window at 15 %, highest at 100 %
        setValue(hour(i, "_bar"), ok(t) ? (span > 0 ? 15 + 85 * (t - lo) / span : 60) : 0);
    });
}

function renderDaily(d) {
    var times = d.time || [], codes = d.weather_code || [], max = d.temperature_2m_max || [],
        min = d.temperature_2m_min || [], rain = d.precipitation_sum || [];
    for (var i = 0; i < DAYS; i++) {
        var name = "--";
        if (times[i]) {
            var dt = new Date(times[i] + "T12:00:00Z");
            name = i === 0 ? "Today" : (isNaN(dt.getTime()) ? "--" : WEEKDAYS[dt.getUTCDay()] + " " + dt.getUTCDate());
        }
        setText(day(i, "_day"), name);
        setText(day(i, "_cond"), describe(codes[i]));
        setText(day(i, "_temp"), fmt(max[i], "°") + " / " + fmt(min[i], "°"));
        setText(day(i, "_rain"), fmt(rain[i], " mm", 1));
    }
}

function render(data) {
    var c = data.current || {}, d = data.daily || {};
    if (ok(data.utc_offset_seconds)) utcOffsetSec = data.utc_offset_seconds;
    setText(PATH.location, LOCATION.name);
    setText(PATH.temp, fmt(c.temperature_2m, " °C", 1));
    setText(PATH.condition, describe(c.weather_code));
    var max = d.temperature_2m_max || [], min = d.temperature_2m_min || [], rain = d.precipitation_sum || [];
    setText(PATH.hilo, "H " + fmt(max[0], "°") + " / L " + fmt(min[0], "°"));
    setText(tile("feels"), fmt(c.apparent_temperature, " °C", 1));
    setText(tile("humidity"), fmt(c.relative_humidity_2m, " %"));
    setText(tile("wind"), fmt(c.wind_speed_10m, " km/h"));
    setText(tile("pressure"), fmt(c.pressure_msl, " hPa"));
    setText(tile("precip"), fmt(rain[0], " mm", 1));
    renderHourly(data.hourly || {}, c.time);
    renderDaily(d);
    setText(PATH.updated, "Updated " + (typeof c.time === "string" ? c.time.replace("T", " ") : "--") + " (local time)");
    setText(PATH.status, "Online");
    shown = true;
    paintClock();
}

function handleResponse(res) {
    if (!res || (res.error && res.error !== "Ok") || res.status_code !== 200 || !res.body) {
        log("bad response", res && res.status_code, res && res.error, res && res.error_message);
        showEmpty("Weather service unavailable" + (res && res.status_code ? " (HTTP " + res.status_code + ")" : ""));
        return false;
    }
    try { render(JSON.parse(res.body)); return true; }
    catch (e) { log("parse failed", String(e)); showEmpty("Weather data could not be read"); return false; }
}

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
                                     max_response_size: 32768, retry_count: 1 });
        pending = { id: Number(typeof id === "object" && id !== null ? id.RequestId : id), startedAt: Date.now() };
        setText(PATH.status, "Updating...");
    } catch (e) {
        log("request failed", String(e));
        failed("No network: connect Wi-Fi in Settings");
    }
}

function onHttpEvent(eventName, items) {
    if (!pending || Number(items.RequestId) !== pending.id) return;
    pending = null;
    if (eventName === "RequestCompleted") {
        nextFetchAt = Date.now() + (handleResponse(items.Response) ? REFRESH_MS : RETRY_MS);
    } else {
        var r = items.Response || {};
        log("request", eventName, r.error, r.error_message);
        failed(eventName === "RequestCanceled" ? "Update canceled" : "No network: connect Wi-Fi in Settings");
    }
}

// One periodic timer drives the clock; the weather is fetched when it is due.
function tick() {
    var now = Date.now();
    if (pending && now - pending.startedAt > REQUEST_TIMEOUT_MS) {
        try { http.cancelRequest(pending.id); } catch (e) { /* already finished */ }
        log("request timed out", pending.id);
        failed("No network: connect Wi-Fi in Settings");
    }
    if (!pending && now >= nextFetchAt) startFetch();
    paintClock();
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
    try { callService("SystemGui", "SetBinding", { Path: PICKER, Key: "hidden", Value: visible ? "false" : "true" }); }
    catch (e) { log("picker", String(e)); }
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
    showEmpty("Loading...");
    nextFetchAt = 0;
    tick();
}

globalThis.brookesia_app = {
    on_start: function () {
        loadLocation();
        // The screen JSON already shows "--" everywhere: only the header needs filling here,
        // every SetText is a synchronous GUI round trip and they add up on the panel.
        setText(PATH.location, LOCATION.name);
        setText(PATH.status, "Loading...");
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
        log("action", action);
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
