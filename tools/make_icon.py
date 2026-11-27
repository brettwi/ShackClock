"""Draw the ShackClock icon (azimuthal disc with gray line and a DE dot) and save
assets/shackclock.ico with 16-256 px sizes. Run: python tools/make_icon.py"""
import math
import struct
import sys
from pathlib import Path

from PyQt5.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen

ROOT = Path(__file__).resolve().parent.parent


def draw(size: int) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    c = size / 2
    r = size * 0.46
    disc = QPainterPath()
    disc.addEllipse(QPointF(c, c), r, r)
    p.fillPath(disc, QColor(16, 40, 96))
    p.setClipPath(disc)
    # land blobs
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(80, 130, 72))
    p.drawEllipse(QRectF(c - r * 0.55, c - r * 0.1, r * 0.55, r * 0.9))
    p.drawEllipse(QRectF(c + r * 0.05, c - r * 0.75, r * 0.6, r * 0.7))
    # night half with soft gray line
    night = QPainterPath()
    night.addRect(QRectF(c + r * 0.15, 0, size, size))
    p.fillPath(night, QColor(0, 0, 0, 150))
    p.setClipping(False)
    # range ring + rim
    p.setBrush(Qt.NoBrush)
    if size >= 32:
        p.setPen(QPen(QColor(220, 220, 220, 110), max(1.0, size / 64), Qt.DashLine))
        p.drawEllipse(QPointF(c, c), r * 0.5, r * 0.5)
    p.setPen(QPen(QColor(150, 150, 150), max(1.0, size / 32)))
    p.drawEllipse(QPointF(c, c), r, r)
    # DE dot and DX path
    p.setPen(QPen(QColor(0, 255, 0), max(1.0, size / 24)))
    p.drawLine(QPointF(c, c), QPointF(c + r * 0.55 * math.cos(-0.9), c + r * 0.55 * math.sin(-0.9)))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 125, 0))
    p.drawEllipse(QPointF(c, c), size * 0.09, size * 0.09)
    p.end()
    return img


def png_bytes(img: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(ba)


def main():
    QGuiApplication(sys.argv)
    sizes = [16, 24, 32, 48, 64, 128, 256]
    pngs = [png_bytes(draw(s)) for s in sizes]
    # ICO container with PNG-compressed entries (supported since Windows Vista).
    out = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    for s, data in zip(sizes, pngs):
        out += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    out += b"".join(pngs)
    dest = ROOT / "assets" / "shackclock.ico"
    dest.parent.mkdir(exist_ok=True)
    dest.write_bytes(out)
    draw(256).save(str(ROOT / "assets" / "shackclock.png"))
    # Installer header image (Inno Setup wants a BMP; white background, 2x for high DPI).
    for name, px in (("wizard_small.bmp", 58), ("wizard_small_2x.bmp", 116)):
        bmp = QImage(px, px, QImage.Format_RGB32)
        bmp.fill(Qt.white)
        p = QPainter(bmp)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(QRectF(0, 0, px, px), draw(px))
        p.end()
        bmp.save(str(ROOT / "assets" / name), "BMP")
    print("wrote", dest)


if __name__ == "__main__":
    main()
