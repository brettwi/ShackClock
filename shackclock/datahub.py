"""Central data hub: owns the services and broadcasts updates to panels via Qt signals.

Panels never talk to each other directly; they read state from the hub and react to its
signals, so any panel can be removed from the layout without breaking the others.
"""
from __future__ import annotations

import logging
import threading
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone, tzinfo

from PyQt5.QtCore import QObject, QTimer, pyqtSignal

from .config import cluster_servers, station_location
from .services.cluster import ClusterClient, Spot
from .services.cty import CtyDB
from .services.noaa import SolarData, fetch_solar
from .services.propagation import PropParams

log = logging.getLogger(__name__)


@dataclass
class DXTarget:
    label: str
    lat: float
    lon: float
    entity: str = ""
    spot: Spot | None = None


class DataHub(QObject):
    tick = pyqtSignal(object)            # datetime (UTC), once per second
    solar_changed = pyqtSignal()
    spot_added = pyqtSignal(object)
    cluster_status = pyqtSignal(str)
    band_changed = pyqtSignal(str)
    dx_changed = pyqtSignal()
    prop_changed = pyqtSignal()          # new propagation summary available
    settings_requested = pyqtSignal()    # a panel asked for the Settings dialog

    def __init__(self, cfg: dict):
        super().__init__()
        self.cfg = cfg
        st = cfg["station"]
        self.callsign = st["callsign"].strip().upper()
        self.lat, self.lon, self.grid = station_location(cfg) or (0.0, 0.0, "JJ00aa")
        self.tz = self._load_tz(st)
        self.solar = SolarData()
        self.spots: deque[Spot] = deque(maxlen=int(cfg["cluster"]["max_spots"]))
        self.cluster_state = "Starting"
        self.cty = CtyDB()
        pc = cfg["propagation"]
        self.band = pc["band"]
        self.prop = PropParams(pc["tx_power_w"], pc["antenna_height_m"], pc["mode"],
                               pc["noise_dbw_hz_3mhz"])
        self.prop_source = "Built-in model"
        self.band_now: dict[str, float] = {}
        self.band_daynight: dict[str, tuple[str, str]] = {}
        self.dx: DXTarget | None = None
        self.dx_auto = True
        self.scale = 1.0
        self._solar_lock = threading.Lock()

        self.overlay_meta: dict | None = None
        self._summary_hour = None
        self.spot_added.connect(self._store_spot)
        self.solar_changed.connect(self.refresh_prop_summary)
        self.tick.connect(self._hourly)

    def _hourly(self, now: datetime):
        key = (now.date(), now.hour)
        if self._summary_hour is None:
            self._summary_hour = key
        elif key != self._summary_hour:
            self._summary_hour = key
            self.refresh_prop_summary()

    # ------------------------------------------------------------------ setup
    @staticmethod
    def _load_tz(st) -> tzinfo | None:
        """IANA zone from settings; None means Windows' own local time (follows DST)."""
        name = (st.get("timezone") or "system").strip()
        if name.lower() == "system":
            return None
        try:
            from zoneinfo import ZoneInfo
            return ZoneInfo(name)
        except Exception as exc:
            log.warning("Time zone %s unavailable (%s); using Windows local time", name, exc)
            return None

    def start(self):
        self.cty.load_async()
        self.refresh_solar()
        self._solar_timer = QTimer(self)
        self._solar_timer.timeout.connect(self.refresh_solar)
        self._solar_timer.start(int(self.cfg["solar"]["refresh_s"]) * 1000)

        cc = self.cfg["cluster"]
        self.cluster = ClusterClient(cluster_servers(self.cfg), cc["login"] or self.callsign,
                                     cc["commands"],
                                     self.spot_added.emit, self.cluster_status.emit)
        self.cluster_status.connect(self._set_cluster_state)
        self.cluster.start()

    def stop(self):
        if hasattr(self, "_solar_timer"):
            self._solar_timer.stop()
        if hasattr(self, "cluster"):
            self.cluster.stop()

    # ------------------------------------------------------------------ solar
    def refresh_solar(self):
        def work():
            data = fetch_solar()
            with self._solar_lock:
                if data.sfi is None and self.solar.sfi is not None:
                    log.warning("NOAA fetch failed completely; keeping previous values")
                    return
                self.solar = data
            log.info("Solar: SFI %s (90d %s) SSN %s A %s K %s errors=%s", data.sfi,
                     data.sfi_mean90, data.ssn, data.a_index, data.k_index, data.errors)
            self.solar_changed.emit()
        threading.Thread(target=work, name="noaa", daemon=True).start()

    def ssn_for_prop(self) -> float:
        return self.solar.effective_ssn(self.cfg["propagation"]["use_mean_flux"])

    def kp(self) -> float:
        return self.solar.k_index if self.solar.k_index is not None else 2.0

    # ------------------------------------------------------------------ propagation summary
    def refresh_prop_summary(self):
        """Recompute band 'now' coverage and Day/Night ratings (solar change, hourly)."""
        ssn, kp, params = self.ssn_for_prop(), self.kp(), self.prop

        def work():
            from .services import propagation as P
            try:
                now = datetime.now(timezone.utc).replace(minute=30, second=0, microsecond=0)
                self.band_now = P.band_summary(self.lat, self.lon, now, ssn, kp, params)
                self.band_daynight = P.day_night_ratings(ssn, kp, params)
                self.prop_changed.emit()
            except Exception:
                log.exception("Band summary failed")
        threading.Thread(target=work, name="prop-summary", daemon=True).start()

    # ------------------------------------------------------------------ spots / dx
    def _set_cluster_state(self, s: str):
        self.cluster_state = s

    def _store_spot(self, spot: Spot):
        self.spots.appendleft(spot)
        # Until the operator picks a target, the DX panel follows the newest spot.
        if self.dx_auto and self.cty.ready:
            self.select_spot(spot, auto=True)

    def select_spot(self, spot: Spot, auto: bool = False):
        if not auto:
            self.dx_auto = False
        ent = self.cty.lookup(spot.dx)
        if ent is None:
            log.info("No location for %s", spot.dx)
            return
        self.dx = DXTarget(spot.dx, ent.lat, ent.lon, ent.name, spot)
        self.dx_changed.emit()

    def select_point(self, lat: float, lon: float, label: str):
        self.dx_auto = False
        self.dx = DXTarget(label, lat, lon)
        self.dx_changed.emit()

    def set_band(self, band: str):
        if band != self.band:
            self.band = band
            self.band_changed.emit(band)

    @property
    def miles(self) -> bool:
        return self.cfg["display"].get("units", "km") == "mi"

    def fmt_dist(self, km: float) -> str:
        return f"{km * 0.621371:,.0f} mi" if self.miles else f"{km:,.0f} km"

    def local_now(self, utc: datetime | None = None) -> datetime:
        return (utc or datetime.now(timezone.utc)).astimezone(self.tz)
