"""Render the screenshots used by the user manual (docs/manual/img/).

Uses a throwaway settings folder with the example station N0CALL / FN31pr so the manual
shows no real operator's details. The DX cluster login is taken from --login (a real call
is needed to log in); it is never shown on screen.

    python tools/manual_shots.py --login YOURCALL
"""
import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "manual" / "img"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", required=True, help="your callsign, used only to log in")
    args = ap.parse_args()
    os.environ["APPDATA"] = tempfile.mkdtemp()
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, str(ROOT))

    from PyQt5.QtCore import QTimer
    from PyQt5.QtWidgets import QApplication
    from shackclock import config, theme
    from shackclock.settings_dialog import SettingsDialog

    OUT.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv)
    cfg = config.load_config()
    theme.load_fonts(cfg["display"]["font_family"])

    # First-run window (empty settings).
    dlg = SettingsDialog(cfg, first_run=True)
    dlg.show()
    app.processEvents()
    dlg.grab().save(str(OUT / "first_run.png"))
    dlg.close()

    cfg["station"].update(callsign="N0CALL", grid="FN31pr", place="Example Town, CT",
                          timezone="America/New_York")
    dlg = SettingsDialog(cfg)
    dlg.show()
    for i, name in enumerate(("station", "display", "cluster", "propagation")):
        dlg.tabs.setCurrentIndex(i)
        app.processEvents()
        dlg.grab().save(str(OUT / f"settings_{name}.png"))
    dlg.close()

    cfg["cluster"]["login"] = args.login   # set after the Settings shots: never shown
    cfg["display"].update(fullscreen=False, window_size=[1600, 900])
    config.save_config(cfg)
    from shackclock.app import Controller
    ctl = Controller(app, config.load_config())
    ctl.start()
    ctl.win.resize(1600, 900)

    def snap():
        ctl.win.grab().save(str(OUT / "dashboard.png"))
        app.quit()

    QTimer.singleShot(16000, snap)
    app.exec_()
    print("wrote", sorted(p.name for p in OUT.glob("*.png")))


if __name__ == "__main__":
    main()
