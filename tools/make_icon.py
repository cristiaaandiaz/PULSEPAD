"""Genera icon.ico con el mismo simbolo que la app."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPixmap

from app import theme as T


def main() -> int:
    QGuiApplication(sys.argv)
    base = QPixmap(256, 256)
    base.fill(Qt.GlobalColor.transparent)
    p = QPainter(base)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setBrush(QColor("#070b14"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(QRectF(4, 4, 248, 248), 56, 56)
    rect = QRectF(38, 38, 180, 180)
    p.setBrush(Qt.BrushStyle.NoBrush)
    pen = QPen(QColor(T.CYAN), 20)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.drawArc(rect, 30 * 16, 260 * 16)
    pen.setColor(QColor(T.VIOLET))
    p.setPen(pen)
    p.drawArc(rect, 210 * 16, 120 * 16)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(T.CYAN))
    p.drawEllipse(rect.center(), 26, 26)
    p.end()

    target = Path(__file__).resolve().parent.parent / "icon.ico"
    ok = base.save(str(target), "ICO")
    if not ok:
        print("no se pudo escribir icon.ico")
    print("icono:", target, "ok" if ok else "fallo")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
