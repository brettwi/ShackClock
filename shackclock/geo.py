"""Geodesy helpers: Maidenhead grids, great circles, azimuthal equidistant projection.

All angles in degrees at the API boundary unless a name ends in ``_rad``.
Latitudes are positive north, longitudes positive east.
"""
from __future__ import annotations

import math

import numpy as np

EARTH_RADIUS_KM = 6371.0
HALF_CIRCUMFERENCE_KM = math.pi * EARTH_RADIUS_KM  # ~20015 km, antipode distance


# --------------------------------------------------------------------------- grids
def grid_to_latlon(grid: str) -> tuple[float, float]:
    """Return the center (lat, lon) of a 2-, 4- or 6-character Maidenhead locator."""
    g = grid.strip().upper()
    if len(g) < 2 or len(g) % 2:
        raise ValueError(f"bad grid locator: {grid!r}")
    lon = (ord(g[0]) - ord("A")) * 20.0 - 180.0
    lat = (ord(g[1]) - ord("A")) * 10.0 - 90.0
    lon_size, lat_size = 20.0, 10.0
    if len(g) >= 4:
        lon += int(g[2]) * 2.0
        lat += int(g[3]) * 1.0
        lon_size, lat_size = 2.0, 1.0
    if len(g) >= 6:
        lon += (ord(g[4]) - ord("A")) * (5.0 / 60.0)
        lat += (ord(g[5]) - ord("A")) * (2.5 / 60.0)
        lon_size, lat_size = 5.0 / 60.0, 2.5 / 60.0
    return lat + lat_size / 2.0, lon + lon_size / 2.0


def latlon_to_grid(lat: float, lon: float, chars: int = 6) -> str:
    lon += 180.0
    lat += 90.0
    lon = min(max(lon, 0.0), 359.9999)
    lat = min(max(lat, 0.0), 179.9999)
    out = chr(ord("A") + int(lon // 20)) + chr(ord("A") + int(lat // 10))
    if chars >= 4:
        out += str(int((lon % 20) // 2)) + str(int(lat % 10))
    if chars >= 6:
        out += chr(ord("a") + int((lon % 2) / (5.0 / 60.0)))
        out += chr(ord("a") + int((lat % 1) / (2.5 / 60.0)))
    return out[:chars]


def format_latlon(lat: float, lon: float) -> str:
    ns = "N" if lat >= 0 else "S"
    ew = "E" if lon >= 0 else "W"
    return f"{abs(lat):.2f}{ns}  {abs(lon):.2f}{ew}"


# --------------------------------------------------------------------------- great circle
def distance_bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> tuple[float, float]:
    """Great-circle distance (km) and initial bearing (deg true) from point 1 to point 2."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    c = math.sin(p1) * math.sin(p2) + math.cos(p1) * math.cos(p2) * math.cos(dl)
    d = math.acos(max(-1.0, min(1.0, c))) * EARTH_RADIUS_KM
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return d, (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def destination(lat: float, lon: float, bearing: float, dist_km: float) -> tuple[float, float]:
    p1, l1 = math.radians(lat), math.radians(lon)
    b = math.radians(bearing)
    a = dist_km / EARTH_RADIUS_KM
    p2 = math.asin(math.sin(p1) * math.cos(a) + math.cos(p1) * math.sin(a) * math.cos(b))
    l2 = l1 + math.atan2(math.sin(b) * math.sin(a) * math.cos(p1),
                         math.cos(a) - math.sin(p1) * math.sin(p2))
    return math.degrees(p2), (math.degrees(l2) + 540.0) % 360.0 - 180.0


def gc_points(lat1, lon1, lat2, lon2, n=128):
    """Intermediate points along the short great circle path (list of (lat, lon))."""
    d, brg = distance_bearing(lat1, lon1, lat2, lon2)
    return [destination(lat1, lon1, brg, d * i / (n - 1)) for i in range(n)]


def np_distance_bearing(lat1_rad, lon1_rad, lat2_rad, lon2_rad):
    """Vectorized distance (km) and bearing (rad) from a scalar point 1 to arrays of point 2."""
    dl = lon2_rad - lon1_rad
    c = np.sin(lat1_rad) * np.sin(lat2_rad) + np.cos(lat1_rad) * np.cos(lat2_rad) * np.cos(dl)
    d = np.arccos(np.clip(c, -1.0, 1.0)) * EARTH_RADIUS_KM
    y = np.sin(dl) * np.cos(lat2_rad)
    x = np.cos(lat1_rad) * np.sin(lat2_rad) - np.sin(lat1_rad) * np.cos(lat2_rad) * np.cos(dl)
    return d, np.arctan2(y, x)


def np_destination(lat_rad, lon_rad, bearing_rad, dist_km):
    """Vectorized destination: scalar origin, array bearings/distances. Returns radians."""
    a = dist_km / EARTH_RADIUS_KM
    p2 = np.arcsin(np.clip(np.sin(lat_rad) * np.cos(a)
                           + np.cos(lat_rad) * np.sin(a) * np.cos(bearing_rad), -1.0, 1.0))
    l2 = lon_rad + np.arctan2(np.sin(bearing_rad) * np.sin(a) * np.cos(lat_rad),
                              np.cos(a) - np.sin(lat_rad) * np.sin(p2))
    return p2, (l2 + 3 * np.pi) % (2 * np.pi) - np.pi


# --------------------------------------------------------------------------- projection
class AzimuthalEquidistant:
    """Azimuthal equidistant projection centered on a station, drawn as a disc.

    Screen coordinates: disc of ``radius_px`` centered at (cx, cy); north (from the
    center) is up, the rim is the antipode (20015 km).
    """

    def __init__(self, lat0: float, lon0: float, cx: float, cy: float, radius_px: float):
        self.lat0, self.lon0 = lat0, lon0
        self.lat0_rad, self.lon0_rad = math.radians(lat0), math.radians(lon0)
        self.cx, self.cy, self.r = cx, cy, radius_px

    def km_per_px(self) -> float:
        return HALF_CIRCUMFERENCE_KM / self.r

    def forward(self, lat: float, lon: float) -> tuple[float, float]:
        d, brg = distance_bearing(self.lat0, self.lon0, lat, lon)
        rho = d / HALF_CIRCUMFERENCE_KM * self.r
        b = math.radians(brg)
        return self.cx + rho * math.sin(b), self.cy - rho * math.cos(b)

    def inverse_grid(self, xs: np.ndarray, ys: np.ndarray):
        """Map screen pixel arrays to (lat_rad, lon_rad, inside_mask)."""
        dx = xs - self.cx
        dy = self.cy - ys
        rho = np.hypot(dx, dy)
        inside = rho <= self.r
        dist = np.minimum(rho, self.r) / self.r * HALF_CIRCUMFERENCE_KM
        brg = np.arctan2(dx, dy)
        lat, lon = np_destination(self.lat0_rad, self.lon0_rad, brg, dist)
        return lat, lon, inside
