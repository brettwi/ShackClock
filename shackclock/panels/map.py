"""Azimuthal-equidistant world map centered on DE, with live gray line, propagation
reliability overlay, DE/DX markers, cluster spots, NCDXF beacons and the subsolar point.

Rendering: countries are rasterized once into an equirectangular texture; every disc
pixel is mapped back to lat/lon (inverse projection) and sampled from that texture, which
avoids the polygon wrap problems a forward projection has near the antipode.
"""
from __future__ import annotations

import json
import logging
import math
import threading
from datetime import datetime, timezone

import numpy as np
from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QImage, QPainter, QPainterPath, QPen, QPolygonF

from .. import astro, theme
from ..config import RESOURCE_DIR as ROOT
from ..geo import AzimuthalEquidistant, HALF_CIRCUMFERENCE_KM, latlon_to_grid
from ..services import beacons as B
from ..services import propagation as P
from .base import Panel

log = logging.getLogger(__name__)

OCEAN = (16, 34, 78)
LAND = [(78, 122, 70), (130, 118, 72), (106, 96, 134), (70, 120, 122), (132, 94, 80),
        (94, 132, 104), (122, 110, 70)]
BORDER = QColor(20, 20, 20)
NIGHT = 0.38
TEX_W, TEX_H = 4096, 2048
OVERLAY_STRIDE = 3

_texture: np.ndarray | None = None


def _country_texture() -> np.ndarray:
    """Equirectangular RGB texture (TEX_H x TEX_W x 3) with filled, outlined countries."""
    global _texture
    if _texture is not None:
        return _texture
    img = QImage(TEX_W, TEX_H, QImage.Format_RGB888)
    img.fill(QColor(*OCEAN))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    path_file = ROOT / "data" / "ne_50m_admin_0_countries.geojson"
    try:
        gj = json.loads(path_file.read_text(encoding="utf-8"))
    except OSError as exc:
        log.error("Map data missing (%s); drawing ocean only", exc)
        gj = {"features": []}
    pen = QPen(BORDER, 2.2)
    for feat in gj["features"]:
        props = feat.get("properties", {})
        color = LAND[(int(props.get("MAPCOLOR7", 1)) - 1) % len(LAND)]
        geom = feat.get("geometry") or {}
        polys = geom.get("coordinates", [])
        if geom.get("type") == "Polygon":
            polys = [polys]
        path = QPainterPath()
        path.setFillRule(Qt.OddEvenFill)
        for poly in polys:
            for ring in poly:
                pts = [QPointF((lon + 180) / 360 * TEX_W, (90 - lat) / 180 * TEX_H)
                       for lon, lat in ring]
                path.addPolygon(QPolygonF(pts))
                path.closeSubpath()
        p.setPen(pen)
        p.setBrush(QColor(*color))
        p.drawPath(path)
    p.end()
    ptr = img.constBits()
    ptr.setsize(img.byteCount())
    arr = np.frombuffer(ptr, np.uint8).reshape(TEX_H, img.bytesPerLine())[:, :TEX_W * 3]
    _texture = arr.reshape(TEX_H, TEX_W, 3).copy()
    return _texture


def _rel_rgba(rel: np.ndarray) -> np.ndarray:
    stops = np.array([s[0] for s in P.REL_STOPS], float)
    cols = np.array([s[1] for s in P.REL_STOPS], float)
    out = np.empty(rel.shape + (4,), np.uint8)
    for c in range(3):
        out[..., c] = np.interp(rel, stops, cols[:, c]).astype(np.uint8)
    alpha = np.where(rel >= 5, np.clip(55 + rel * 0.85, 0, 140), 0)
    out[..., 3] = alpha.astype(np.uint8)
    return out


class MapPanel(Panel):
    overlay_ready = pyqtSignal(object, object)   # (QImage, meta dict)

    def __init__(self, hub, parent=None):
        super().__init__(hub, parent)
        self.proj: AzimuthalEquidistant | None = None
        self._img: QImage | None = None
        self._overlay: QImage | None = None
        self._overlay_meta: dict = {}
        self._overlay_gen = 0
        self.show_overlay = True
        self._last_shade_min = -1
        self._last_prop_hour = None
        self.setCursor(Qt.CrossCursor)
        hub.tick.connect(self._tick)
        hub.band_changed.connect(lambda _b: self.request_overlay())
        hub.solar_changed.connect(self.request_overlay)
        hub.dx_changed.connect(self.update)
        hub.spot_added.connect(self._spot)
        self.overlay_ready.connect(self._set_overlay)

    # ------------------------------------------------------------------ geometry
    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._setup()

    def _setup(self):
        w, h = self.width(), self.height()
        margin = self.s(34)
        dia = int(min(w, h) - 2 * margin)
        if dia < 50:
            return
        self.dia = dia
        self.x0 = int((w - dia) / 2)
        self.y0 = int((h - dia) / 2)
        r = dia / 2
        self.proj = AzimuthalEquidistant(self.hub.lat, self.hub.lon, self.x0 + r, self.y0 + r, r)
        ys, xs = np.mgrid[0:dia, 0:dia].astype(np.float64)
        xs += self.x0 + 0.5
        ys += self.y0 + 0.5
        lat, lon, inside = self.proj.inverse_grid(xs, ys)
        self.lat = lat.astype(np.float32)
        self.lon = lon.astype(np.float32)
        self.inside = inside
        tex = _country_texture()
        u = ((lon + math.pi) / (2 * math.pi) * TEX_W).astype(np.int32) % TEX_W
        v = np.clip(((math.pi / 2 - lat) / math.pi * TEX_H).astype(np.int32), 0, TEX_H - 1)
        self.base = tex[v, u].astype(np.float32)
        self._shade(datetime.now(timezone.utc))
        self.request_overlay()

    # ------------------------------------------------------------------ gray line
    def _shade(self, now: datetime):
        if self.proj is None:
            return
        cz = astro.cos_zenith(self.lat, self.lon, now)
        elev = np.degrees(np.arcsin(np.clip(cz, -1, 1)))
        t = np.clip((elev + 9.0) / 11.0, 0, 1)
        t = t * t * (3 - 2 * t)                       # smoothstep through twilight
        shade = NIGHT + (1 - NIGHT) * t
        rgb = self.base * shade[..., None]
        rgb[~self.inside] = 0
        self._rgb = np.ascontiguousarray(rgb.astype(np.uint8))
        self._img = QImage(self._rgb.data, self.dia, self.dia, self.dia * 3, QImage.Format_RGB888)
        self._last_shade_min = now.minute

    def _tick(self, now: datetime):
        if now.minute != self._last_shade_min or self._img is None:
            self._shade(now)
        hour_key = (now.date(), now.hour)
        if self._last_prop_hour is not None and hour_key != self._last_prop_hour:
            self.request_overlay()               # hourly refresh, on the hour
        if now.second % 10 == 0:                 # beacons change every 10 s
            self.update()

    def _spot(self, _s):
        self.update()

    # ------------------------------------------------------------------ propagation
    def request_overlay(self):
        if self.proj is None:
            return
        self._overlay_gen += 1
        gen = self._overlay_gen
        now = datetime.now(timezone.utc)
        self._last_prop_hour = (now.date(), now.hour)
        hub = self.hub
        band = hub.band
        lat = self.lat[::OVERLAY_STRIDE, ::OVERLAY_STRIDE].astype(np.float64)
        lon = self.lon[::OVERLAY_STRIDE, ::OVERLAY_STRIDE].astype(np.float64)
        ssn, kp, params = hub.ssn_for_prop(), hub.kp(), hub.prop
        # Predict for the middle of the current hour, like an hourly VOACAP run.
        t_mid = now.replace(minute=30, second=0, microsecond=0)

        def work():
            try:
                rel, _muf = P.predict(hub.lat, hub.lon, lat, lon, P.BANDS_MHZ[band], t_mid,
                                      ssn, kp, params)
                rgba = np.ascontiguousarray(_rel_rgba(rel))
                img = QImage(rgba.data, rgba.shape[1], rgba.shape[0], rgba.shape[1] * 4,
                             QImage.Format_RGBA8888).copy()
                meta = {"gen": gen, "band": band, "time": t_mid, "ssn": ssn, "kp": kp}
                self.overlay_ready.emit(img, meta)
            except Exception:
                log.exception("Propagation overlay failed")

        threading.Thread(target=work, name="prop-overlay", daemon=True).start()

    def _set_overlay(self, img, meta):
        if meta["gen"] != self._overlay_gen:
            return  # a newer request (band change) superseded this one
        self._overlay = img
        self._overlay_meta = meta
        self.hub.overlay_meta = meta
        self.update()

    # ------------------------------------------------------------------ painting
    def paint_body(self, p, r):
        if self.proj is None or self._img is None:
            return
        proj = self.proj
        p.drawImage(self.x0, self.y0, self._img)
        disc = QPainterPath()
        disc.addEllipse(QPointF(proj.cx, proj.cy), proj.r, proj.r)
        p.save()
        p.setClipPath(disc)
        if self.show_overlay and self._overlay is not None:
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(QRectF(self.x0, self.y0, self.dia, self.dia), self._overlay)
        self._graticule(p)
        self._markers(p)
        p.restore()
        p.setPen(QPen(theme.FRAME, self.s(2)))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(proj.cx, proj.cy), proj.r, proj.r)
        self._compass(p)
        self._captions(p, r)

    def _graticule(self, p):
        proj = self.proj
        pen = QPen(QColor(200, 200, 200, 70), max(1.0, self.s(1)), Qt.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        for km in self._ring_km():
            rr = km / HALF_CIRCUMFERENCE_KM * proj.r
            p.drawEllipse(QPointF(proj.cx, proj.cy), rr, rr)
        for deg in range(0, 360, 30):
            a = math.radians(deg)
            p.drawLine(QPointF(proj.cx, proj.cy),
                       QPointF(proj.cx + proj.r * math.sin(a), proj.cy - proj.r * math.cos(a)))
        p.setFont(theme.font(self.s(15)))
        p.setPen(QColor(220, 220, 220, 150))
        unit = "mi" if self.hub.miles else "km"
        for km in self._ring_km():
            rr = km / HALF_CIRCUMFERENCE_KM * proj.r
            a = math.radians(15)
            label = round(km * (0.621371 if self.hub.miles else 1) / 1000)
            p.drawText(QPointF(proj.cx + rr * math.sin(a) + 3, proj.cy - rr * math.cos(a)),
                       f"{label}k {unit}")

    def _ring_km(self):
        """Range rings every 5000 km, or every 3000 mi in miles mode."""
        if self.hub.miles:
            return [m * 1609.344 for m in (3000, 6000, 9000, 12000)]
        return [5000, 10000, 15000]

    def _compass(self, p):
        proj = self.proj
        p.setFont(theme.font(self.s(20), True))
        labels = {0: "N", 90: "E", 180: "S", 270: "W"}
        for deg in range(0, 360, 30):
            a = math.radians(deg)
            rr = proj.r + self.s(17)
            x, y = proj.cx + rr * math.sin(a), proj.cy - rr * math.cos(a)
            s = labels.get(deg, str(deg))
            p.setPen(theme.TEXT if deg in labels else theme.TEXT_DIM)
            box = QRectF(x - self.s(30), y - self.s(14), self.s(60), self.s(28))
            p.drawText(box, Qt.AlignCenter, s)

    def _dot(self, p, x, y, rad, fill, outline=QColor(0, 0, 0)):
        p.setPen(QPen(outline, max(1.0, self.s(1.5))))
        p.setBrush(QBrush(fill))
        p.drawEllipse(QPointF(x, y), rad, rad)

    def _markers(self, p):
        hub, proj = self.hub, self.proj
        now = datetime.now(timezone.utc)

        # Cluster spots (last 30 minutes), colored by band.
        if hub.cty.ready:
            seen = set()
            for s in list(hub.spots)[:150]:
                if (now - s.received).total_seconds() > 1800 or s.dx in seen:
                    continue
                seen.add(s.dx)
                ent = hub.cty.lookup(s.dx)
                if ent:
                    x, y = proj.forward(ent.lat, ent.lon)
                    self._dot(p, x, y, self.s(4.5), theme.BAND_COLORS.get(s.band, theme.TEXT))

        # NCDXF beacons transmitting right now.
        slot, _ = B.slot_info(now)
        for b in range(len(B.BANDS)):
            call, _loc, la, lo = B.BEACONS[B.beacon_on(slot, b)]
            x, y = proj.forward(la, lo)
            sz = self.s(9)
            tri = QPolygonF([QPointF(x, y - sz), QPointF(x - sz * 0.87, y + sz * 0.5),
                             QPointF(x + sz * 0.87, y + sz * 0.5)])
            p.setPen(QPen(QColor(0, 0, 0), max(1.0, self.s(1))))
            p.setBrush(theme.BEACON_BAND_COLORS[b])
            p.drawPolygon(tri)

        # Subsolar point.
        slat, slon = astro.subsolar_point(now)
        x, y = proj.forward(slat, slon)
        p.setPen(QPen(QColor(255, 220, 0), self.s(2)))
        for k in range(8):
            a = k * math.pi / 4
            p.drawLine(QPointF(x + self.s(11) * math.cos(a), y + self.s(11) * math.sin(a)),
                       QPointF(x + self.s(16) * math.cos(a), y + self.s(16) * math.sin(a)))
        self._dot(p, x, y, self.s(8), QColor(255, 220, 0))

        # DX target and great-circle short path (a straight radial line in this projection).
        if hub.dx:
            x, y = proj.forward(hub.dx.lat, hub.dx.lon)
            p.setPen(QPen(theme.DX_COLOR, self.s(2.5)))
            p.drawLine(QPointF(proj.cx, proj.cy), QPointF(x, y))
            self._dot(p, x, y, self.s(8), theme.DX_COLOR)
            p.setFont(theme.font(self.s(20), True))
            p.setPen(theme.DX_COLOR)
            p.drawText(QPointF(x + self.s(10), y - self.s(10)), hub.dx.label)

        # DE at the center.
        self._dot(p, proj.cx, proj.cy, self.s(9), theme.DE_COLOR)

    def _captions(self, p, r):
        hub = self.hub
        full = QRectF(self.rect()).adjusted(self.s(8), self.s(4), -self.s(8), -self.s(4))
        self.text(p, full, f"Azimuthal  {hub.grid}", 19, theme.TEXT_DIM,
                  Qt.AlignLeft | Qt.AlignTop)
        meta = self._overlay_meta
        if self.show_overlay and meta:
            cap = f"{meta['band']} reliability  {meta['time']:%H:%M}Z"
            self.text(p, full, cap, 19, theme.BAND_COLORS.get(meta["band"], theme.TEXT),
                      Qt.AlignRight | Qt.AlignTop, True)
        elif not self.show_overlay:
            self.text(p, full, "overlay off", 19, theme.TEXT_DIM, Qt.AlignRight | Qt.AlignTop)

    # ------------------------------------------------------------------ input
    def mousePressEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            ev.ignore()
            return
        if self.proj is None:
            return
        x, y = ev.pos().x(), ev.pos().y()
        lat, lon, inside = self.proj.inverse_grid(np.array([x], float), np.array([y], float))
        if not inside[0]:
            return
        la, lo = math.degrees(lat[0]), math.degrees(lon[0])
        self.hub.select_point(la, lo, latlon_to_grid(la, lo, 6))

    def toggle_overlay(self):
        self.show_overlay = not self.show_overlay
        self.update()
