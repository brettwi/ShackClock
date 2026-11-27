"""HF circuit reliability model: HH06 (or any DE) to every point on the map.

Why not VOACAP Online: checked 2026-11-25, voacap.com publishes no machine-readable API.
Its web app posts forms protected by per-session request tokens and rate gates, and its
robots.txt disallows automated agents. So this module implements a compact model in the
spirit of ITU-R P.533 / VOACAP, driven by live NOAA indices:

1. Path geometry: great-circle distance, hop count (F2 at 300 km, takeoff angle >= 3 deg).
2. F2 MUF: foF2 at the control point(s) (midpoint, or 2000 km from each end on long
   paths) from sunspot number and solar zenith angle, times the obliquity factor M.
3. Loss: free-space spreading on the slant path + D-layer absorption (George & Bradley /
   CCIR formula) + ground reflections + excess loss + auroral loss when Kp is high.
4. SNR vs. man-made noise (ITU-R P.372 slope), compared with the mode's required SNR.
5. Reliability = P(f below the day-to-day MUF) x P(SNR above required), both normal.

It is a model, not VOACAP: expect the right shape (gray-line, day/night, band openings)
rather than VOACAP's exact percentages. The same model is the documented fallback.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from datetime import datetime

import numpy as np

from .. import astro
from ..geo import EARTH_RADIUS_KM, np_destination, np_distance_bearing

BANDS_MHZ = {
    "160m": 1.85, "80m": 3.65, "40m": 7.1, "30m": 10.12, "20m": 14.15,
    "17m": 18.1, "15m": 21.2, "12m": 24.94, "10m": 28.5,
}
BAND_ORDER = list(BANDS_MHZ)

# Mode: (bandwidth Hz, required SNR in dB-Hz). SSB ~9 dB in 3 kHz, CW ~3 dB in 500 Hz,
# FT8 decodes to about -21 dB in 2500 Hz (= 13 dB-Hz).
MODES = {"SSB": 44.0, "CW": 30.0, "FT8": 13.0}

# Reliability colormap stops (percent, RGB): dark blue -> green -> yellow -> red.
REL_STOPS = [
    (0, (20, 20, 70)), (10, (40, 40, 160)), (30, (0, 140, 220)), (50, (0, 200, 90)),
    (70, (230, 230, 0)), (85, (255, 140, 0)), (100, (255, 30, 30)),
]

H_F2 = 300.0
H_D = 90.0
MIN_ELEV_RAD = math.radians(3.0)
GEOMAG_POLE = (math.radians(80.7), math.radians(-72.7))  # dipole north pole, ~2025


@dataclass
class PropParams:
    tx_power_w: float = 100.0
    antenna_height_m: float = 10.0
    mode: str = "SSB"
    noise_dbw_hz_3mhz: float = -150.0


def _max_hop_km() -> float:
    """Longest single F2 hop with takeoff angle >= MIN_ELEV."""
    r, h, e = EARTH_RADIUS_KM, H_F2, MIN_ELEV_RAD
    # central angle for a ray at elevation e reaching height h
    theta = math.pi / 2 - e - math.asin(r * math.cos(e) / (r + h))
    return 2 * theta * r


MAX_HOP_KM = _max_hop_km()


def _norm_cdf(x):
    return 0.5 * (1.0 + _erf(x / math.sqrt(2.0)))


def _erf(x):
    # Abramowitz-Stegun 7.1.26, vectorized; plenty for a reliability shading.
    s = np.sign(x)
    a = np.abs(x)
    t = 1.0 / (1.0 + 0.3275911 * a)
    y = 1.0 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t
               + 0.254829592) * t * np.exp(-a * a)
    return s * y


def _geomag_lat(lat, lon):
    pl, pn = GEOMAG_POLE
    return np.arcsin(np.clip(np.sin(lat) * math.sin(pl)
                             + np.cos(lat) * math.cos(pl) * np.cos(lon - pn), -1, 1))


def _fof2(lat, lon, cosz, ssn):
    """Critical frequency of the F2 layer (MHz) at control points."""
    r = min(max(ssn, 0.0), 200.0)
    f_day = 4.6 + 0.052 * r
    f_night = 2.3 + 0.017 * r
    # Sunlight reaches 300 km ~10 deg past the ground terminator; smooth the transition.
    w = np.clip((cosz + 0.17) / 1.17, 0.0, 1.0) ** 0.6
    fo = f_night + (f_day - f_night) * w
    # Equatorial anomaly (crests near +-15 deg geomagnetic) by day; weaker at high latitude.
    ml = np.degrees(np.abs(_geomag_lat(lat, lon)))
    crest = 1.0 + 0.25 * w * np.exp(-((ml - 15.0) / 10.0) ** 2)
    polar = np.where(ml > 60, 0.85, 1.0)
    return fo * crest * polar


def predict(de_lat: float, de_lon: float, lat, lon, freq_mhz: float, t: datetime,
            ssn: float, kp: float, p: PropParams):
    """Reliability (0..100) and path MUF (MHz) for arrays of receive points (radians)."""
    lat0, lon0 = math.radians(de_lat), math.radians(de_lon)
    d, brg = np_distance_bearing(lat0, lon0, lat, lon)
    d = np.maximum(d, 50.0)

    r, h = EARTH_RADIUS_KM, H_F2
    subsolar = astro.subsolar_point(t)
    sl, sn = math.radians(subsolar[0]), math.radians(subsolar[1])

    def cosz_at(la, lo):
        return np.sin(la) * math.sin(sl) + np.cos(la) * math.cos(sl) * np.cos(lo - sn)

    # ---- foF2 at the control points (midpoint, or 2000 km from each end)
    long_path = d > 4000.0
    cp_a = np.where(long_path, 2000.0, d / 2)
    cp_b = np.where(long_path, d - 2000.0, d / 2)
    la_a, lo_a = np_destination(lat0, lon0, brg, cp_a)
    la_b, lo_b = np_destination(lat0, lon0, brg, cp_b)
    fo_min = np.minimum(_fof2(la_a, lo_a, cosz_at(la_a, lo_a), ssn),
                        _fof2(la_b, lo_b, cosz_at(la_b, lo_b), ssn))
    fo_min *= 1.0 - 0.04 * max(0.0, kp - 4.0)             # storm-time depression

    # ---- solar illumination of the D layer along the path, auroral crossing
    fracs = (0.1, 0.3, 0.5, 0.7, 0.9)
    absorb_term = np.zeros_like(d)
    max_ml = np.zeros_like(d)
    for fr in fracs:
        la, lo = np_destination(lat0, lon0, brg, d * fr)
        chi = np.arccos(np.clip(cosz_at(la, lo), -1, 1))
        absorb_term += np.clip(np.cos(0.881 * chi), 0, None) ** 1.3
        max_ml = np.maximum(max_ml, np.degrees(np.abs(_geomag_lat(la, lo))))
    absorb_term /= len(fracs)
    auroral = np.where(max_ml > 67.0 - 2.5 * kp, 4.0 * max(0.0, kp - 2.0) + 3.0, 0.0)

    lam = 299.792458 / freq_mhz
    kh = 2 * math.pi * p.antenna_height_m / lam
    p_tx = 10 * math.log10(max(p.tx_power_w, 0.001))      # dBW
    noise = p.noise_dbw_hz_3mhz - 27.7 * math.log10(freq_mhz / 3.0)  # man-made, 1 Hz
    req = MODES.get(p.mode.upper(), MODES["SSB"])
    f_h = 1.2  # electron gyrofrequency, MHz

    # ---- evaluate the two lowest-order F2 modes and keep the better one (as VOACAP
    # picks the most reliable mode); this also removes rings at hop-count boundaries.
    n_min = np.maximum(1, np.ceil(d / MAX_HOP_KM))
    best_rel = np.zeros_like(d)
    best_muf = np.zeros_like(d)
    for extra in (0, 1):
        n_hops = n_min + extra
        theta = d / n_hops / (2 * r)                      # half central angle per hop
        elev = np.maximum(np.arctan2(np.cos(theta) - r / (r + h), np.sin(theta)),
                          MIN_ELEV_RAD)
        sin_i = np.clip(r * np.cos(elev) / (r + h), 0, 0.999)
        muf = fo_min / np.sqrt(1 - sin_i ** 2)

        sin_id = np.clip(r * np.cos(elev) / (r + H_D), 0, 0.999)
        sec_id = 1.0 / np.sqrt(1 - sin_id ** 2)
        absorption = n_hops * (0.3 * 677.2 * sec_id * (1 + 0.0037 * ssn) * absorb_term
                               / ((freq_mhz + f_h) ** 1.98 + 10.2))
        slant = n_hops * 2 * np.sqrt(r * r + (r + h) ** 2 - 2 * r * (r + h) * np.cos(theta))
        l_fs = 32.45 + 20 * math.log10(freq_mhz) + 20 * np.log10(slant)
        loss = l_fs + absorption + auroral + 1.5 * (n_hops - 1)

        # horizontal half-wave dipole over ground, same antenna at both ends
        af = np.abs(2 * np.sin(kh * np.sin(elev)))
        gain = np.clip(2.15 + 20 * np.log10(np.maximum(af, 1e-3)), -20.0, 8.0)
        snr_dbhz = p_tx + 2 * gain - loss - noise

        p_snr = _norm_cdf((snr_dbhz - req) / 8.0)
        p_muf = _norm_cdf((muf - freq_mhz) / (0.13 * muf))
        rel = 100.0 * p_snr * p_muf
        better = rel > best_rel
        best_rel = np.where(better, rel, best_rel)
        best_muf = np.maximum(best_muf, muf)
    return best_rel, best_muf


def classify(rel: float) -> str:
    if rel >= 60:
        return "Good"
    if rel >= 30:
        return "Fair"
    if rel >= 8:
        return "Poor"
    return "Closed"


def band_summary(de_lat, de_lon, t, ssn, kp, p: PropParams, n=4000):
    """Per band: % of the globe with reliability >= 50% now, plus typical day/night ratings.

    Uses a fixed quasi-random set of world points so the numbers are stable."""
    rng = np.random.default_rng(1234)
    z = rng.uniform(-1, 1, n)
    lat = np.arcsin(z)
    lon = rng.uniform(-math.pi, math.pi, n)
    out = {}
    for band, f in BANDS_MHZ.items():
        rel, _ = predict(de_lat, de_lon, lat, lon, f, t, ssn, kp, p)
        out[band] = float(np.mean(rel >= 50) * 100)
    return out


def day_night_ratings(ssn, kp, p: PropParams):
    """Classic Day/Night band rating from solar indices alone (hamqsl-style).

    Evaluated on a generic 3000-6000 km mid-latitude path with the sun high (day) or well
    below the horizon (night), then degraded by geomagnetic activity."""
    # Synthetic paths: DE at the equator/prime meridian, receivers due north-east.
    from datetime import timezone
    day_t = datetime(2026, 3, 20, 12, 0, tzinfo=timezone.utc)
    night_t = datetime(2026, 3, 20, 0, 0, tzinfo=timezone.utc)
    brg = np.radians(np.array([20.0, 45.0, 70.0, 110.0, 135.0]))
    dist = np.array([3000.0, 4500.0, 6000.0, 4500.0, 3000.0])
    lat, lon = np_destination(math.radians(10), 0.0, brg, dist)
    levels = ["Closed", "Poor", "Fair", "Good"]
    res = {}
    for band, f in BANDS_MHZ.items():
        # Rate the band, not the antenna: a dipole at half a wavelength on every band.
        pb = replace(p, antenna_height_m=0.5 * 299.792458 / f)
        pair = []
        for t in (day_t, night_t):
            rel, _ = predict(10.0, 0.0, lat, lon, f, t, ssn, kp, pb)
            cls = classify(float(np.mean(rel)))
            idx = levels.index(cls)
            if kp >= 5:
                idx -= 1
            if kp >= 7:
                idx -= 1
            pair.append(levels[max(0, idx)])
        res[band] = tuple(pair)
    return res
