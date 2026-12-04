#!/usr/bin/env python3
"""Erzeugt icon.ico (Hemd mit Flicken auf Kleiderbügel). Aufruf: python make_icon.py"""

import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPolygonF

SIZES = [16, 24, 32, 48, 64, 128, 256]
BG = QColor("#2F5D62")
CREAM = QColor("#F2E8D5")
GOLD = QColor("#D9A441")
PATCH = QColor("#C9744A")
SHADOW = QColor("#D8CBB0")


def draw(size: int) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 256, size / 256)

    # Hintergrund
    p.setPen(Qt.NoPen)
    p.setBrush(BG)
    p.drawRoundedRect(QRectF(8, 8, 240, 240), 52, 52)

    # Kleiderbügel
    pen = QPen(GOLD, 9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    hook = QPainterPath(QPointF(128, 72))
    hook.lineTo(128, 56)
    hook.cubicTo(128, 30, 158, 30, 158, 50)
    p.drawPath(hook)
    p.drawLine(QPointF(128, 72), QPointF(50, 110))
    p.drawLine(QPointF(128, 72), QPointF(206, 110))

    # Hemd
    shirt = QPainterPath()
    shirt.addPolygon(QPolygonF([
        QPointF(98, 80), QPointF(58, 102), QPointF(32, 150), QPointF(62, 166),
        QPointF(78, 140), QPointF(78, 216), QPointF(178, 216), QPointF(178, 140),
        QPointF(194, 166), QPointF(224, 150), QPointF(198, 102), QPointF(158, 80),
    ]))
    neck = QPainterPath(QPointF(158, 80))
    neck.quadTo(128, 108, 98, 80)
    shirt.addPath(neck)
    p.setPen(QPen(SHADOW, 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(CREAM)
    p.drawPath(shirt.simplified())

    # Flicken mit Nahtstichen (gebrauchte, geflickte Kleidung)
    patch = QRectF(100, 148, 44, 44)
    p.setPen(Qt.NoPen)
    p.setBrush(PATCH)
    p.drawRoundedRect(patch, 6, 6)
    stitch = QPen(CREAM, 3, Qt.CustomDashLine, Qt.RoundCap)
    stitch.setDashPattern([2.0, 2.0])
    p.setPen(stitch)
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(patch.adjusted(5, 5, -5, -5), 3, 3)

    p.end()
    return img


def png_bytes(img: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(ba)


def main() -> int:
    images = [(s, png_bytes(draw(s))) for s in SIZES]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, data = b"", b""
    for size, png in images:
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset)
        data += png
        offset += len(png)
    out = Path(__file__).with_name("icon.ico")
    out.write_bytes(header + entries + data)
    print(f"geschrieben: {out} ({out.stat().st_size} Bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
