"""Sun position and sunrise/sunset (NOAA solar calculator equations, ~1 minute accuracy).

No external ephemeris needed. All times are timezone-aware UTC datetimes.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

import numpy as np


def _julian_day(t: datetime) -> float:
    return t.timestamp() / 86400.0 + 2440587.5


def _sun_params(t: datetime) -> tuple[float, float]:
    """Return (declination_deg, equation_of_time_minutes) for UTC time t."""
    jc = (_julian_day(t) - 2451545.0) / 36525.0
    l0 = (280.46646 + jc * (36000.76983 + jc * 0.0003032)) % 360.0
    m = 357.52911 + jc * (35999.05029 - 0.0001537 * jc)
    e = 0.016708634 - jc * (0.000042037 + 0.0000001267 * jc)
    mr = math.radians(m)
    c = (math.sin(mr) * (1.914602 - jc * (0.004817 + 0.000014 * jc))
         + math.sin(2 * mr) * (0.019993 - 0.000101 * jc)
         + math.sin(3 * mr) * 0.000289)
    true_long = l0 + c
    omega = 125.04 - 1934.136 * jc
    app_long = true_long - 0.00569 - 0.00478 * math.sin(math.radians(omega))
    obliq0 = 23 + (26 + (21.448 - jc * (46.815 + jc * (0.00059 - jc * 0.001813))) / 60) / 60
    obliq = obliq0 + 0.00256 * math.cos(math.radians(omega))
    decl = math.degrees(math.asin(math.sin(math.radians(obliq)) * math.sin(math.radians(app_long))))
    y = math.tan(math.radians(obliq / 2)) ** 2
    l0r = math.radians(l0)
    eot = 4 * math.degrees(y * math.sin(2 * l0r) - 2 * e * math.sin(mr)
                           + 4 * e * y * math.sin(mr) * math.cos(2 * l0r)
                           - 0.5 * y * y * math.sin(4 * l0r) - 1.25 * e * e * math.sin(2 * mr))
    return decl, eot


def subsolar_point(t: datetime) -> tuple[float, float]:
    """Latitude/longitude (deg) where the Sun is at the zenith at UTC time t."""
    decl, eot = _sun_params(t)
    minutes = t.hour * 60 + t.minute + t.second / 60.0 + t.microsecond / 6e7
    lon = -15.0 * (minutes + eot - 720.0) / 60.0
    return decl, (lon + 540.0) % 360.0 - 180.0


def cos_zenith(lat_rad, lon_rad, t: datetime):
    """Cosine of the solar zenith angle at array positions (radians) for UTC time t."""
    slat, slon = subsolar_point(t)
    slat_r, slon_r = math.radians(slat), math.radians(slon)
    return (np.sin(lat_rad) * math.sin(slat_r)
            + np.cos(lat_rad) * math.cos(slat_r) * np.cos(lon_rad - slon_r))


def solar_elevation(lat: float, lon: float, t: datetime) -> float:
    c = float(cos_zenith(math.radians(lat), math.radians(lon), t))
    return 90.0 - math.degrees(math.acos(max(-1.0, min(1.0, c))))


def sun_rise_set(lat: float, lon: float, day: datetime) -> tuple[datetime | None, datetime | None]:
    """Sunrise and sunset (UTC) for the UTC calendar date of ``day`` at lat/lon.

    Returns None for an event that does not occur (polar day/night).
    """
    base = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)

    def event(rising: bool) -> datetime | None:
        # Two iterations: estimate with noon parameters, then refine at the event time.
        t = base + timedelta(hours=12)
        for _ in range(3):
            decl, eot = _sun_params(t)
            latr, dr = math.radians(lat), math.radians(decl)
            cos_ha = (math.cos(math.radians(90.833)) / (math.cos(latr) * math.cos(dr))
                      - math.tan(latr) * math.tan(dr))
            if cos_ha < -1 or cos_ha > 1:
                return None
            ha = math.degrees(math.acos(cos_ha))
            minutes = 720 - 4 * (lon + (ha if rising else -ha)) - eot
            t = base + timedelta(minutes=minutes)
        return t

    return event(True), event(False)


def next_sun_events(lat: float, lon: float, now: datetime):
    """Return (next_rise, next_set) in UTC after ``now``, looking up to 2 days ahead."""
    rise = set_ = None
    for k in (-1, 0, 1, 2):
        r, s = sun_rise_set(lat, lon, now + timedelta(days=k))
        if rise is None and r is not None and r > now:
            rise = r
        if set_ is None and s is not None and s > now:
            set_ = s
    return rise, set_
