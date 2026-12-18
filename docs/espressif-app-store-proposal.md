# Proposal: list tthink-weather in the ESP-Brookesia App Store

Draft for the ESP-Brookesia maintainers (for example as a GitHub issue on espressif/esp-brookesia).
Sent on 2026-12-17 as https://github.com/espressif/esp-brookesia/issues/121 (images embedded from this repo).
Since then: 0.5.0 (2026-12-18) supports 1024 x 600, 800 x 480 and 480 x 480 class screens in one package
(question 4 of the issue); the text below is the request as sent.

---

**Title:** Third-party app submission: tthink-weather (JavaScript weather app for System Super)

Hello ESP-Brookesia team,

We have built a weather app for ESP-Brookesia System Super and would like to offer it for the Brookesia App Store
(`brookesia-app-store.espressif.com`). The store currently lists only `brookesia.general.*` apps and the web site has
no upload page, so we would like to ask how third-party developers can submit an app.

## The app

| | |
|---|---|
| Name | tthink-weather |
| Package id | `com.tthink.weather` |
| Version | 0.4.0 |
| Runtime | JavaScript (QuickJS), LVGL JSON UI, no native code |
| System | `super` |
| Services | `Http`, `SystemGui`, `SystemCore` (StorageRead / StorageWrite), `SystemTimer` |
| Package | 47.7 KB `.bpk` (sha256 `c2eac360...614d`), release build signed (RSA-PSS-SHA256, META-INF), `brookesia verify` passes |
| On-device footprint | about 450 KB of LittleFS during install, about 330 KB once installed |
| Data source | Open-Meteo forecast API, no API key |
| Author / contact | tthink (GitHub @quechau) |
| Licence | Apache-2.0 |
| Source | https://github.com/quechau/tthink-weather |

What it shows:

- Current conditions with an animated sky that follows the weather and day or night (sun, moon, clouds, rain, snow,
  storm, fog), temperature, high / low and today's rain.
- Feels like, humidity, wind and direction, UV index (max today), pressure, sunrise and sunset.
- Next 24 hours: temperature line chart with rain-chance bars.
- 7-day forecast with temperature range bars.
- A location picker (12 cities); the choice is stored in the app's own storage.
- Every value without data shows `--`, and a status pill says Live, Updating or Offline.

How it is built: the screen is generated JSON with bindings, so each update is one `SystemGui.SetBindings` call;
entrance and data animations use declarative `animations` plus `StartViewAnimation` in one `ExecuteBatch`.
Network requests are asynchronous (`Http.RequestAsync` and its events), so the app opens in about 2 s.

The store already lists `brookesia.general.weather`; tthink-weather differs by its full-screen 1024 x 600 dashboard
(hourly chart, 7-day range bars, UV / sunrise / wind direction), animated sky layers and the city picker.

Tested on: a 1024 x 600 RGB panel with ESP32-S31 (ESP-IDF 6.1, System Super 0.8 from master), and the WASM simulator
at 1024 x 600. Screenshots and recordings: attach `docs/guide/img/weather-open.gif`, `sky-storm.gif`,
`weather-picker.gif` and `dashboard.png`; install and verify logs are in `docs/guide/evidence/`.

## Questions

1. Is the App Store open to third-party apps, and what is the submission process (repository PR, upload, review)?
2. Which package id namespace should a third-party app use?
3. Release signing: should we sign with our own key (public key attached as `release-signing-public.pem`), or does
   the store re-sign packages? On our build, System Super installs a `.bpk` without calling
   `verify_app_package_release()`; is signature verification at install planned?
4. Screen sizes: the layout targets 1024 x 600 today. Which resolutions does the store expect an app to support
   (for example 480 x 480 and 800 x 480 variants through `root.json`)?
5. Network data: the app uses the free Open-Meteo API, which Open-Meteo allows for non-commercial use with
   attribution (shown in the app). Is that acceptable for a store listing?

## Notes from building it (offered as feedback)

- `ExecuteBatch` with `SetViewSrc` or `StartViewAnimation` fails from an action handler while LVGL renders
  ("Cannot defer GUI batch with synchronous result commands"); plain `SetBindings` works there.
- A 196 KB indented screen JSON failed to write during install on a 5 MB LittleFS that had about 470 KB free; the
  compact 76 KB file installs. Installing over an existing copy needs room for both.
- The App Store download cache (`/littlefs/apps/brookesia.general.app_store/cache/apps`) is not cleaned up and filled
  the partition on our board.
- Flappy Bird 0.3.0 sizes itself 360 px on any screen that is not 480 x 480; a 1024 x 600 variant (`playfieldSize`
  600dp) fixes it. We can share the patch if useful.

Thank you,
tthink

---

## Before sending (for the owner)

- Done: author, licence and public source filled.
- Check the Open-Meteo terms for the intended use (non-commercial is free; commercial use needs their paid plan).
- Done: the issue embeds the GIFs / screenshots from `docs/guide/img/`.
- The private signing key is `sign/private.pem` in this folder (git-ignored). Back it up: every later version must be
  signed with the same key, or users cannot tell the new package comes from the same author.
