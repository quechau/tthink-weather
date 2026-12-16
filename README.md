# Weather Station (ESP-Brookesia JS app)

An English weather app for ESP-Brookesia System Super (LVGL JSON UI + JavaScript, packed as `.bpk`).
It shows current conditions, the next 24 h (temperature bars, rain chance) and a 7-day forecast from [Open-Meteo](https://open-meteo.com) (no API key).
Every value without real data shows `--`; the status line says why (no Wi-Fi, service error).

- Location: tap **Change location** and pick one of 12 cities (list `CITIES` in `src/app/main.js` and
  `tools/gen_screen.py`, same order). The choice is saved in the app's own storage (`AppFiles/location.json`).
  Default Ho Chi Minh City. Refresh every 15 min, retry every 1 min offline.
- Networking is asynchronous: `Http.RequestAsync` + the `RequestCompleted` / `RequestFailed` events, so the app
  opens at once (about 2 s on the S31 panel, was 26 s with the blocking request) and a request that never
  answers is cancelled after 20 s.
- Services: `Http` (`@brookesia/service/http`), `SystemGui` (SetText, SetValue, SetBinding, SubscribeAction),
  `SystemTimer.StartPeriodic`, `SystemCore.StorageRead/StorageWrite`.
- Built for the AC-LCD7 S31 board (1024 x 600), works on any System Super target.

```
npm install
npx brookesia build                      # -> dist/net.nubeio.weather.debug.0.3.0.bpk
brookesia-usb --port <USB Serial/JTAG port> install dist/net.nubeio.weather.debug.0.3.0.bpk
```

The layout follows the HarryVienna base station (`weather-station-s31`): it also has the indoor air (SEN66) card and
six wireless sensor slots. This board has neither the sensor nor the receiver, so those cells show `--`.
The screen is generated: edit `tools/gen_screen.py`, then run `python3 tools/gen_screen.py`.

Traps:

- Do not put buttons in the top ~60 px of the screen: System Super keeps that strip for its swipe gesture and a tap
  there never reaches the app.
- Labels inside a button need `commonProps.clickable: false`, and a `progressBar` needs
  `partStyles.indicator.bgColor` or the fill is invisible.
- The default font has no `µ`; units use `ug/m³`.
- Preview without a board: `npx brookesia simulate --package dist/<bpk> --resolution 1024x600`.
