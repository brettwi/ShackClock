"""Colors and fonts, modeled on HamClock's palette (black background, gray pane frames,
orange DE, green DX, white clock) with a few dark-room tweaks."""
from __future__ import annotations

import logging

from PyQt5.QtGui import QColor, QFont, QFontDatabase

from .config import RESOURCE_DIR as ROOT

log = logging.getLogger(__name__)

BG = QColor(0, 0, 0)
FRAME = QColor(127, 127, 127)       # HamClock GRAY pane borders
TEXT = QColor(255, 255, 255)
TEXT_DIM = QColor(170, 170, 170)
LABEL = QColor(150, 150, 150)
DE_COLOR = QColor(255, 125, 0)      # HamClock DE orange
DX_COLOR = QColor(0, 255, 0)        # HamClock DX green
CLOCK = QColor(255, 255, 255)
TITLE = QColor(0, 200, 255)         # pane titles (cyan, as in HamClock plot captions)
GOOD = QColor(0, 220, 0)
FAIR = QColor(255, 220, 0)
POOR = QColor(255, 50, 50)
CLOSED = QColor(90, 90, 90)
SELECT = QColor(0, 200, 255)

# Band colors (HamClock-style rainbow, low bands red -> high bands violet).
BAND_COLORS = {
    "160m": QColor(255, 80, 80),
    "80m": QColor(255, 140, 50),
    "60m": QColor(255, 190, 60),
    "40m": QColor(255, 230, 0),
    "30m": QColor(150, 255, 60),
    "20m": QColor(40, 230, 120),
    "17m": QColor(0, 220, 220),
    "15m": QColor(60, 160, 255),
    "12m": QColor(150, 120, 255),
    "10m": QColor(230, 100, 255),
    "6m": QColor(255, 120, 200),
}

# NCDXF beacon band colors (as drawn on the HamClock map).
BEACON_BAND_COLORS = [QColor(255, 60, 60), QColor(255, 160, 0), QColor(255, 255, 0),
                      QColor(0, 230, 0), QColor(80, 160, 255)]

_family = "Arial"


def load_fonts(preferred: str) -> str:
    """Register bundled FreeSans and return the family name to use."""
    global _family
    for name in ("FreeSans.ttf", "FreeSansBold.ttf"):
        path = ROOT / "fonts" / name
        if path.exists():
            if QFontDatabase.addApplicationFont(str(path)) < 0:
                log.warning("Could not load font %s", path)
    families = set(QFontDatabase().families())
    _family = preferred if preferred in families else "Arial"
    if _family != preferred:
        log.warning("Font %s not available; using %s", preferred, _family)
    return _family


def font(px: float, bold: bool = False) -> QFont:
    f = QFont(_family)
    f.setPixelSize(max(6, int(round(px))))
    f.setBold(bold)
    f.setHintingPreference(QFont.PreferFullHinting)
    return f


def severity_color(value: float, fair: float, poor: float) -> QColor:
    """Green below ``fair``, yellow below ``poor``, red at/above ``poor``."""
    if value >= poor:
        return POOR
    if value >= fair:
        return FAIR
    return GOOD


def reliability_color(rel: float) -> QColor:
    """VOACAP-like reliability scale; matches the map overlay colormap."""
    from .services.propagation import REL_STOPS
    r = max(0.0, min(100.0, rel))
    for (v0, c0), (v1, c1) in zip(REL_STOPS, REL_STOPS[1:]):
        if r <= v1:
            f = (r - v0) / (v1 - v0) if v1 > v0 else 0
            return QColor(*(int(c0[i] + (c1[i] - c0[i]) * f) for i in range(3)))
    return QColor(*REL_STOPS[-1][1])
