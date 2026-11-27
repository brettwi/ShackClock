"""In-app Help window: shows the bundled user manual (docs/manual/index.html) offline."""
from __future__ import annotations

from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton, QTextBrowser,
                             QVBoxLayout)

from .config import APP_NAME, RESOURCE_DIR

MANUAL = RESOURCE_DIR / "docs" / "manual" / "index.html"

_window: "HelpWindow | None" = None


class HelpWindow(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} Help")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        self.resize(980, 760)
        self.setStyleSheet("QDialog { background: #101418; color: #e8e8e8; }"
                           "QTextBrowser { background: #101418; color: #e8e8e8; border: none; }"
                           "QPushButton { background: #1c232b; color: #e8e8e8; border: 1px solid #777;"
                           " padding: 5px 14px; } QPushButton:hover { border-color: #00c8ff; }")
        lay = QVBoxLayout(self)
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        lay.addWidget(self.view)
        row = QHBoxLayout()
        back = QPushButton("Back")
        back.clicked.connect(self.view.backward)
        top = QPushButton("Contents")
        top.clicked.connect(lambda: self.show_section(""))
        browser = QPushButton("Open in web browser")
        browser.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(MANUAL))))
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        for b in (back, top, browser):
            row.addWidget(b)
        row.addStretch()
        row.addWidget(close)
        lay.addLayout(row)
        if not MANUAL.exists():
            lay.insertWidget(0, QLabel(f"Manual not found: {MANUAL}"))

    def show_section(self, anchor: str = ""):
        url = QUrl.fromLocalFile(str(MANUAL))
        if anchor:
            url.setFragment(anchor)
        self.view.setSource(url)
        if anchor:
            self.view.scrollToAnchor(anchor)


def show_help(parent=None, anchor: str = ""):
    """Open (or raise) the single Help window at an optional section anchor."""
    global _window
    if _window is None:
        _window = HelpWindow(None)
    _window.show_section(anchor)
    _window.show()
    _window.raise_()
    _window.activateWindow()
