"""Configuration: built-in defaults merged with the user's settings file.

* Read-only resources (fonts, map data) live next to the code, or inside the PyInstaller
  bundle when running as ShackClock.exe.
* Per-user files (settings, cache, log) live in %APPDATA%\\ShackClock, so the .exe can sit
  anywhere (even a read-only folder) and every Windows user gets their own settings.

Everything here is editable from the Settings dialog (right-click > Settings, or key S).
"""
from __future__ import annotations

import copy
import json
import logging
import os
import re
import sys
from pathlib import Path

log = logging.getLogger(__name__)

APP_NAME = "ShackClock"
APP_VERSION = "1.2.0"
APP_AUTHOR = "Brett Williams, WA6SXU"
APP_FEEDBACK = "WA6SXU@ARRL.NET"

if getattr(sys, "frozen", False):
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
else:
    RESOURCE_DIR = Path(__file__).resolve().parent.parent
ROOT = RESOURCE_DIR  # backward-compatible name used by older modules

USER_DIR = Path(os.environ.get("APPDATA", Path.home())) / APP_NAME
CONFIG_PATH = USER_DIR / "config.json"
CACHE_DIR = USER_DIR / "cache"
LOG_PATH = USER_DIR / "shackclock.log"

# Public DX clusters, all checked reachable with a login prompt on 2026-11-27.
CLUSTER_PRESETS: list[tuple[str, str, int]] = [
    ("VE7CC (CC Cluster, BC Canada)", "dxc.ve7cc.net", 23),
    ("W3LPL (Maryland, USA)", "w3lpl.net", 7373),
    ("NC7J (AR-Cluster, Utah, USA)", "dxc.nc7j.com", 7373),
    ("WA9PIE (Global DX network)", "dxc.wa9pie.net", 8000),
    ("W1NR (DXSpider, Massachusetts)", "dxc.w1nr.net", 7300),
    ("DXFun (dxfun.com)", "dxfun.com", 8000),
    ("DB0SUE (DXSpider, Germany)", "db0sue.de", 8000),
    ("GB7DJK (DXSpider, UK)", "gb7djk.dxcluster.net", 7300),
    ("DXSpider UK (dxspider.co.uk)", "dxspider.co.uk", 7300),
    ("Reverse Beacon Network - CW/RTTY skimmers", "telnet.reversebeacon.net", 7000),
    ("Reverse Beacon Network - FT8/FT4", "telnet.reversebeacon.net", 7001),
]

# Man-made noise environments (ITU-R P.372, dBW/Hz at 3 MHz), as offered by VOACAP.
NOISE_LEVELS: list[tuple[str, float]] = [
    ("Business / city (-140)", -140.0),
    ("Residential (-145)", -145.0),
    ("Rural (-150)", -150.0),
    ("Remote (-153)", -153.0),
    ("Quiet remote (-164)", -164.0),
]

DEFAULTS: dict = {
    "station": {
        "callsign": "",
        "location_mode": "grid",     # "grid" or "latlon"
        "grid": "",
        "lat": None,
        "lon": None,
        "place": "",
        "timezone": "system",        # "system" = Windows local time, or an IANA zone name
    },
    "display": {
        "screen": "auto",            # "auto" = largest screen, or a screen name (\\.\DISPLAY2)
        "fullscreen": True,
        "window_size": [1600, 900],
        "font_family": "FreeSans",   # bundled; any installed font also works
        "callsign_fg": "#FFFFFF",
        "callsign_bg": "#000000",
        "dim_level": 0.55,           # opacity of the night-dim overlay (key D)
        "clock_24h": True,
        "units": "km",               # "km" or "mi"
    },
    "solar": {
        "refresh_s": 300,
    },
    "cluster": {
        "host": "dxc.ve7cc.net",
        "port": 23,
        "fallback": True,            # try the other presets if this one is down
        "login": "",                 # empty = station callsign
        "commands": [],              # sent after login, e.g. ["set/noft8"]
        "max_spots": 200,
    },
    "propagation": {
        "refresh_s": 3600,
        "band": "20m",
        "tx_power_w": 100,
        "antenna": "dipole",
        "antenna_height_m": 10,
        "mode": "SSB",               # SSB, CW or FT8
        "noise_dbw_hz_3mhz": -150,
        "use_mean_flux": True,
    },
}

GRID_RE = re.compile(r"^[A-R]{2}[0-9]{2}([A-X]{2})?$", re.IGNORECASE)


def _merge(base: dict, over: dict) -> dict:
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


def _migrate(cfg: dict) -> None:
    """Accept settings written by version 1.0 (cluster 'servers' list)."""
    c = cfg["cluster"]
    if "servers" in c and c["servers"]:
        c["host"], c["port"] = c["servers"][0][0], int(c["servers"][0][1])
        del c["servers"]


def load_config() -> dict:
    cfg = copy.deepcopy(DEFAULTS)
    USER_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(exist_ok=True)
    if CONFIG_PATH.exists():
        try:
            _merge(cfg, json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
            _migrate(cfg)
            log.info("Loaded %s", CONFIG_PATH)
        except (OSError, ValueError) as exc:
            log.error("Ignoring bad %s: %s", CONFIG_PATH, exc)
    return cfg


def save_config(cfg: dict) -> None:
    USER_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    tmp.replace(CONFIG_PATH)
    log.info("Saved %s", CONFIG_PATH)


def station_location(cfg: dict) -> tuple[float, float, str] | None:
    """(lat, lon, 6-char grid) from the station settings, or None if not set up."""
    from .geo import grid_to_latlon, latlon_to_grid
    st = cfg["station"]
    if st.get("location_mode") == "latlon":
        try:
            lat, lon = float(st["lat"]), float(st["lon"])
        except (TypeError, ValueError, KeyError):
            return None
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None
        return lat, lon, latlon_to_grid(lat, lon, 6)
    grid = (st.get("grid") or "").strip()
    if not GRID_RE.match(grid):
        return None
    lat, lon = grid_to_latlon(grid)
    return lat, lon, format_grid(grid)


def format_grid(grid: str) -> str:
    g = grid.strip()
    return g[:4].upper() + g[4:6].lower()


def is_configured(cfg: dict) -> bool:
    return bool(cfg["station"].get("callsign", "").strip()) and station_location(cfg) is not None


def cluster_servers(cfg: dict) -> list[tuple[str, int]]:
    """Chosen cluster first, then (optionally) the presets as fallbacks."""
    c = cfg["cluster"]
    out = [(c["host"].strip(), int(c["port"]))]
    if c.get("fallback", True):
        for _name, h, p in CLUSTER_PRESETS:
            if (h, p) not in out and "reversebeacon" not in h:
                out.append((h, p))
    return out
