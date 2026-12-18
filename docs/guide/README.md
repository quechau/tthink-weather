# Build an ESP-Brookesia `.bpk` app locally, run it on a board, and publish it

A hands-on guide with a minimal sample (`sample-hello-counter/`) and a full app (tthink-weather, this repository).
Every screenshot and GIF below was recorded from the Brookesia WASM simulator (1024 x 600 unless noted); every command
output in the evidence boxes was captured on 2026-12-17 / 18 against the AC-LCD7 S31 board (ESP32-S31, System Super
0.8, IDF 6.1).
Full logs: [`evidence/`](evidence/).

| Sample: Hello Counter | tthink-weather |
|---|---|
| ![Hello Counter](img/hello-counter.gif) | ![tthink-weather opening](img/weather-open.gif) |

Contents: [1. How it works](#1-how-a-bpk-app-runs) · [2. Set up](#2-set-up-the-tools) ·
[3. Create the app](#3-create-the-app) · [4. Screen and logic](#4-screen-json-and-javascript) ·
[5. Simulate](#5-run-it-in-the-simulator) · [6. Install on the board](#6-install-on-the-board) ·
[7. Signed release](#7-signed-release) · [8. Publish](#8-publish) · [9. Traps](#9-traps) ·
[10. Several screen sizes](#10-several-screen-sizes) · [References](#references)

---

## 1. How a `.bpk` app runs

```
 your app (.bpk = zip)                              firmware on the board (C++, flashed once)
 ├─ manifest.json   id, name, version, runtime  →  System Super: launcher, gestures, app lifecycle
 ├─ app/app.js      logic (JavaScript)          →  QuickJS runtime ─┐
 ├─ res/screens/*.json  declarative UI          →  GUI interface ───┼─ LVGL (C) draws the panel
 └─ res/images/*.bin    LVGL images             →                   │
                                                   services: Http, SystemGui, SystemCore, Storage, Wifi, SNTP...
```

- The app is **not native code**: QuickJS (a small JavaScript engine in C) runs `app/app.js`. There is no Node.js on
  the device: no `fs`, no `npm` modules at run time. The app talks to the system only through
  `brookesia.call_service_function(service, function, json)`.
- The UI is a JSON document (containers, labels, images, buttons, animations). LVGL renders it, so animations run at
  native speed; JavaScript only changes values ("bindings") and starts animations.
- Installing a `.bpk` needs no firmware flash. That is the point of the format: build, install, run in seconds.

## 2. Set up the tools

Needed once on the PC (Linux shown; Node.js 20 or newer):

```bash
npm install -g esp-brookesia-toolkit        # the `brookesia` CLI: init, build, simulate, release, verify, deploy
pip install brookesia-usb                   # USB Serial/JTAG client: install, call services on the board
brookesia doctor                            # checks Node, the simulator and the CLI
```

In this workspace the toolkit is a local install in `brookesia-tools/` (`npx --prefix brookesia-tools brookesia ...`)
and `brookesia-usb` is `brookesia-tools/venv/bin/brookesia-usb`.

## 3. Create the app

```bash
brookesia init hello-counter          # template js-gui: manifest, main.js, one screen, launcher icon
cd hello-counter
```

Then set your own package id and name in `src/manifest.json` (the id is the app's identity: same id = upgrade, new
id = a second app):

```json
{
  "package": { "id": "com.tthink.hello_counter", "name": { "en": "Hello Counter" }, "version": "0.1.0",
               "visible": true, "systems": ["super"] },
  "runtime": { "type": "JavaScript", "entry": "app/main.js", "resource_dir": "res", "arguments": [] }
}
```

Project layout ([`sample-hello-counter/`](sample-hello-counter/)):

```
brookesia.config.js        build settings (source root, image conversion)
src/manifest.json          package identity + runtime
src/app/main.js            app logic
src/res/root.json          resource index (screens, images, flows)
src/res/screens/main.json  the screen
src/res/flows/main.json    screen flow (which screen opens first)
src/res/images/            launcher icon + images (PNG converted to LVGL .bin at build, or ready .bin files)
```

## 4. Screen JSON and JavaScript

The screen declares nodes. A **binding** connects a property to a key the app can set; an **event** turns a tap into
an action string; **animations** run on mount or on demand. Excerpt of
[`sample-hello-counter/src/res/screens/main.json`](sample-hello-counter/src/res/screens/main.json):

```json
{ "type": "label", "id": "count", "labelProps": { "text": "0" },
  "bindings": { "labelProps.text": "text" } },

{ "type": "button", "id": "tap",
  "events": [
    { "type": "clicked",  "action": "hello.tap" },
    { "type": "pressed",  "effects": [ { "type": "startAnimation", "target": "self", "animationId": "down" } ] },
    { "type": "released", "effects": [ { "type": "startAnimation", "target": "self", "animationId": "up" } ] } ],
  "animations": [
    { "id": "down", "trigger": "manual", "property": "scale", "from": 256, "to": 232, "duration": 90,  "easing": "easeOut" },
    { "id": "up",   "trigger": "manual", "property": "scale", "from": 232, "to": 256, "duration": 240, "easing": "overshoot" } ] }
```

The app subscribes to the action and writes the binding
([`sample-hello-counter/src/app/main.js`](sample-hello-counter/src/app/main.js)):

```js
function gui(fn, params) {
    return JSON.parse(brookesia.call_service_function("SystemGui", fn, JSON.stringify(params), 3000));
}
globalThis.brookesia_app = {
    on_start: function () { gui("SubscribeAction", { Action: "hello.tap" }); show(); return true; },
    on_action: function (action) { if (action === "hello.tap") count += 1; show(); return true; },
    on_stop: function () { return true; }
};
function show() {   // one call updates every bound value
    gui("SetBindings", { Updates: [ { Path: "/main/card/count", Key: "text", Value: String(count) } ] });
}
```

Lifecycle hooks: `on_start`, `on_resume`, `on_timer` (from `SystemTimer.StartPeriodic`), `on_event` (service events,
e.g. `Http.RequestCompleted`), `on_action` (UI actions), `on_stop`.

What tthink-weather adds on top (same building blocks, larger):

| Technique | Where | Result |
|---|---|---|
| Generated screen + path table | `tools/gen_screen.py` → `main.json`, `src/app/ui_paths.js` | 151 nodes, one `SetBindings` per update |
| Async HTTP + service events | `http.requestAsync` + `on_event("Http", "RequestCompleted")` | app opens in about 2 s, never blocks on the network |
| Layered A8 images tinted on screen | `tools/gen_icons.py` | 24 images in 147 KB, each sky layer animates on its own |
| Declarative loops | `"repeat"`, `"playback"` on sun, clouds, rain (`offsetY`), bolt | continuous motion with no JavaScript per frame |
| Data cascade | `ExecuteBatch` of `StartViewAnimation` with growing `delay` | rain bars grow, day columns bounce in one by one |

| Storm | Partly cloudy | Clear night |
|---|---|---|
| ![storm](img/sky-storm.gif) | ![partly cloudy](img/sky-sun.gif) | ![night](img/sky-night.gif) |

## 5. Run it in the simulator

```bash
brookesia build                                                  # -> dist/<id>.debug.<version>.bpk
brookesia simulate --package dist/com.tthink.hello_counter.debug.0.1.0.bpk --resolution 1024x600
```

The simulator is the real System Super compiled to WebAssembly: launcher, gestures and services behave as on the
board. It has no network, so tthink-weather shows `--` there; the weather GIFs in this guide come from a preview
build that renders a saved Open-Meteo answer (that build is never installed).

| Launcher (app installed) | City picker | 1280 x 800 (layout L, centred) |
|---|---|---|
| ![launcher](img/launcher.png) | ![picker](img/weather-picker.gif) | ![1280 x 800](img/layout-l-1280x800.png) |

Evidence, [`evidence/01-build.txt`](evidence/01-build.txt):

```
[brookesia] pipeline: pack
Packed: .../sample-hello-counter/dist/com.tthink.hello_counter.debug.0.1.0.bpk (GUI backend: lvgl)
[brookesia] ✓ build success: 35ms
```

## 6. Install on the board

Connect the board's USB Serial/JTAG port, then:

```bash
brookesia-usb --port /dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_<MAC>-if00 \
    install dist/com.tthink.hello_counter.release.0.1.0.bpk
brookesia-usb --port <port> call SystemCore ListApps          # find the app_id
brookesia-usb --port <port> call SystemCore StartApp '{"AppId":15}'
```

Evidence, [`evidence/03-install.txt`](evidence/03-install.txt) and [`evidence/04-run.txt`](evidence/04-run.txt):

```
{ "op": "done", "ok": true, "size": 21460,
  "sha256": "897ec051685bcb9c0f2e8f976f586cd02b10be92c02a6c5e829deb8f9e43fd06" }
GetActiveApp -> "id": "com.tthink.hello_counter", "name": "Hello Counter", "version": "0.1.0", "state": "Running"
```

tthink-weather, [`evidence/07-install-weather.txt`](evidence/07-install-weather.txt) and
[`evidence/08-run-weather.txt`](evidence/08-run-weather.txt): installed, `"id": "com.tthink.weather"`,
`"name": "tthink-weather"`, `"state": "Running"`.

## 7. Signed release

```bash
brookesia sign init      # once: sign/private.pem + sign/public.pem; keep sign/ out of git, back the private key up
brookesia release        # -> dist/<id>.release.<version>.bpk with META-INF/hash.json + signature.sig
brookesia verify         # RSA-PSS-SHA256 signature + SHA-256 of every file
```

Evidence, [`evidence/05-verify-weather.txt`](evidence/05-verify-weather.txt):

```
$ npx brookesia verify   # tthink-weather release
Verified OK (META-INF release signature + member SHA-256 match .bpk)
$ sha256sum dist/com.tthink.weather.release.0.4.0.bpk
c2eac360b02a5aada8fce05732552e900c8ee2599f4c70eb4f986093f092614d  dist/com.tthink.weather.release.0.4.0.bpk
$ npx brookesia verify --package tampered.bpk   # app/app.js changed after signing
[brookesia] error: Content mismatch for app/app.js: package was modified after signing
```

Share the release `.bpk` with the public key (`docs/release-signing-public.pem`); the receiver runs
`brookesia verify --package <file>`. Note: System Super 0.8 installs a package **without** checking its signature
(the firmware has `verify_app_package_release()`, nothing calls it), so the check is the receiver's.
Every later version must be signed with the same private key.

## 8. Publish

Three ways to get an app to users, from simplest:

| Way | How | Who can install |
|---|---|---|
| Direct file | Send the signed `.bpk` + public key; install with `brookesia-usb install` (or `brookesia deploy`) | anyone with the file and a USB cable |
| Your own store | Host the same API as the Espressif store (`index.json`, `apps/<id>/versions/<v>/metadata.json`, the package download) and build the firmware with `CONFIG_BROOKESIA_APP_STORE_SERVER_ROOT_URL` pointing at it | devices running that firmware |
| Espressif App Store | Request a listing from the ESP-Brookesia team (GitHub issue or discussion) | every System Super device with Wi-Fi |

State of the Espressif App Store on 2026-12-17, [`evidence/06-store-index.txt`](evidence/06-store-index.txt):
nine apps, all Espressif's own (`brookesia.general.*`, including a `brookesia.general.weather` 0.2.0); the web site has
home, app detail and search pages only, with no developer sign-up or upload. The docs describe an "Upload & Publish"
step in the app ecosystem but no third-party process yet, so a listing starts with a request to the maintainers.
The request for tthink-weather is drafted in [`../espressif-app-store-proposal.md`](../espressif-app-store-proposal.md).

Checklist before requesting a listing:

- [ ] Package id in your own namespace (`com.<company>.<app>`), version bumped for every upload.
- [ ] Release build signed, `brookesia verify` passes, private key backed up.
- [ ] Runs in the simulator at the resolutions you claim (the store's devices include 480 x 480 and 1024 x 600).
- [ ] Every value without data shows a placeholder; the app works offline without errors.
- [ ] Third-party data terms checked (Open-Meteo is free for non-commercial use, with attribution).
- [ ] Screenshots / GIF, a short description, author contact and licence ready.

## 9. Traps

| Symptom | Cause | Fix |
|---|---|---|
| App fails to start: "Field 'src' must use '${image.<id>}'" | bare image id in screen JSON | `"src": "${image.sky_sun}"` (but `SetViewSrc` takes the bare id) |
| "Cannot defer GUI batch with synchronous result commands while LVGL is rendering" | `ExecuteBatch` with `SetViewSrc` / `StartViewAnimation` from `on_action` | send only `SetBindings` from actions; start animations from events or timers |
| A button is white | no `bgColor` on a button: theme default | always set `bgColor` (colours are `#RRGGBB`, no alpha) |
| A page does not scroll | container with `clickable: false` never receives the drag | the scrollable container must be clickable |
| Swipe up from the bottom closes the app (white launcher) | System Super's bottom gesture | expected; scroll from the middle of the screen |
| Taps in the top ~60 px do nothing | Super's swipe zone | no buttons there |
| Install fails "No space left on device" | LittleFS full (install needs room for unpack + the old copy) | uninstall the old copy (`SystemCore.UninstallApp`), clear the App Store cache, keep JSON compact |
| `brookesia-usb` replies "request_id has already been used" | a killed session is still open on the device | wait 30 s or reset the board |
| Install fails although the package is small | LittleFS gives every file over ~512 B at least one 4 KB block | count blocks, not bytes: fewer files, images under 4 KB where cheap (see section 10) |
| "Failed to evaluate expression ... Missing ')'" in a variant `when` | the expression parser has no parentheses | write ranges out in full; `&&` binds tighter than `\|\|` |
| "Invalid enum value for field 'align': top" | align names are `topLeft`, `topMid`, `topRight`, `leftMid`, `center`, ... | use `topMid` |
| A rotating image with a soft edge shows a dark ring | LVGL rotates the half-transparent pixels of an A8 image badly | do not rotate glows; draw them with `shadowWidth` / `shadowColor` on a round container |
| HTTP stays "TimeSyncing" | SNTP server unreachable on the network | `SNTP.SetServers ["time.google.com", ...]` |

## 10. Several screen sizes

One `.bpk` goes to every device; the device picks the layout when the app opens. The firmware knows its panel size
from the board descriptor (`h_res` / `v_res`), LVGL reports it, and the GUI parser exposes it as `${env.widthDp}`,
`${env.heightDp}` (also `widthPx`, `heightPx`, `density`, `fontScale`). `res/root.json` lists `variants`; the parser
loads the assets of every variant whose `when` is true. The store has no per-device field: its index lists one
package per version.

![tthink-weather 0.5.0 at three sizes](img/layouts.png)

tthink-weather 0.5.0 ([`evidence/09-multi-resolution.txt`](evidence/09-multi-resolution.txt)):

```json
{
  "assets": ["images/launcher.json", "flows/main.json", "screens/main.json"],
  "variants": [
    { "when": "${expr(${env.widthDp} >= 1000dp && ${env.heightDp} >= 560dp)}",
      "assets": ["constants/L.json", "images/full.json"] },
    { "when": "${expr(${env.widthDp} >= 780dp && ${env.heightDp} >= 460dp && ${env.widthDp} < 1000dp || ...)}",
      "assets": ["constants/M.json", "images/small.json"] },
    { "when": "${expr(${env.widthDp} < 780dp || ${env.heightDp} < 460dp)}",
      "assets": ["constants/S.json", "images/small.json"] }
  ]
}
```

| Screen | Layout | Seen in the simulator |
|---|---|---|
| 1024 x 600 and larger (1280 x 800: centred) | L: hero + 3 x 2 tiles, chart and 7 days below | `[weather] layout L` |
| 800 x 480 (ESP32-S31-Korvo-1) | M: L scaled by 0.78, small images | `[weather] layout M` |
| 480 x 480, 720 x 720 (centred) | S: one scrolling column | `[weather] layout S` |

![480 x 480: top, scrolled, city picker](img/layout-s-480.png)

How it is built, and what it costs on the device:

- **One screen file, many layouts.** `tools/gen_screen.py` builds the tree once per layout, then merges them: a value
  that differs between layouts becomes `${constant.g.<key>}`, and each variant loads a 2 KB constants file with the
  values. Three separate screen files took 3 x 76 KB; the merged one is 64 KB + 3 x 2 KB.
- **Images are not scaled at run time** (software scaling is slow on the ESP32-S31). `tools/gen_icons.py` writes a
  full set and a 0.78 set with the same image ids (`images/full.json`, `images/small.json`); a variant loads one.
- **Count LittleFS blocks, not bytes.** Each file over ~512 B takes at least one 4 KB block. The first 0.5.0 build
  needed ~590 KB of blocks and failed to install on a board where 0.4.0 (~330 KB) fitted
  ([`evidence/10-install-0.5.0.txt`](evidence/10-install-0.5.0.txt)). Fixes: merged screen, day icons as opaque
  RGB565 (44 x 42 = 3.7 KB, one block instead of two), one 28 px tile-icon set for every layout, the sun glow drawn
  as a shadowed circle instead of an image. Result: 92 files, 376 KB of blocks, 61 KB package.
- **The JS reads the layout** with `SystemGui.GetConstant {"Path": "tthink.layout"}` and falls back to
  `SystemGui.GetViewFrame {"Path": "/main"}` with the same ranges; the per-layout geometry (chart, bars, sky
  positions) is generated into `src/app/ui_paths.js`.
- Test every size you claim: `brookesia simulate --package <bpk> --resolution 800x480`, `480x480`, and one size
  that matches no exact layout (for example `1280x800`).

## References

- ESP-Brookesia repository: <https://github.com/espressif/esp-brookesia> · issues:
  <https://github.com/espressif/esp-brookesia/issues> · discussions: <https://github.com/espressif/esp-brookesia/discussions>
- Documentation home: <https://docs.espressif.com/projects/esp-brookesia/en/latest/>
- Getting started: <https://docs.espressif.com/projects/esp-brookesia/en/latest/getting_started.html>
- `brookesia` CLI (init, build, simulate, release, verify, deploy):
  <https://docs.espressif.com/projects/esp-brookesia/en/latest/system/toolkit.html>
- JavaScript runtime: <https://docs.espressif.com/projects/esp-brookesia/en/latest/runtime/js.html>
- App Store component: <https://docs.espressif.com/projects/esp-brookesia/en/latest/app/store.html>
- App Dev Plugin (MCP for agent IDEs): <https://docs.espressif.com/projects/esp-brookesia/en/latest/plugin.html>
- Brookesia App Store (web): <https://brookesia-app-store.espressif.com/> · index API:
  <https://brookesia-app-store.espressif.com/api/v1/index.json>
- Open-Meteo terms: <https://open-meteo.com/en/terms>
