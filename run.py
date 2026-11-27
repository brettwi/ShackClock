"""ShackClock entry point (also the entry point of ShackClock.exe).

    ShackClock                     full screen on the monitor chosen in Settings
    ShackClock --windowed          run in a window (size from Settings or --size)
    ShackClock --screen 1          full screen on screen index 1 (0-based), this run only
    ShackClock --screenshot out.png --after 20   render, save a PNG, exit
    ShackClock --settings                        open Settings right away
    ShackClock --settings-shot out.png           save a PNG of the Settings dialog, exit
"""
from __future__ import annotations

import argparse
import logging
import sys
from logging.handlers import RotatingFileHandler

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QApplication

from shackclock import theme
from shackclock.config import APP_NAME, LOG_PATH, RESOURCE_DIR, load_config


def main() -> int:
    ap = argparse.ArgumentParser(prog=APP_NAME, description="Ham radio shack dashboard")
    ap.add_argument("--windowed", action="store_true", help="run in a window, not full screen")
    ap.add_argument("--size", default="", help="window size WxH (windowed mode)")
    ap.add_argument("--screen", type=int, default=None, help="screen index for this run")
    ap.add_argument("--band", default="", help="start with this propagation band, e.g. 15m")
    ap.add_argument("--no-overlay", action="store_true", help="start with the overlay hidden")
    ap.add_argument("--screenshot", default="", help="save a PNG of the window and exit")
    ap.add_argument("--after", type=float, default=20.0, help="seconds before --screenshot")
    ap.add_argument("--settings", action="store_true", help="open Settings right away")
    ap.add_argument("--settings-shot", default="", help="save a PNG of each Settings tab, exit")
    args = ap.parse_args()

    cfg = load_config()  # creates %APPDATA%\ShackClock
    handlers: list[logging.Handler] = [
        RotatingFileHandler(LOG_PATH, maxBytes=1_000_000, backupCount=2, encoding="utf-8")]
    if sys.stderr is not None:  # None in the windowed .exe / pythonw
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.info("%s starting; settings %s", APP_NAME,
                 "found" if cfg["station"]["callsign"] else "not set up yet")

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    icon = RESOURCE_DIR / "assets" / "shackclock.png"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    theme.load_fonts(cfg["display"]["font_family"])

    if args.settings_shot:
        from shackclock.settings_dialog import SettingsDialog
        dlg = SettingsDialog(cfg, first_run=not cfg["station"]["callsign"])
        dlg.show()
        base = args.settings_shot.rsplit(".", 1)[0]
        for i in range(dlg.tabs.count()):
            dlg.tabs.setCurrentIndex(i)
            app.processEvents()
            dlg.grab().save(f"{base}_{i + 1}.png")
        return 0

    if args.band:
        cfg["propagation"]["band"] = args.band
    if args.windowed:
        cfg["display"]["fullscreen"] = False
        if args.size:
            cfg["display"]["window_size"] = [int(v) for v in args.size.lower().split("x")]

    from shackclock.app import Controller
    ctl = Controller(app, cfg, screen_override=args.screen, overlay=not args.no_overlay)
    if not ctl.start():
        logging.info("Setup cancelled; exiting")
        return 0

    if args.settings:
        QTimer.singleShot(400, ctl.open_settings)

    if args.screenshot:
        def snap():
            ctl.win.grab().save(args.screenshot)
            logging.info("Saved screenshot %s", args.screenshot)
            app.quit()
        QTimer.singleShot(int(args.after * 1000), snap)

    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
