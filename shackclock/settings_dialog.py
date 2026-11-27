"""Settings dialog: station, display/monitor, DX cluster and propagation settings.

Opens automatically on first run (no callsign/location yet), and later from the
right-click menu or the S key. Returns a new config dict; the caller saves and applies it.
"""
from __future__ import annotations

import copy
import socket
import threading
from datetime import datetime

from PyQt5.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont
from PyQt5.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QColorDialog, QComboBox,
                             QDialog, QDialogButtonBox, QDoubleSpinBox, QFontComboBox,
                             QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                             QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QSlider,
                             QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from . import geo
from .config import (APP_NAME, APP_VERSION, CLUSTER_PRESETS, CONFIG_PATH, GRID_RE,
                     NOISE_LEVELS, format_grid)
from .services.propagation import BAND_ORDER, MODES

STYLE = """
QDialog, QWidget { background: #101418; color: #e8e8e8; font-size: 10pt; }
QTabWidget::pane { border: 1px solid #555; top: -1px; }
QTabBar::tab { background: #1c232b; color: #bbb; padding: 7px 16px; border: 1px solid #555;
               border-bottom: none; margin-right: 2px; }
QTabBar::tab:selected { background: #101418; color: #00c8ff; font-weight: bold; }
QGroupBox { border: 1px solid #555; margin-top: 14px; padding-top: 6px; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; color: #ff7d00; font-weight: bold; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QFontComboBox {
    background: #000; color: #fff; border: 1px solid #666; padding: 3px; selection-background-color: #00648c; }
QLineEdit:disabled, QDoubleSpinBox:disabled { color: #666; border-color: #333; }
QComboBox QAbstractItemView { background: #000; color: #fff; selection-background-color: #00648c; }
QPushButton { background: #1c232b; border: 1px solid #777; padding: 5px 14px; }
QPushButton:hover { border-color: #00c8ff; }
QPushButton:default { border-color: #00c8ff; }
QRadioButton::indicator, QCheckBox::indicator { width: 13px; height: 13px; border: 1px solid #999; background: #000; }
QRadioButton::indicator { border-radius: 7px; }
QRadioButton::indicator:checked, QCheckBox::indicator:checked { background: #00c8ff; border: 3px solid #000; outline: none; }
QRadioButton::indicator:checked { border: 1px solid #999; background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5, stop:0 #00c8ff, stop:0.55 #00c8ff, stop:0.6 #000, stop:1 #000); }
QCheckBox::indicator:checked { border: 1px solid #999; background: #00c8ff; }
QComboBox:disabled, QSpinBox:disabled { color: #666; border-color: #333; }
QLabel#hint { color: #9a9a9a; }
QLabel#ok { color: #00dc00; }
QLabel#bad { color: #ff5050; }
"""


def _hint(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("hint")
    lab.setWordWrap(True)
    return lab


class _Signals(QObject):
    result = pyqtSignal(str, bool)


class ColorButton(QPushButton):
    def __init__(self, color: str):
        super().__init__()
        self.color = QColor(color)
        self.setFixedWidth(90)
        self.clicked.connect(self._pick)
        self._paint()

    def _pick(self):
        c = QColorDialog.getColor(self.color, self, "Choose color")
        if c.isValid():
            self.color = c
            self._paint()

    def _paint(self):
        fg = "#000" if self.color.lightness() > 128 else "#fff"
        self.setText(self.color.name().upper())
        self.setStyleSheet(f"background: {self.color.name()}; color: {fg};")


class SettingsDialog(QDialog):
    def __init__(self, cfg: dict, parent=None, first_run: bool = False):
        super().__init__(parent)
        self.cfg = copy.deepcopy(cfg)
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION} - Settings")
        self.setStyleSheet(STYLE)
        self.setMinimumWidth(640)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)

        lay = QVBoxLayout(self)
        if first_run:
            welcome = QLabel(f"<b>Welcome to {APP_NAME}.</b> Enter your callsign and location "
                             "to get started. Everything can be changed later "
                             "(right-click the dashboard, or press S).")
            welcome.setWordWrap(True)
            lay.addWidget(welcome)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._station_tab(), "Station")
        self.tabs.addTab(self._display_tab(), "Display")
        self.tabs.addTab(self._cluster_tab(), "DX Cluster")
        self.tabs.addTab(self._prop_tab(), "Propagation")
        lay.addWidget(self.tabs)
        foot = _hint(f"Settings file: {CONFIG_PATH}")
        lay.addWidget(foot)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel
                              | QDialogButtonBox.Help)
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        bb.helpRequested.connect(self._help)
        lay.addWidget(bb)

    # ================================================================== station
    def _station_tab(self):
        st = self.cfg["station"]
        w = QWidget()
        v = QVBoxLayout(w)

        ident = QGroupBox("Identity")
        f = QFormLayout(ident)
        self.callsign = QLineEdit(st.get("callsign", ""))
        self.callsign.setPlaceholderText("e.g. W1AW, PY6/WA6SXU")
        self.callsign.textChanged.connect(
            lambda t: (self.callsign.setText(t.upper()) if t != t.upper() else None))
        f.addRow("Callsign:", self.callsign)
        self.place = QLineEdit(st.get("place", ""))
        self.place.setPlaceholderText("optional, e.g. Hartford, Connecticut")
        f.addRow("Location name:", self.place)
        v.addWidget(ident)

        loc = QGroupBox("Station location")
        g = QVBoxLayout(loc)
        self.mode_grid = QRadioButton("Maidenhead grid square (4 or 6 characters)")
        self.mode_ll = QRadioButton("Latitude / longitude (decimal degrees)")
        grp = QButtonGroup(self)
        grp.addButton(self.mode_grid)
        grp.addButton(self.mode_ll)
        g.addWidget(self.mode_grid)
        row = QHBoxLayout()
        row.addSpacing(24)
        self.grid = QLineEdit(st.get("grid", ""))
        self.grid.setPlaceholderText("e.g. FN31pr")
        self.grid.setMaxLength(6)
        self.grid.setFixedWidth(110)
        row.addWidget(self.grid)
        row.addStretch()
        g.addLayout(row)
        g.addWidget(self.mode_ll)
        row2 = QHBoxLayout()
        row2.addSpacing(24)
        self.lat = QDoubleSpinBox()
        self.lat.setRange(-90, 90)
        self.lat.setDecimals(4)
        self.lat.setSuffix(" °")
        self.lon = QDoubleSpinBox()
        self.lon.setRange(-180, 180)
        self.lon.setDecimals(4)
        self.lon.setSuffix(" °")
        if st.get("lat") is not None:
            self.lat.setValue(float(st["lat"]))
            self.lon.setValue(float(st["lon"]))
        row2.addWidget(QLabel("Lat"))
        row2.addWidget(self.lat)
        row2.addWidget(QLabel("Lon"))
        row2.addWidget(self.lon)
        row2.addStretch()
        g.addLayout(row2)
        g.addWidget(_hint("North and east are positive; south and west negative "
                          "(Salvador, Brazil = -12.98, -38.45)."))
        self.loc_result = QLabel()
        g.addWidget(self.loc_result)
        (self.mode_ll if st.get("location_mode") == "latlon" else self.mode_grid).setChecked(True)
        for sig in (self.mode_grid.toggled, self.grid.textChanged, self.lat.valueChanged,
                    self.lon.valueChanged):
            sig.connect(self._update_location)
        v.addWidget(loc)

        tzbox = QGroupBox("Local time")
        f2 = QFormLayout(tzbox)
        self.tz = QComboBox()
        self.tz.setEditable(True)
        self.tz.setInsertPolicy(QComboBox.NoInsert)
        self.tz.addItem("System (Windows local time)", "system")
        try:
            from zoneinfo import available_timezones
            for name in sorted(available_timezones()):
                if "/" in name and not name.startswith(("Etc/", "SystemV/", "posix/", "right/")):
                    self.tz.addItem(name, name)
        except Exception:
            pass
        cur = st.get("timezone", "system")
        idx = self.tz.findData(cur)
        self.tz.setCurrentIndex(idx if idx >= 0 else 0)
        self.tz.completer().setFilterMode(Qt.MatchContains)
        self.tz.completer().setCaseSensitivity(Qt.CaseInsensitive)
        f2.addRow("Time zone:", self.tz)
        f2.addRow(_hint("Use System to follow Windows (including daylight saving time), or pick "
                        "a zone such as America/New_York to show another time."))
        v.addWidget(tzbox)
        v.addStretch()
        self._update_location()
        return w

    def _update_location(self):
        use_grid = self.mode_grid.isChecked()
        self.grid.setEnabled(use_grid)
        self.lat.setEnabled(not use_grid)
        self.lon.setEnabled(not use_grid)
        if use_grid:
            g = self.grid.text().strip()
            if GRID_RE.match(g):
                lat, lon = geo.grid_to_latlon(g)
                self._loc_msg(f"→ {geo.format_latlon(lat, lon)} (center of {format_grid(g)})",
                              True)
            else:
                self._loc_msg("Enter a grid like FN31 or FN31pr", False)
        else:
            lat, lon = self.lat.value(), self.lon.value()
            self._loc_msg(f"→ grid {geo.latlon_to_grid(lat, lon, 6)}", True)

    def _loc_msg(self, text, ok):
        self.loc_result.setText(text)
        self.loc_result.setObjectName("ok" if ok else "bad")
        self.loc_result.setStyleSheet("")  # re-polish for the new object name
        self.loc_result.style().unpolish(self.loc_result)
        self.loc_result.style().polish(self.loc_result)

    # ================================================================== display
    def _display_tab(self):
        d = self.cfg["display"]
        w = QWidget()
        v = QVBoxLayout(w)

        mon = QGroupBox("Monitor")
        f = QFormLayout(mon)
        self.screen = QComboBox()
        self.screen.addItem("Automatic (largest screen)", "auto")
        app = QApplication.instance()
        primary = app.primaryScreen()
        for i, s in enumerate(app.screens()):
            g = s.geometry()
            px_w = round(g.width() * s.devicePixelRatio())
            px_h = round(g.height() * s.devicePixelRatio())
            model = " ".join(x for x in (s.manufacturer(), s.model()) if x).strip()
            label = f"{i + 1}: {model or s.name()}  {px_w}x{px_h} @ {s.refreshRate():.0f} Hz"
            if s.devicePixelRatio() != 1:
                label += f"  (scaling {s.devicePixelRatio() * 100:.0f}%)"
            if s is primary:
                label += "  [primary]"
            self.screen.addItem(label, s.name())
        idx = self.screen.findData(d.get("screen", "auto"))
        self.screen.setCurrentIndex(idx if idx >= 0 else 0)
        ident = QPushButton("Identify monitors")
        ident.clicked.connect(self._identify)
        row = QHBoxLayout()
        row.addWidget(self.screen, 1)
        row.addWidget(ident)
        f.addRow("Show on:", row)
        self.fullscreen = QCheckBox("Full screen (F11 toggles, Esc leaves)")
        self.fullscreen.setChecked(bool(d.get("fullscreen", True)))
        f.addRow("", self.fullscreen)
        self.win_size = QComboBox()
        for ws in ("1280x720", "1600x900", "1920x1080", "2560x1440"):
            self.win_size.addItem(ws)
        cur = "x".join(str(x) for x in d.get("window_size", [1600, 900]))
        if self.win_size.findText(cur) < 0:
            self.win_size.addItem(cur)
        self.win_size.setCurrentText(cur)
        f.addRow("Window size:", self.win_size)
        self.fullscreen.toggled.connect(lambda on: self.win_size.setEnabled(not on))
        self.win_size.setEnabled(not self.fullscreen.isChecked())
        f.addRow(_hint("The layout is designed for 16:9 at 1920x1080 and scales to any size."))
        v.addWidget(mon)

        look = QGroupBox("Appearance")
        f2 = QFormLayout(look)
        self.font_combo = QFontComboBox()
        self.font_combo.setCurrentFont(QFont(d.get("font_family", "FreeSans")))
        f2.addRow("Font:", self.font_combo)
        cs = QHBoxLayout()
        self.cs_fg = ColorButton(d.get("callsign_fg", "#FFFFFF"))
        self.cs_bg = ColorButton(d.get("callsign_bg", "#000000"))
        cs.addWidget(QLabel("text"))
        cs.addWidget(self.cs_fg)
        cs.addWidget(QLabel("background"))
        cs.addWidget(self.cs_bg)
        cs.addStretch()
        f2.addRow("Callsign colors:", cs)
        self.clock24 = QCheckBox("24-hour clock")
        self.clock24.setChecked(bool(d.get("clock_24h", True)))
        f2.addRow("", self.clock24)
        units = QHBoxLayout()
        self.u_km = QRadioButton("Kilometers")
        self.u_mi = QRadioButton("Miles")
        (self.u_mi if d.get("units") == "mi" else self.u_km).setChecked(True)
        units.addWidget(self.u_km)
        units.addWidget(self.u_mi)
        units.addStretch()
        f2.addRow("Distances:", units)
        self.dim = QSlider(Qt.Horizontal)
        self.dim.setRange(10, 90)
        self.dim.setValue(int(float(d.get("dim_level", 0.55)) * 100))
        f2.addRow("Night dim (key D):", self.dim)
        v.addWidget(look)
        v.addStretch()
        return w

    def _identify(self):
        """Flash a big number on every screen for 2.5 s."""
        self._flash = []
        for i, s in enumerate(QApplication.instance().screens()):
            lab = QLabel(str(i + 1))
            lab.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
            lab.setAlignment(Qt.AlignCenter)
            lab.setStyleSheet("background: #00648c; color: white; font-size: 160px; "
                              "font-weight: bold; border: 6px solid white;")
            g = s.geometry()
            lab.setGeometry(g.x() + g.width() // 2 - 150, g.y() + g.height() // 2 - 150, 300, 300)
            lab.show()
            self._flash.append(lab)
        QTimer.singleShot(2500, lambda: [x.close() for x in self._flash])

    # ================================================================== cluster
    def _cluster_tab(self):
        c = self.cfg["cluster"]
        w = QWidget()
        v = QVBoxLayout(w)
        box = QGroupBox("DX spot source")
        f = QFormLayout(box)
        self.preset = QComboBox()
        for name, h, p in CLUSTER_PRESETS:
            self.preset.addItem(f"{name}   {h}:{p}", (h, p))
        self.preset.addItem("Custom server...", None)
        self.host = QLineEdit(c.get("host", ""))
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(int(c.get("port", 23)))
        cur = (c.get("host", ""), int(c.get("port", 23)))
        idx = next((i for i in range(self.preset.count()) if self.preset.itemData(i) == cur),
                   self.preset.count() - 1)
        self.preset.setCurrentIndex(idx)
        self.preset.currentIndexChanged.connect(self._preset_changed)
        f.addRow("Cluster:", self.preset)
        hp = QHBoxLayout()
        hp.addWidget(self.host, 1)
        hp.addWidget(QLabel("port"))
        hp.addWidget(self.port)
        f.addRow("Host:", hp)
        self.fallback = QCheckBox("If it is down, try the other public clusters")
        self.fallback.setChecked(bool(c.get("fallback", True)))
        f.addRow("", self.fallback)
        self.login = QLineEdit(c.get("login", ""))
        self.login.setPlaceholderText("blank = station callsign")
        f.addRow("Login as:", self.login)
        self.commands = QPlainTextEdit("\n".join(c.get("commands", [])))
        self.commands.setFixedHeight(70)
        self.commands.setPlaceholderText("one per line, e.g.\nset/noft8")
        f.addRow("Commands after login:", self.commands)
        self.max_spots = QSpinBox()
        self.max_spots.setRange(20, 2000)
        self.max_spots.setValue(int(c.get("max_spots", 200)))
        f.addRow("Spots kept:", self.max_spots)
        test = QPushButton("Test connection")
        test.clicked.connect(self._test_cluster)
        self.test_result = QLabel()
        tr = QHBoxLayout()
        tr.addWidget(test)
        tr.addWidget(self.test_result, 1)
        f.addRow("", tr)
        v.addWidget(box)
        v.addWidget(_hint("Most clusters need a valid amateur callsign to log in. The Reverse "
                          "Beacon Network sends skimmer spots and is very busy. CC Cluster "
                          "(VE7CC) hides FT8 spots unless you add the command set/ft8."))
        v.addStretch()
        self._preset_changed(idx)
        self._sig = _Signals()
        self._sig.result.connect(self._test_done)
        return w

    def _preset_changed(self, idx):
        data = self.preset.itemData(idx)
        custom = data is None
        self.host.setReadOnly(not custom)
        self.port.setReadOnly(not custom)
        if not custom:
            self.host.setText(data[0])
            self.port.setValue(data[1])

    def _test_cluster(self):
        host, port = self.host.text().strip(), self.port.value()
        self.test_result.setText(f"Connecting to {host}:{port}...")
        self.test_result.setObjectName("hint")

        def work():
            try:
                with socket.create_connection((host, port), timeout=8) as s:
                    s.settimeout(6)
                    data = s.recv(4096).decode("latin-1", "replace")
                first = next((ln.strip() for ln in data.splitlines() if ln.strip()), "connected")
                self._sig.result.emit(f"OK: {first[:60]}", True)
            except Exception as exc:
                self._sig.result.emit(f"Failed: {exc}", False)

        threading.Thread(target=work, daemon=True).start()

    def _test_done(self, text, ok):
        self.test_result.setText(text)
        self.test_result.setStyleSheet(f"color: {'#00dc00' if ok else '#ff5050'};")

    # ================================================================== propagation
    def _prop_tab(self):
        pc = self.cfg["propagation"]
        w = QWidget()
        v = QVBoxLayout(w)
        box = QGroupBox("Your station (for the propagation map)")
        f = QFormLayout(box)
        self.power = QSpinBox()
        self.power.setRange(1, 2000)
        self.power.setSuffix(" W")
        self.power.setValue(int(pc.get("tx_power_w", 100)))
        f.addRow("TX power:", self.power)
        self.ant_h = QDoubleSpinBox()
        self.ant_h.setRange(2, 60)
        self.ant_h.setDecimals(1)
        self.ant_h.setSuffix(" m")
        self.ant_h.setValue(float(pc.get("antenna_height_m", 10)))
        self.ant_ft = QLabel()
        self.ant_h.valueChanged.connect(lambda m: self.ant_ft.setText(f"= {m * 3.28084:.0f} ft"))
        self.ant_h.valueChanged.emit(self.ant_h.value())
        ah = QHBoxLayout()
        ah.addWidget(self.ant_h)
        ah.addWidget(self.ant_ft)
        ah.addStretch()
        f.addRow("Dipole height:", ah)
        self.mode = QComboBox()
        for m in MODES:
            self.mode.addItem(m)
        self.mode.setCurrentText(pc.get("mode", "SSB"))
        f.addRow("Mode:", self.mode)
        self.noise = QComboBox()
        for name, val in NOISE_LEVELS:
            self.noise.addItem(name, val)
        ni = next((i for i, (_n, val) in enumerate(NOISE_LEVELS)
                   if val == float(pc.get("noise_dbw_hz_3mhz", -150))), 2)
        self.noise.setCurrentIndex(ni)
        f.addRow("Local noise:", self.noise)
        self.band = QComboBox()
        for b in BAND_ORDER:
            self.band.addItem(b)
        self.band.setCurrentText(pc.get("band", "20m"))
        f.addRow("Start-up band:", self.band)
        self.mean_flux = QCheckBox("Use 90-day mean solar flux (steadier, closer to VOACAP)")
        self.mean_flux.setChecked(bool(pc.get("use_mean_flux", True)))
        f.addRow("", self.mean_flux)
        v.addWidget(box)
        sbox = QGroupBox("Solar data")
        f2 = QFormLayout(sbox)
        self.solar_min = QSpinBox()
        self.solar_min.setRange(5, 60)
        self.solar_min.setSuffix(" min")
        self.solar_min.setValue(max(5, int(self.cfg["solar"].get("refresh_s", 300)) // 60))
        f2.addRow("NOAA refresh every:", self.solar_min)
        v.addWidget(sbox)
        v.addWidget(_hint("The map is a built-in HF model (ITU-R P.533 style) driven by live "
                          "NOAA data, recomputed hourly and when you change band."))
        v.addStretch()
        return w

    # ================================================================== save
    def _save(self):
        call = self.callsign.text().strip().upper()
        if not call or " " in call:
            self._fail(0, "Please enter your callsign.")
            return
        st = self.cfg["station"]
        if self.mode_grid.isChecked():
            g = self.grid.text().strip()
            if not GRID_RE.match(g):
                self._fail(0, "The grid square must look like FN31 or FN31pr.")
                return
            st["location_mode"] = "grid"
            st["grid"] = format_grid(g)
            st["lat"], st["lon"] = (round(x, 4) for x in geo.grid_to_latlon(g))
        else:
            st["location_mode"] = "latlon"
            st["lat"], st["lon"] = self.lat.value(), self.lon.value()
            st["grid"] = geo.latlon_to_grid(st["lat"], st["lon"], 6)
        st["callsign"] = call
        st["place"] = self.place.text().strip()
        st["timezone"] = self.tz.currentData() or "system"
        # Accept a zone typed by hand that matches an entry.
        typed = self.tz.currentText().strip()
        if self.tz.findData(typed) >= 0:
            st["timezone"] = typed

        d = self.cfg["display"]
        d["screen"] = self.screen.currentData()
        d["fullscreen"] = self.fullscreen.isChecked()
        d["window_size"] = [int(x) for x in self.win_size.currentText().split("x")]
        d["font_family"] = self.font_combo.currentFont().family()
        d["callsign_fg"] = self.cs_fg.color.name()
        d["callsign_bg"] = self.cs_bg.color.name()
        d["clock_24h"] = self.clock24.isChecked()
        d["units"] = "mi" if self.u_mi.isChecked() else "km"
        d["dim_level"] = self.dim.value() / 100

        c = self.cfg["cluster"]
        host = self.host.text().strip()
        if not host:
            self._fail(2, "Please choose a DX cluster or enter a host name.")
            return
        c["host"], c["port"] = host, self.port.value()
        c["fallback"] = self.fallback.isChecked()
        c["login"] = self.login.text().strip().upper()
        c["commands"] = [ln.strip() for ln in self.commands.toPlainText().splitlines()
                         if ln.strip()]
        c["max_spots"] = self.max_spots.value()

        pc = self.cfg["propagation"]
        pc["tx_power_w"] = self.power.value()
        pc["antenna_height_m"] = self.ant_h.value()
        pc["mode"] = self.mode.currentText()
        pc["noise_dbw_hz_3mhz"] = self.noise.currentData()
        pc["band"] = self.band.currentText()
        pc["use_mean_flux"] = self.mean_flux.isChecked()
        self.cfg["solar"]["refresh_s"] = self.solar_min.value() * 60
        self.accept()

    def _help(self):
        """Open the manual at the section for the current tab."""
        from .help import show_help
        anchors = ["station", "display", "cluster", "prop"]
        show_help(self, anchors[self.tabs.currentIndex()])

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key_F1:
            self._help()
        else:
            super().keyPressEvent(ev)

    def _fail(self, tab, msg):
        self.tabs.setCurrentIndex(tab)
        QMessageBox.warning(self, APP_NAME, msg)

    def result_config(self) -> dict:
        return self.cfg
