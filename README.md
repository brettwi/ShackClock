# ShackClock

A free, full-screen ham radio shack dashboard for Windows, in the style of HamClock. It
shows big UTC and local clocks, live solar indices, an azimuthal great-circle map
centered on your station with the gray line and an HF propagation overlay, band
conditions, the NCDXF beacon schedule, and live DX cluster spots.

![ShackClock](docs/layout.png)

## Download

**[Download ShackClock-Setup.exe](https://github.com/brettwi/ShackClock/releases/latest/download/ShackClock-Setup.exe)**
(Windows 10/11, 64-bit, about 37 MB). All versions are on the
[Releases page](https://github.com/brettwi/ShackClock/releases).

## Install and run

1. Double-click **ShackClock-Setup.exe**. If Windows shows "Windows protected your PC",
   click **More info**, then **Run anyway**. (ShackClock is free and isn't signed with a
   paid certificate.)
2. Click **Next** through the wizard and then **Install**. No administrator password is
   needed. Leave **Launch ShackClock now** ticked and click **Finish**.
3. On first run a **Settings** window asks for your callsign and location (Maidenhead grid
   or latitude/longitude). Click **Save** and the dashboard opens full screen.
4. To change anything later, right-click the dashboard and choose **Settings...**, press
   **S**, or click your callsign (top left). Press **F1** for the built-in Help manual,
   which is also in the Start menu as **ShackClock Help**.

Settings, the log and the cached country file are kept per Windows user in
`%APPDATA%\ShackClock`. To uninstall, use Windows **Settings > Apps > Installed apps >
ShackClock > Uninstall**. It asks whether to keep your settings.

## Settings

| Tab | What you can set |
|---|---|
| Station | Callsign; location as a 4- or 6-character grid square **or** decimal lat/lon (live preview of the other form); location name; time zone (Windows local time, or any IANA zone) |
| Display | Which monitor (lists every connected screen with resolution and refresh rate; **Identify monitors** flashes a number on each), full screen or window size, font, callsign colors, 12/24-hour local clock, kilometers or miles, night-dim level |
| DX Cluster | One of 11 public clusters (verified reachable), or a custom host and port; optional fallback to the others if yours is down; login call; commands sent after login (e.g. `set/noft8`); number of spots kept; **Test connection** |
| Propagation | TX power, dipole height, mode (SSB, CW, FT8), local noise level, start-up band, 90-day-mean flux option, NOAA refresh interval |

Changes apply as soon as you click Save; there's no need to restart.

Preset clusters: VE7CC, W3LPL, NC7J, WA9PIE, W1NR, DXFun, DB0SUE, GB7DJK, DXSpider UK,
and the Reverse Beacon Network (CW/RTTY and FT8/FT4 skimmer feeds).

## Keys and mouse

| Input | Action |
|---|---|
| Right-click | Menu: Settings, Help, full screen, night dim, overlay, About, Quit |
| `F1` | Help manual |
| `S` | Settings |
| `1`–`9` | Overlay band 160, 80, 40, 30, 20, 17, 15, 12, 10 m |
| `P` | Overlay on/off |
| `D` | Night dim (dark-room mode) |
| `F11` / `Esc` | Toggle / leave full screen |
| `Q` | Quit |
| Click a spot | Make it the DX target (draws the great-circle path) |
| Click the map | Make that point the DX target |
| Click the DX Cluster header | All bands, or the selected band only |

Until you pick a target, the DX panel follows the newest spot.

Command-line options (for shortcuts or testing): `--windowed [--size 1600x900]`,
`--screen N` (0-based, this run only), `--band 15m`, `--no-overlay`,
`--screenshot out.png --after 20`.

## Panels

| Panel | Shows | Source | Refresh |
|---|---|---|---|
| Call sign | Your call (click for Settings) | settings | — |
| Clock | Large UTC and local time | PC clock | every second, on the second |
| Solar / Geomagnetic | SFI, sunspot number, A, Kp, 30-day SFI and 3-day Kp plots | NOAA SWPC | 5 min (adjustable) |
| HF Band Conditions | 160–10 m Day/Night rating + "Now": % of the globe at ≥ 50 % reliability | model + NOAA | on solar update and hourly |
| NCDXF Beacons | Beacon on each band now and next, 10 s slot countdown | UTC schedule | 1 s |
| DX | Target entity, short/long path bearing and distance, sun times, spot info | cluster + cty.dat | on change |
| DE | Call, grid, lat/lon, sunrise/sunset (UTC and local), countdown, sun elevation | built-in astronomy | 5 s |
| Propagation Map | Band selector, legend, station/model info | — | — |
| Map | Azimuthal-equidistant world centered on your station: gray line, reliability overlay, spots, beacons, subsolar point, DE→DX path | built-in | gray line 1 min, overlay hourly and on band change |
| DX Cluster | Live spots, colored by band | telnet DX cluster | live |

## Data sources

* **NOAA SWPC** (live): `products/summary/10cm-flux.json`, `json/f107_cm_flux.json`,
  `json/solar-cycle/swpc_observed_ssn.json`, `text/daily-geomagnetic-indices.txt`,
  `json/planetary_k_index_1m.json`, `text/daily-solar-indices.txt`,
  `products/noaa-planetary-k-index.json`. (The older `solar-geophysical-data.json` returns
  404.) If a fetch fails, the panel keeps the last values and lists what's missing.
* **DX cluster** over telnet. After login the app sends `sh/dx 30` to fill the list.
* **cty.dat** (AD1C, country-files.com): callsign → country and map position, downloaded
  weekly.
* **Propagation**: VOACAP Online (voacap.com) has no public API, so ShackClock uses a
  built-in model in the spirit of ITU-R P.533 / VOACAP: F2 MUF at the path control
  points from live solar flux and sun angle, D-layer absorption, spreading loss, auroral
  loss at high Kp, a horizontal dipole at both ends, man-made noise, and the mode's
  required SNR. Reliability = P(below the day-to-day MUF) × P(SNR above required). It
  shows the right shape (gray line, day/night, skip zones, band openings), not VOACAP's
  exact percentages.

## Build from source

Requires Python 3.11 or newer on Windows.

```powershell
cd ShackClock
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py                 # run from source
.\.venv\Scripts\python.exe -m unittest discover -s tests -t .
winget install JRSoftware.InnoSetup                        # once, for the installer
powershell -ExecutionPolicy Bypass -File .\build.ps1       # makes the installer
```

`build.ps1` installs PyInstaller, draws the icon (`tools/make_icon.py`), runs the tests,
builds the program folder `dist\ShackClock\` (fonts, map data, help manual and time-zone
database inside), and wraps it with Inno Setup (`installer/ShackClock.iss`) into
`dist\ShackClock-Setup-<version>.exe`. The version number lives in
`shackclock/config.py` (`APP_VERSION`) and `tools/version_info.txt`.

The help manual is `docs/manual/index.html`; regenerate its screenshots with
`python tools/manual_shots.py --login YOURCALL` (they show the example station N0CALL).

## Code layout

Each panel is its own class in `shackclock/panels/` and depends only on the shared
`DataHub` (`shackclock/datahub.py`). The layout is a list of rectangles on a 1920x1080
design grid in `shackclock/app.py` (`LAYOUT`) and scales to any window. To remove a
panel, delete its line; to add one, subclass `Panel`, implement `paint_body()`, and give
it a rectangle. Settings live in `shackclock/config.py` (defaults, presets) and
`shackclock/settings_dialog.py` (the dialog).

## Author and feedback

ShackClock is written by Brett Williams, WA6SXU. Questions, bug reports and ideas:
[WA6SXU@ARRL.NET](mailto:WA6SXU@ARRL.NET).

## License

ShackClock is free software under the GNU General Public License v3 (see `LICENSE`). You
may use, copy, share and modify it; if you distribute a modified version, share its source
under the same license. It is provided "as is", without warranty of any kind, including
fitness for a particular purpose.

## Credits

* Map: Natural Earth 1:50m countries (public domain).
* Font: GNU FreeFont FreeSans (GPL with font exception, `fonts/COPYING-FreeFont.txt`).
* Country data: AD1C cty.dat, downloaded at run time.
* Solar data: NOAA Space Weather Prediction Center.
* GUI: PyQt5 / Qt 5.15.

Inspired by HamClock's layout and colors. ShackClock is an independent program and shares
no code or artwork with HamClock.
