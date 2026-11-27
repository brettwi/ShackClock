"""Live solar/geomagnetic indices from NOAA SWPC.

Verified 2026-11-25: ``/json/solar-geophysical-data.json`` returns 404, so the indices are
assembled from these live endpoints instead:

* SFI now:     /products/summary/10cm-flux.json            (+ 90-day mean from /json/f107_cm_flux.json)
* Sunspot no.: /json/solar-cycle/swpc_observed_ssn.json     (daily SWPC SSN, last entry)
* A-index:     /text/daily-geomagnetic-indices.txt          (planetary A, latest day reported)
* K-index:     /json/planetary_k_index_1m.json              (estimated Kp, latest minute)
* History:     /text/daily-solar-indices.txt (30 days SFI/SSN), /products/noaa-planetary-k-index.json (3-h Kp)
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone

import requests

log = logging.getLogger(__name__)

BASE = "https://services.swpc.noaa.gov"
TIMEOUT = 20
HEADERS = {"User-Agent": "ShackClock/1.0 (ham radio dashboard)"}


@dataclass
class SolarData:
    sfi: float | None = None
    sfi_mean90: float | None = None
    ssn: float | None = None
    a_index: float | None = None
    k_index: float | None = None
    kp_time: str = ""
    sfi_history: list[tuple[str, float]] = field(default_factory=list)   # (date, sfi)
    ssn_history: list[tuple[str, float]] = field(default_factory=list)
    kp_history: list[tuple[str, float]] = field(default_factory=list)    # (time, Kp) 3-hourly
    fetched: datetime | None = None
    errors: list[str] = field(default_factory=list)

    def ok(self) -> bool:
        return self.sfi is not None and self.k_index is not None

    def effective_ssn(self, use_mean: bool = True) -> float:
        """Sunspot number for propagation, derived from F10.7 (ITU-R P.371 relation)."""
        flux = self.sfi_mean90 if (use_mean and self.sfi_mean90) else self.sfi
        if flux is None:
            return self.ssn if self.ssn is not None else 50.0
        # F = 63.7 + 0.728 R + 0.00089 R^2  ->  solve for R
        disc = 0.728 ** 2 + 4 * 0.00089 * (flux - 63.7)
        return max(0.0, (-0.728 + math.sqrt(max(disc, 0.0))) / (2 * 0.00089))


def _get(path: str):
    r = requests.get(BASE + path, timeout=TIMEOUT, headers=HEADERS)
    r.raise_for_status()
    return r


def _parse_dgd_planetary_a(text: str) -> float | None:
    """Latest non-negative planetary A from DGD.txt (third A column)."""
    best = None
    for line in text.splitlines():
        if not line[:4].isdigit():
            continue
        # Columns are fixed width; the planetary A sits right after the 8 College K values.
        # Robust parse: split on whitespace after re-spacing glued negatives like "1-1".
        toks = line.replace("-1", " -1").split()
        # date(3) + FredA + 8K + ColA + 8K + PlanA + 8Kp
        if len(toks) >= 22:
            try:
                a = float(toks[21])
            except ValueError:
                continue
            if a >= 0:
                best = a
    return best


def _parse_dsd(text: str):
    sfi, ssn = [], []
    for line in text.splitlines():
        if not line[:4].isdigit():
            continue
        t = line.split()
        if len(t) >= 5:
            date = f"{t[0]}-{t[1]}-{t[2]}"
            try:
                sfi.append((date, float(t[3])))
                ssn.append((date, float(t[4])))
            except ValueError:
                pass
    return sfi, ssn


def fetch_solar() -> SolarData:
    d = SolarData(fetched=datetime.now(timezone.utc))

    def attempt(label, fn):
        try:
            fn()
        except Exception as exc:  # network or format problems must not kill the app
            log.warning("NOAA %s failed: %s", label, exc)
            d.errors.append(label)

    def sfi():
        j = _get("/products/summary/10cm-flux.json").json()
        d.sfi = float(j[0]["flux"])

    def sfi_mean():
        for row in _get("/json/f107_cm_flux.json").json():
            if row.get("ninety_day_mean"):
                d.sfi_mean90 = float(row["ninety_day_mean"])
                break

    def ssn():
        j = _get("/json/solar-cycle/swpc_observed_ssn.json").json()
        d.ssn = float(j[-1]["swpc_ssn"])

    def a_index():
        d.a_index = _parse_dgd_planetary_a(_get("/text/daily-geomagnetic-indices.txt").text)

    def k_index():
        j = _get("/json/planetary_k_index_1m.json").json()
        last = j[-1]
        d.k_index = float(last.get("estimated_kp", last.get("kp_index")))
        d.kp_time = last["time_tag"]

    def history():
        d.sfi_history, d.ssn_history = _parse_dsd(_get("/text/daily-solar-indices.txt").text)

    def kp_hist():
        j = _get("/products/noaa-planetary-k-index.json").json()
        rows = j[1:] if j and isinstance(j[0], list) else j  # old format had a header row
        out = []
        for row in rows:
            if isinstance(row, dict):
                out.append((row["time_tag"], float(row["Kp"])))
            else:
                out.append((row[0], float(row[1])))
        d.kp_history = out[-24:]

    for label, fn in (("SFI", sfi), ("SFI mean", sfi_mean), ("SSN", ssn), ("A", a_index),
                      ("K", k_index), ("history", history), ("Kp history", kp_hist)):
        attempt(label, fn)
    if d.ssn is None and d.ssn_history:
        d.ssn = d.ssn_history[-1][1]
    return d
