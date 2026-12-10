"""PulsePad - monitor de DualShock 4 / DualSense con ajustes de baja latencia."""
from __future__ import annotations

import faulthandler
import os
import sys
import traceback
from pathlib import Path

LOG_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "PulsePad"
_LOG_FILE = None


def _setup_logging() -> None:
    """En el .exe no hay consola: todo (incluidos fallos nativos) va a crash.log."""
    global _LOG_FILE
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        _LOG_FILE = open(LOG_DIR / "crash.log", "a", buffering=1, encoding="utf-8")
    except Exception:
        return
    if getattr(sys, "frozen", False):
        sys.stdout = _LOG_FILE
        sys.stderr = _LOG_FILE
    faulthandler.enable(file=_LOG_FILE, all_threads=True)

    def hook(exc_type, exc, tb):
        traceback.print_exception(exc_type, exc, tb, file=_LOG_FILE)
        _LOG_FILE.flush()

    sys.excepthook = hook


_setup_logging()

sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication

from app import theme as T
from app.controller import ControllerMonitor, init_sdl
from app.window import MainWindow


def build_icon() -> QIcon:
    pm = QPixmap(96, 96)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    rect = QRectF(10, 10, 76, 76)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(T.CYAN), 6))
    p.drawArc(rect, 30 * 16, 260 * 16)
    p.setPen(QPen(QColor(T.VIOLET), 6))
    p.drawArc(rect, 210 * 16, 120 * 16)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(T.CYAN))
    p.drawEllipse(rect.center(), 11, 11)
    p.end()
    return QIcon(pm)


def main() -> int:
    if "--check" in sys.argv:
        from app.diagnose import run as diagnose

        try:
            return diagnose()
        except Exception as exc:
            print("error en el diagnostico:", exc)
            return 1

    demo = "--demo" in sys.argv
    app = QApplication(sys.argv)
    T.apply_palette(app)
    app.setWindowIcon(build_icon())

    try:
        init_sdl()
    except Exception as exc:  # sin SDL el monitor simplemente no vera el mando
        print("aviso: SDL no inicializo:", exc)

    monitor = ControllerMonitor()
    monitor.demo = demo

    window = MainWindow(monitor, demo=demo)
    screen = app.primaryScreen().availableGeometry()
    window.move(screen.center() - window.rect().center())
    window.show()
    monitor.start()

    try:
        return app.exec()
    finally:
        monitor.stop()


if __name__ == "__main__":
    raise SystemExit(main())
