# Weather Station (ESP-Brookesia JS app)

An English weather app for ESP-Brookesia System Super (LVGL JSON UI + JavaScript, packed as `.bpk`).
It shows current conditions, the next 24 h (temperature bars, rain chance) and a 7-day forecast from [Open-Meteo](https://open-meteo.com) (no API key).
Every value without real data shows `--`; the status line says why (no Wi-Fi, service error).

- Location: `LOCATION` in `src/app/main.js` (default Ho Chi Minh City). Refresh every 15 min, retry every 1 min offline.
- Services: `Http` (`@brookesia/service/http`), `SystemGui.SetText`, `SystemTimer.StartDelayed`.
- Built for the AC-LCD7 S31 board (1024 x 600), works on any System Super target.

```
npm install
npx brookesia build                      # -> dist/net.nubeio.weather.debug.0.2.0.bpk
brookesia-usb --port <USB Serial/JTAG port> install dist/net.nubeio.weather.debug.0.2.0.bpk
```

The layout follows the HarryVienna base station (`weather-station-s31`): it also has the indoor air (SEN66) card and
six wireless sensor slots. This board has neither the sensor nor the receiver, so those cells show `--`.
The screen is generated: edit `tools/gen_screen.py`, then run `python3 tools/gen_screen.py`.
