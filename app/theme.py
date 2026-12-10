"""PulsePad - paleta, tipografias y estilos."""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

# --- paleta -----------------------------------------------------------------
BG_TOP = "#050710"
BG_BOTTOM = "#080d18"
PANEL = "#0a1020"
PANEL_2 = "#0c1526"
BORDER = "#16233a"
TEXT = "#e8f1ff"
MUTED = "#6f82a2"
DIM = "#3f4f6a"
CYAN = "#2be8ff"
CYAN_DEEP = "#0e6f85"
VIOLET = "#9b6bff"
MAGENTA = "#ff3ddc"
GREEN = "#35f0a4"
AMBER = "#ffb340"
RED = "#ff3d6e"

_families: set[str] | None = None


def _families_set() -> set[str]:
    global _families
    if _families is None:
        _families = {f.lower() for f in QFontDatabase.families()}
    return _families


def font(size: float, weight: QFont.Weight = QFont.Weight.Normal,
         family: tuple[str, ...] = ("Bahnschrift", "Segoe UI Variable Display", "Segoe UI"),
         spacing: float = 0.0) -> QFont:
    fams = _families_set()
    chosen = next((f for f in family if f.lower() in fams), family[-1])
    f = QFont(chosen, int(size))
    f.setWeight(weight)
    if spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return f


def mono(size: float, weight: QFont.Weight = QFont.Weight.Medium, spacing: float = 0.6) -> QFont:
    return font(size, weight, ("Cascadia Mono", "Cascadia Code", "Consolas", "Courier New"), spacing)


def c(color: str, alpha: int | None = None) -> QColor:
    col = QColor(color)
    if alpha is not None:
        col.setAlpha(alpha)
    return col


def apply_palette(app: QApplication) -> None:
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, c(BG_TOP))
    pal.setColor(QPalette.ColorRole.WindowText, c(TEXT))
    pal.setColor(QPalette.ColorRole.Base, c(PANEL))
    pal.setColor(QPalette.ColorRole.Text, c(TEXT))
    pal.setColor(QPalette.ColorRole.Button, c(PANEL))
    pal.setColor(QPalette.ColorRole.ButtonText, c(TEXT))
    pal.setColor(QPalette.ColorRole.Highlight, c(CYAN))
    pal.setColor(QPalette.ColorRole.HighlightedText, c("#04080f"))
    pal.setColor(QPalette.ColorRole.ToolTipBase, c(PANEL_2))
    pal.setColor(QPalette.ColorRole.ToolTipText, c(TEXT))
    app.setPalette(pal)
