# tthink-weather (ESP-Brookesia JS app)

An English weather app for ESP-Brookesia System Super (LVGL JSON UI + JavaScript, packed as `.bpk`), package id
`com.tthink.weather`. Data from [Open-Meteo](https://open-meteo.com) (no API key). Every value without real data
shows `--`; the status pill says why (Live / Updating / Offline / Service error).

One package for three screen classes, picked by the device when the app opens (`res/root.json` variants):
1024 x 600 and larger (layout L), 800 x 480 (M, e.g. ESP32-S31-Korvo-1), 480 x 480 class (S, one scrolling column).
See [docs/guide/README.md section 10](docs/guide/README.md#10-several-screen-sizes).

![layouts](docs/guide/img/layouts.png)

Screen:

- Hero card: animated sky for the current weather (sun spinning over a breathing glow, moon at night, drifting
  clouds, falling rain or snow, flashing bolt, fog), temperature, condition, high / low, rain today; the card colour
  follows the sky (clear, cloudy, rain, storm, night...).
- Six tiles: feels like, humidity (bar), wind and direction, UV index (max today, coloured level), pressure,
  sunrise / sunset.
- Next 24 h: temperature line chart (2 h steps) with value labels, a pulsing "now" dot and rain-chance bars.
- 7-day forecast: icon, high / low and a range bar on the week's scale; the Open-Meteo attribution in its corner.
- Motion: cards slide in on open; when data arrives the rain bars grow, the hour labels rise and the day columns
  bounce in one after the other; buttons shrink on press and spring back; the city picker slides up.

- Location: tap **Change location** and pick one of 12 cities (list `CITIES` in `src/app/main.js` and
  `tools/gen_screen.py`, same order). The choice is saved in the app's own storage (`AppFiles/location.json`).
  Default Ho Chi Minh City. Refresh every 15 min, retry every 1 min offline.
- Networking is asynchronous: `Http.RequestAsync` + the `RequestCompleted` / `RequestFailed` events, so the app
  opens at once (about 2 s on the S31 panel, was 26 s with the blocking request) and a request that never
  answers is cancelled after 20 s.
- Services: `Http` (`@brookesia/service/http`), `SystemGui` (SetBindings, ExecuteBatch with SetViewSrc and
  StartViewAnimation, SubscribeAction),
  `SystemTimer.StartPeriodic`, `SystemCore.StorageRead/StorageWrite`.
- Tested on the AC-LCD7 S31 board (1024 x 600) and in the simulator at 1024 x 600, 800 x 480, 480 x 480,
  720 x 720 and 1280 x 800.

```
npm install
npx brookesia build                      # -> dist/com.tthink.weather.debug.0.5.0.bpk
brookesia-usb --port <USB Serial/JTAG port> install dist/com.tthink.weather.debug.0.5.0.bpk
```

The screen and images are generated: `python3 tools/gen_icons.py` (images as LVGL binaries: A8 masks tinted by the
screen for the sky layers and tile icons, opaque RGB565 for the day icons, RGB565A8 for the launcher icon; a full set
and a 0.78 set with the same ids) then `python3 tools/gen_screen.py` (one screen JSON whose layout-dependent values
are `${constant.g.*}`, one constants file per layout, `root.json`, and `src/app/ui_paths.js` with the node id -> path
table and per-layout geometry the app uses). Do not edit the generated files by hand.
Every run-time value is a binding, so one `SetBindings` call updates the whole screen.

Release (signed, to share the `.bpk` directly):

```
npx brookesia sign init      # once: sign/private.pem (git-ignored, back it up) + sign/public.pem
npx brookesia release        # -> dist/com.tthink.weather.release.0.5.0.bpk
npx brookesia verify         # checks the signature and every file hash
```

The public key is in `docs/release-signing-public.pem`; a recipient checks a package with `brookesia verify`.
System Super installs a `.bpk` without checking the signature, so the check is the recipient's.
The App Store submission draft is `docs/espressif-app-store-proposal.md`.

Traps:

- Do not put buttons in the top ~60 px of the screen: System Super keeps that strip for its swipe gesture and a tap
  there never reaches the app.
- Labels inside a button need `commonProps.clickable: false`, and a `progressBar` needs
  `partStyles.indicator.bgColor` or the fill is invisible.
- The default font has no `µ`; units use `ug/m³`.
- Preview without a board: `npx brookesia simulate --package dist/<bpk> --resolution 1024x600` (also `800x480`,
  `480x480`).
- `when` expressions have no parentheses (`&&` binds tighter than `||`); `align` has no `top`, use `topMid`.
- Do not rotate an A8 image with soft edges: LVGL draws a dark ring. The sun glow is a round container with
  `shadowWidth` / `shadowColor`.
- Image `src` in screen JSON must be `${image.<id>}`; `SetViewSrc` takes the bare id.
- `ExecuteBatch` with commands that return results (`SetViewSrc`, `StartViewAnimation`) fails from an action
  handler while LVGL renders ("Cannot defer GUI batch"): actions only send bindings.
- Colours are `#RRGGBB` only (no alpha); a button without `bgColor` gets the theme's white.
- Full-screen gradients band in RGB565; keep them to cards.
- LittleFS: every file over ~512 B takes at least one 4 KB block; 0.5.0 is 92 files, 376 KB of blocks. An install
  over an old copy needs room for both. A 196 KB indented screen JSON failed to write, so the generator writes it
  compact (64 KB). If an install fails for space, clear
  `/littlefs/apps/brookesia.general.app_store/cache/apps` or uninstall the old copy first (`SystemCore.UninstallApp`).
- The simulator has no network: to preview with data, build a copy whose `startFetch` renders a saved Open-Meteo
  answer (never install that copy).

## Licence

Apache-2.0 (see `LICENSE`), © 2026 tthink. Weather data from Open-Meteo.com (CC BY 4.0, free for non-commercial use).
The build-and-publish guide with a sample app is in `docs/guide/README.md`.
