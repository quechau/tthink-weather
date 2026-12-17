# tthink-weather (ESP-Brookesia JS app)

An English weather app for ESP-Brookesia System Super (LVGL JSON UI + JavaScript, packed as `.bpk`), package id
`com.tthink.weather`. Data from [Open-Meteo](https://open-meteo.com) (no API key). Every value without real data
shows `--`; the status pill says why (Live / Updating / Offline / Service error).

Screen (1024 x 600, one page, scroll for the rest):

- Hero card: animated sky for the current weather (sun spinning with a breathing glow, moon at night, drifting
  clouds, falling rain or snow, flashing bolt, fog), temperature, condition, high / low, rain today; the card colour
  follows the sky (clear, cloudy, rain, storm, night...).
- Six tiles: feels like, humidity (bar), wind and direction, UV index (max today, coloured level), pressure,
  sunrise / sunset.
- Next 24 h: temperature line chart (2 h steps) with value labels, a pulsing "now" dot and rain-chance bars.
- 7-day forecast: icon, high / low and a range bar on the week's scale.
- Below the fold: indoor air (SEN66) and six wireless sensor slots from the HarryVienna base station layout; this
  board has neither, so they show `--`.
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
- Built for the AC-LCD7 S31 board (1024 x 600), works on any System Super target.

```
npm install
npx brookesia build                      # -> dist/com.tthink.weather.debug.0.4.0.bpk
brookesia-usb --port <USB Serial/JTAG port> install dist/com.tthink.weather.debug.0.4.0.bpk
```

The layout follows the HarryVienna base station (`weather-station-s31`): it also has the indoor air (SEN66) card and
six wireless sensor slots. This board has neither the sensor nor the receiver, so those cells show `--`.
The screen and images are generated: `python3 tools/gen_icons.py` (images as LVGL binaries: A8 masks tinted by the
screen for the sky layers and tile icons, RGB565A8 for the day icons and launcher icon) then
`python3 tools/gen_screen.py` (screen JSON plus `src/app/ui_paths.js`, the node id -> path table the app uses).
Every run-time value is a binding, so one `SetBindings` call updates the whole screen.

Release (signed, to share the `.bpk` directly):

```
npx brookesia sign init      # once: sign/private.pem (git-ignored, back it up) + sign/public.pem
npx brookesia release        # -> dist/com.tthink.weather.release.0.4.0.bpk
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
- Preview without a board: `npx brookesia simulate --package dist/<bpk> --resolution 1024x600`.
- Image `src` in screen JSON must be `${image.<id>}`; `SetViewSrc` takes the bare id.
- `ExecuteBatch` with commands that return results (`SetViewSrc`, `StartViewAnimation`) fails from an action
  handler while LVGL renders ("Cannot defer GUI batch"): actions only send bindings.
- Colours are `#RRGGBB` only (no alpha); a button without `bgColor` gets the theme's white.
- Full-screen gradients band in RGB565; keep them to cards.
- LittleFS: an install needs about 450 KB free (unpack + copy of the old app); a 196 KB indented screen JSON failed
  to write, so the generator writes it compact (76 KB). If an install fails for space, clear
  `/littlefs/apps/brookesia.general.app_store/cache/apps` or uninstall the old copy first (`SystemCore.UninstallApp`).
- The simulator has no network: to preview with data, build a copy whose `startFetch` renders a saved Open-Meteo
  answer (never install that copy).

## Licence

Apache-2.0 (see `LICENSE`), © 2026 tthink. Weather data from Open-Meteo.com (CC BY 4.0, free for non-commercial use).
The build-and-publish guide with a sample app is in `docs/guide/README.md`.
