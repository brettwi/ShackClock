"""Main window: lays out the panels on a 1920x1080 design grid and drives the 1 s clock."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from PyQt5.QtCore import QObject, QRect, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtWidgets import QAction, QApplication, QMenu, QMessageBox, QWidget

from . import theme
from .config import APP_AUTHOR, APP_FEEDBACK, APP_NAME, APP_VERSION, CONFIG_PATH, is_configured, save_config
from .datahub import DataHub
from .panels.bands import BandsPanel
from .panels.beacons import BeaconPanel
from .panels.clock import CallsignPanel, ClockPanel
from .panels.info import DEPanel, DXPanel
from .panels.map import MapPanel
from .panels.prop import PropPanel
from .panels.solar import SolarPanel
from .panels.spots import SpotsPanel

log = logging.getLogger(__name__)

DESIGN_W, DESIGN_H = 1920, 1080

# name, panel class, (x, y, w, h) in design pixels (1920x1080).
# Remove a line to drop a panel; panels only depend on the DataHub, never on each other.
LAYOUT = [
    ("callsign", CallsignPanel, (0, 0, 600, 100)),
    ("clock", ClockPanel, (0, 100, 600, 230)),
    ("solar", SolarPanel, (600, 0, 330, 330)),
    ("bands", BandsPanel, (930, 0, 330, 330)),
    ("beacons", BeaconPanel, (1260, 0, 330, 330)),
    ("dx", DXPanel, (1590, 0, 330, 330)),
    ("de", DEPanel, (0, 330, 420, 365)),
    ("prop", PropPanel, (0, 695, 420, 385)),
    ("map", MapPanel, (420, 330, 800, 750)),
    ("spots", SpotsPanel, (1220, 330, 700, 750)),
]


class DimOverlay(QWidget):
    """Translucent black layer over everything for a dark shack at night (key D)."""

    def __init__(self, parent, level: float):
        super().__init__(parent)
        self.level = level
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, int(255 * self.level)))


class MainWindow(QWidget):
    settings_requested = pyqtSignal()
    closed = pyqtSignal()

    def __init__(self, cfg: dict):
        super().__init__()
        self.cfg = cfg
        self.setWindowTitle(f"{APP_NAME} - {cfg['station']['callsign']}")
        self.setStyleSheet("background: black;")
        self.hub = DataHub(cfg)
        self.panels: dict[str, QWidget] = {}
        for name, cls, _rect in LAYOUT:
            self.panels[name] = cls(self.hub, self)
        if "prop" in self.panels and "map" in self.panels:
            self.panels["prop"].on_toggle_overlay = self.panels["map"].toggle_overlay
        self.dim = DimOverlay(self, cfg["display"]["dim_level"])
        self.hub.settings_requested.connect(self.settings_requested)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        self._schedule_tick()
        self.hub.start()

    # Fire just after each UTC second boundary so the display never lags or skips.
    def _schedule_tick(self):
        now = datetime.now(timezone.utc)
        ms = 1000 - now.microsecond // 1000 + 5
        self._timer.start(ms)

    def _tick(self):
        now = datetime.now(timezone.utc)
        self.hub.tick.emit(now)
        self._schedule_tick()

    def resizeEvent(self, ev):
        w, h = self.width(), self.height()
        scale = min(w / DESIGN_W, h / DESIGN_H)
        self.hub.scale = scale
        ox = (w - DESIGN_W * scale) / 2
        oy = (h - DESIGN_H * scale) / 2
        for name, _cls, (x, y, rw, rh) in LAYOUT:
            x0, y0 = round(ox + x * scale), round(oy + y * scale)
            x1, y1 = round(ox + (x + rw) * scale), round(oy + (y + rh) * scale)
            self.panels[name].setGeometry(QRect(x0, y0, x1 - x0, y1 - y0))
        self.dim.setGeometry(self.rect())
        self.dim.raise_()
        super().resizeEvent(ev)

    def keyPressEvent(self, ev):
        k = ev.key()
        if k in (Qt.Key_Q,) or (k == Qt.Key_W and ev.modifiers() & Qt.ControlModifier):
            self.close()
        elif k == Qt.Key_Escape and self.isFullScreen():
            self.showNormal()
        elif k == Qt.Key_F11:
            self.showNormal() if self.isFullScreen() else self.showFullScreen()
        elif k == Qt.Key_S:
            self.settings_requested.emit()
        elif k == Qt.Key_F1:
            from .help import show_help
            show_help(self)
        elif k == Qt.Key_D:
            self.dim.setVisible(not self.dim.isVisible())
            self.dim.raise_()
        elif k == Qt.Key_P and "map" in self.panels:
            self.panels["map"].toggle_overlay()
        elif Qt.Key_1 <= k <= Qt.Key_9:
            from .services.propagation import BAND_ORDER
            self.hub.set_band(BAND_ORDER[k - Qt.Key_1])
        else:
            super().keyPressEvent(ev)

    def contextMenuEvent(self, ev):
        m = QMenu(self)
        m.setStyleSheet("QMenu { background: #101418; color: #e8e8e8; border: 1px solid #777; }"
                        "QMenu::item:selected { background: #00648c; }")

        def add(text, fn, shortcut=""):
            a = QAction(text + (f"\t{shortcut}" if shortcut else ""), m)
            a.triggered.connect(fn)
            m.addAction(a)

        add("Settings...", self.settings_requested.emit, "S")
        add("Help", self._help, "F1")
        m.addSeparator()
        add("Exit full screen" if self.isFullScreen() else "Full screen",
            lambda: self.showNormal() if self.isFullScreen() else self.showFullScreen(), "F11")
        add("Night dim on/off", self._toggle_dim, "D")
        if "map" in self.panels:
            add("Propagation overlay on/off", self.panels["map"].toggle_overlay, "P")
        m.addSeparator()
        add(f"About {APP_NAME}", self._about)
        add("Quit", self.close, "Q")
        m.exec_(ev.globalPos())

    def _help(self):
        from .help import show_help
        show_help(self)

    def _toggle_dim(self):
        self.dim.setVisible(not self.dim.isVisible())
        self.dim.raise_()

    def _about(self):
        box = QMessageBox(self)
        box.setWindowTitle(f"About {APP_NAME}")
        box.setTextFormat(Qt.RichText)
        box.setTextInteractionFlags(Qt.TextBrowserInteraction)     # clickable email link
        box.setText(
            f"<b>{APP_NAME} {APP_VERSION}</b><br>Ham radio shack dashboard.<br><br>"
            f"Author: {APP_AUTHOR}<br>"
            f"Feedback: <a href='mailto:{APP_FEEDBACK}?subject={APP_NAME}%20{APP_VERSION}%20feedback'>"
            f"{APP_FEEDBACK}</a><br><br>"
            "Solar data: NOAA SWPC. Spots: public DX clusters. Country data: AD1C cty.dat.<br>"
            "Map: Natural Earth (public domain). Font: GNU FreeFont.<br><br>"
            "Free software under the GNU General Public License v3, provided \"as is\", "
            "without warranty of any kind, including fitness for a particular purpose.<br><br>"
            f"Settings: {CONFIG_PATH}")
        box.setIconPixmap(self.windowIcon().pixmap(64, 64))
        from PyQt5.QtWidgets import QLabel
        for label in box.findChildren(QLabel):
            label.setOpenExternalLinks(True)                        # email link opens mail
        box.exec_()

    def closeEvent(self, ev):
        self.hub.stop()
        super().closeEvent(ev)
        self.closed.emit()


def pick_screen(app: QApplication, choice):
    """choice: "auto", a screen name saved by Settings (e.g. DISPLAY2), or a 0-based index."""
    screens = app.screens()
    if isinstance(choice, int) and 0 <= choice < len(screens):
        return screens[choice]
    for s in screens:
        if isinstance(choice, str) and choice != "auto" and s.name() == choice:
            return s
    # "auto": the screen with the most logical pixels (the 24-inch monitor at 100%
    # scaling beats the laptop panel at 150%); ties go to a non-primary screen.
    primary = app.primaryScreen()
    return max(screens, key=lambda s: (s.geometry().width() * s.geometry().height(),
                                       s is not primary))


class Controller(QObject):
    """Owns the main window: first-run setup, Settings, and rebuilding after changes."""

    def __init__(self, app: QApplication, cfg: dict, screen_override=None, overlay=True):
        super().__init__()
        self.app = app
        self.cfg = cfg
        self.screen_override = screen_override
        self.overlay = overlay
        self.win: MainWindow | None = None
        self._rebuilding = False
        app.setQuitOnLastWindowClosed(False)

    def start(self) -> bool:
        if not is_configured(self.cfg):
            from .settings_dialog import SettingsDialog
            dlg = SettingsDialog(self.cfg, first_run=True)
            if not dlg.exec_():
                return False
            self.cfg = dlg.result_config()
            save_config(self.cfg)
        self.show_window()
        return True

    def show_window(self):
        cfg = self.cfg
        theme.load_fonts(cfg["display"]["font_family"])
        win = MainWindow(cfg)
        if not self.overlay and "map" in win.panels:
            win.panels["map"].show_overlay = False
        win.settings_requested.connect(self.open_settings)
        win.closed.connect(self._window_closed)
        choice = (self.screen_override if self.screen_override is not None
                  else cfg["display"]["screen"])
        screen = pick_screen(self.app, choice)
        geo = screen.geometry()
        log.info("Screen %s: %dx%d logical @ %.2fx, %.0f Hz", screen.name(), geo.width(),
                 geo.height(), screen.devicePixelRatio(), screen.refreshRate())
        win.winId()                          # create the native window first
        win.windowHandle().setScreen(screen)
        if cfg["display"]["fullscreen"]:
            win.setGeometry(geo)
            win.showFullScreen()
        else:
            w, h = cfg["display"].get("window_size", [1600, 900])
            w, h = min(w, geo.width()), min(h, geo.height())
            win.resize(w, h)
            win.move(geo.x() + (geo.width() - w) // 2, geo.y() + (geo.height() - h) // 2)
            win.show()
        self.win = win

    def open_settings(self):
        from .settings_dialog import SettingsDialog
        dlg = SettingsDialog(self.cfg, parent=self.win)
        if dlg.exec_():
            self.cfg = dlg.result_config()
            save_config(self.cfg)
            self.screen_override = None      # the user picked a monitor in Settings
            self.rebuild()

    def rebuild(self):
        old = self.win
        self._rebuilding = True
        self.show_window()
        if old is not None:
            old.close()
            old.deleteLater()
        self._rebuilding = False

    def _window_closed(self):
        if not self._rebuilding:
            self.app.quit()
