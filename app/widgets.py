"""Widgets dibujados a mano: medidor, sparkline, pastillas, switches, pad."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush, QColor, QFontMetricsF, QLinearGradient, QPainter, QPainterPath,
    QPen, QPixmap, QRadialGradient,
)
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import theme as T


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _paint_base(p: QPainter) -> None:
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)


def _txt(p: QPainter, rect: QRectF, text: str, font, color: QColor,
         flags: int = Qt.AlignmentFlag.AlignCenter) -> None:
    p.setFont(font)
    p.setPen(color)
    p.drawText(rect, int(flags), text)


def _radial(center: QPointF, radius: float, color: QColor, inner: int = 190) -> QRadialGradient:
    g = QRadialGradient(center, radius)
    c0 = QColor(color)
    c0.setAlpha(inner)
    c1 = QColor(color)
    c1.setAlpha(0)
    g.setColorAt(0.0, c0)
    g.setColorAt(1.0, c1)
    return g


def _glow_arc(p: QPainter, rect: QRectF, start: float, span: float, color: QColor,
              width: float) -> None:
    for factor, alpha in ((2.4, 26), (1.6, 55), (1.0, 255)):
        pen = QPen(QColor(color.red(), color.green(), color.blue(),
                          min(255, int(alpha * color.alpha() / 255))), width * factor)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(rect, int(start * 16), int(span * 16))


# --------------------------------------------------------------------------- #
# fondo de la ventana
# --------------------------------------------------------------------------- #
class Shell(QFrame):
    """Panel raiz: gradiente, rejilla, resplandores y arrastre de ventana."""

    EDGE = 9

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self._grab = None
        self._bg: QPixmap | None = None
        self._bg_size = (0, 0)

    def resizeEvent(self, event) -> None:
        self._bg = None  # el fondo se rehace solo cuando cambia el tamaño
        super().resizeEvent(event)

    def paintEvent(self, event) -> None:
        size = (self.width(), self.height())
        if self._bg is None or self._bg_size != size:
            self._bg = self._render_bg(*size)
            self._bg_size = size
        p = QPainter(self)
        p.drawPixmap(0, 0, self._bg)

    def _render_bg(self, w: int, h: int) -> QPixmap:
        """Gradiente, rejilla, resplandores y borde: se dibujan una sola vez."""
        ratio = self.devicePixelRatioF()
        pm = QPixmap(max(1, int(w * ratio)), max(1, int(h * ratio)))
        pm.setDevicePixelRatio(ratio)
        pm.fill(Qt.GlobalColor.transparent)

        p = QPainter(pm)
        _paint_base(p)
        m = 10
        rect = QRectF(m, m, w - 2 * m, h - 2 * m)
        radius = 20

        # sombra suave
        for i in range(6, 0, -1):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 12))
            p.drawRoundedRect(rect.adjusted(-i, -i, i, i), radius + i, radius + i)

        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        p.save()
        p.setClipPath(path)

        bg = QLinearGradient(rect.topLeft(), rect.bottomRight())
        bg.setColorAt(0.0, QColor("#070b14"))
        bg.setColorAt(0.55, QColor("#060911"))
        bg.setColorAt(1.0, QColor("#0a0f1d"))
        p.fillPath(path, QBrush(bg))

        # rejilla
        p.setPen(QPen(QColor(90, 130, 180, 12), 1))
        step = 42
        x = rect.left() + step
        while x < rect.right():
            p.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
            x += step
        y = rect.top() + step
        while y < rect.bottom():
            p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            y += step

        # resplandores
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_radial(QPointF(rect.left() + 120, rect.top() + 40), 460, QColor(T.CYAN), 34))
        p.drawRect(rect)
        p.setBrush(_radial(QPointF(rect.right() - 80, rect.bottom() - 40), 520,
                           QColor(T.VIOLET), 40))
        p.drawRect(rect)
        p.restore()

        # borde
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(43, 232, 255, 46), 1))
        p.drawRoundedRect(rect, radius, radius)
        p.setPen(QPen(QColor(255, 255, 255, 14), 1))
        p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), radius - 1, radius - 1)
        p.end()
        return pm

    # arrastre / redimensionado nativo
    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)
        pos = event.position()
        w, h = self.width(), self.height()
        e = self.EDGE + 6
        edges = Qt.Edge(0)
        if pos.y() < e:
            edges |= Qt.Edge.TopEdge
        if pos.y() > h - e:
            edges |= Qt.Edge.BottomEdge
        if pos.x() < e:
            edges |= Qt.Edge.LeftEdge
        if pos.x() > w - e:
            edges |= Qt.Edge.RightEdge

        handle = self.window().windowHandle()
        if edges and handle is not None and handle.startSystemResize(edges):
            return
        if pos.y() >= 72:
            return super().mousePressEvent(event)
        if handle is not None and handle.startSystemMove():
            return

        # plan B: si Windows no cede el arrastre nativo, lo hacemos a mano
        self._grab = event.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
        self.grabMouse()
        event.accept()

    def mouseMoveEvent(self, event) -> None:
        if getattr(self, "_grab", None) is not None:
            if event.buttons() & Qt.MouseButton.LeftButton:
                self.window().move(event.globalPosition().toPoint() - self._grab)
            else:
                self._grab = None
                self.releaseMouse()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if getattr(self, "_grab", None) is not None:
            self._grab = None
            self.releaseMouse()
        super().mouseReleaseEvent(event)


# --------------------------------------------------------------------------- #
# pastilla de estado
# --------------------------------------------------------------------------- #
class StatusPill(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(34)
        self._on = False
        self._text = "DESCONECTADO"
        self._sub = ""
        self._phase = 0.0
        self._pulse = 0.0
        self._resize_to_text()

    def _resize_to_text(self) -> None:
        fm = QFontMetricsF(T.font(8.5, T.QFont.Weight.DemiBold, spacing=1.8))
        width = fm.horizontalAdvance(self._text) + 46
        if self._sub:
            width += QFontMetricsF(T.mono(8, T.QFont.Weight.Medium)).horizontalAdvance(self._sub) + 12
        self.setFixedWidth(int(width))

    def set_state(self, on: bool, text: str, sub: str = "") -> None:
        if (on, text, sub) != (self._on, self._text, self._sub):
            self._on, self._text, self._sub = on, text, sub
            self._resize_to_text()
            self.update()

    def tick(self, dt: float) -> None:
        self._phase += dt
        if not self._on:
            return
        # el pulso no necesita 50 fps: 20 fps se ve igual y cuesta la mitad
        self._pulse += dt
        if self._pulse >= 0.05:
            self._pulse = 0.0
            self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        _paint_base(p)
        h = self.height()
        accent = QColor(T.GREEN if self._on else T.RED)
        fm = QFontMetricsF(T.font(8.5, T.QFont.Weight.DemiBold, spacing=1.8))
        text_w = fm.horizontalAdvance(self._text)
        sub_w = 0
        sub_font = T.mono(8, T.QFont.Weight.Medium)
        if self._sub:
            sub_w = QFontMetricsF(sub_font).horizontalAdvance(self._sub) + 12
        width = text_w + sub_w + 46
        rect = QRectF(0, 0, width, h)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(accent))
        p.setOpacity(0.10)
        p.drawRoundedRect(rect, h / 2, h / 2)
        p.setOpacity(1.0)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 70), 1))
        p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), h / 2, h / 2)

        # punto pulsante
        pulse = 0.5 + 0.5 * math.sin(self._phase * 3.4) if self._on else 0.0
        cx, cy = 17.0, h / 2
        p.setPen(Qt.PenStyle.NoPen)
        if self._on:
            p.setBrush(_radial(QPointF(cx, cy), 14, QColor(accent), 150))
            p.drawEllipse(QPointF(cx, cy), 13, 13)
        p.setBrush(QColor(accent))
        p.drawEllipse(QPointF(cx, cy), 3.6 + pulse * 1.4, 3.6 + pulse * 1.4)

        _txt(p, QRectF(30, 0, text_w + 4, h), self._text,
             T.font(8.5, T.QFont.Weight.DemiBold, spacing=1.8), QColor(accent))
        if self._sub:
            _txt(p, QRectF(34 + text_w, 0, sub_w, h), self._sub, sub_font,
                 QColor(T.MUTED), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)


# --------------------------------------------------------------------------- #
# medidor de BATERÍA
# --------------------------------------------------------------------------- #
class BatteryGauge(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(260, 260)
        self._target: float | None = None
        self._shown = 0.0
        self._charge = "unknown"
        self._connected = False
        self._phase = 0.0
        self._source = "none"

    def set_state(self, pct: int | None, charge: str, connected: bool, source: str) -> None:
        target = None if pct is None else float(max(0, min(100, pct)))
        if (target, charge, connected, source) == (self._target, self._charge,
                                                  self._connected, self._source):
            return
        self._target = target
        self._charge = charge
        self._connected = connected
        self._source = source
        self.update()

    def _sweep(self) -> bool:
        """Barrido animado: solo cuando carga y aún no hay porcentaje."""
        return self._connected and self._target is None and self._charge in ("charging", "full")

    def tick(self, dt: float) -> None:
        self._phase += dt
        target = self._target or 0.0
        before = self._shown
        self._shown += (target - self._shown) * min(1.0, dt * 7.0)
        if abs(target - self._shown) < 0.05:
            self._shown = target
        # sin cambios visibles no se repinta: la batería solo se mueve en pasos de 10 %
        if self._shown != before or self._sweep():
            self.update()

    def _accent(self) -> QColor:
        if not self._connected:
            return QColor(T.DIM)
        if self._charge in ("charging", "full"):
            return QColor(T.GREEN)
        if self._shown <= 15:
            return QColor(T.RED)
        if self._shown <= 35:
            return QColor(T.AMBER)
        return QColor(T.CYAN)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        _paint_base(p)
        w, h = self.width(), self.height()
        side = min(w, h)
        p.translate(w / 2.0, h / 2.0)
        r = side / 2.0 - 20
        accent = self._accent()
        pct = self._shown if self._connected else 0.0
        start, span = 225.0, -270.0

        # corona de marcas
        for i in range(72):
            frac = i / 71.0
            ang = math.radians(start + span * frac)
            lit = self._connected and frac <= pct / 100.0
            alpha = 150 if lit else (60 if not self._connected else 26)
            color = QColor(accent)
            color.setAlpha(alpha)
            r1 = r - 2
            r2 = r - (9 if lit else 6)
            p.setPen(QPen(color, 2.0 if lit else 1.0))
            p.drawLine(QPointF(math.cos(ang) * r1, -math.sin(ang) * r1),
                       QPointF(math.cos(ang) * r2, -math.sin(ang) * r2))

        arc_r = r - 24
        rect = QRectF(-arc_r, -arc_r, arc_r * 2, arc_r * 2)

        # pista
        pen = QPen(QColor(255, 255, 255, 16), 13)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(rect, int(start * 16), int(span * 16))

        # anillo interior punteado
        pen = QPen(QColor(150, 190, 230, 26), 1, Qt.PenStyle.DotLine)
        p.setPen(pen)
        inner = arc_r - 22
        p.drawEllipse(QPointF(0, 0), inner, inner)

        if self._connected and pct > 0.2:
            _glow_arc(p, rect, start, span * pct / 100.0, accent, 7.0)

            # cabeza luminosa
            ang = math.radians(start + span * pct / 100.0)
            hx, hy = math.cos(ang) * arc_r, -math.sin(ang) * arc_r
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_radial(QPointF(hx, hy), 26, accent, 170))
            p.drawEllipse(QPointF(hx, hy), 24, 24)
            p.setBrush(QColor(255, 255, 255, 230))
            p.drawEllipse(QPointF(hx, hy), 3.4, 3.4)
        elif self._charge in ("charging", "full") and self._connected:
            # barrido animado mientras carga con datos incompletos
            pos = (self._phase * 0.5) % 1.0
            _glow_arc(p, rect, start + span * pos, span * 0.18, accent, 6.0)

        # texto central
        if self._connected and self._target is not None:
            num_font = T.font(side * 0.075, T.QFont.Weight.DemiBold,
                              ("Bahnschrift", "Segoe UI Variable Display", "Segoe UI"))
            pct_text = f"{self._shown:.0f}"
            fm = QFontMetricsF(num_font)
            nw = fm.horizontalAdvance(pct_text)
            p.setFont(num_font)
            p.setPen(QColor(T.TEXT))
            p.drawText(QRectF(-nw / 2.0 - 6, -side * 0.10, nw, side * 0.16),
                       int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), pct_text)
            _txt(p, QRectF(nw / 2.0 - 4, -side * 0.10 + side * 0.035, 40, 26), "%",
                 T.font(11, T.QFont.Weight.Medium), QColor(accent),
                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            _txt(p, QRectF(-100, side * 0.045, 200, 16), "BATERÍA",
                 T.font(7.5, T.QFont.Weight.DemiBold, spacing=3.0), QColor(T.MUTED))
        else:
            if self._connected:
                _txt(p, QRectF(-100, -side * 0.055, 200, side * 0.11), "--",
                     T.mono(side * 0.075, T.QFont.Weight.Light, 0.0), QColor(T.DIM))
                _txt(p, QRectF(-100, side * 0.05, 200, 16), "SIN DATOS",
                     T.font(7.5, T.QFont.Weight.DemiBold, spacing=3.0), QColor(T.DIM))
            else:
                _txt(p, QRectF(-140, -16, 280, 20), "SIN SEÑAL",
                     T.font(9, T.QFont.Weight.DemiBold, spacing=3.4), QColor(T.MUTED))
                _txt(p, QRectF(-140, 8, 280, 16), "ESPERANDO ENLACE",
                     T.mono(6.8, T.QFont.Weight.Medium, 1.6), QColor(T.DIM))

        # estado de carga
        label, color = self._charge_label()
        if label:
            _txt(p, QRectF(-100, side * 0.085, 200, 18), label,
                 T.font(8, T.QFont.Weight.DemiBold, spacing=1.4), color)

    def _charge_label(self) -> tuple[str, QColor]:
        if not self._connected:
            return "", QColor(T.MUTED)
        if self._charge == "charging":
            return "CARGANDO", QColor(T.GREEN)
        if self._charge == "full":
            return "COMPLETA", QColor(T.GREEN)
        if self._source == "sdl":
            return "ESTIMADO", QColor(T.AMBER)
        return "DESCARGANDO", QColor(T.MUTED)


# --------------------------------------------------------------------------- #
# sparkline de latencia
# --------------------------------------------------------------------------- #
class Sparkline(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(86)
        self._data: list[float] = []
        self._cur = 0.0
        self._phase = 0.0

    def set_data(self, samples, current: float) -> None:
        self._data = list(samples)[-120:]
        self._cur = current
        self.update()

    def tick(self, dt: float) -> None:
        self._phase += dt

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        _paint_base(p)
        w, h = self.width(), self.height()
        pad = 4.0
        plot = QRectF(pad, pad, w - 2 * pad, h - 2 * pad)

        for frac in (0.25, 0.5, 0.75):
            y = plot.top() + plot.height() * frac
            p.setPen(QPen(QColor(120, 160, 210, 18), 1, Qt.PenStyle.DotLine))
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))

        data = self._data or [0.0]
        peak = max(max(data + [self._cur]) * 1.8, 8.0)

        pts = []
        n = len(data)
        for i, v in enumerate(data):
            x = plot.left() + (plot.width() * i / max(1, n - 1))
            y = plot.bottom() - (min(v, peak) / peak) * plot.height()
            pts.append(QPointF(x, y))

        if len(pts) >= 2:
            area = QPainterPath()
            area.moveTo(pts[0].x(), plot.bottom())
            for pt in pts:
                area.lineTo(pt)
            area.lineTo(pts[-1].x(), plot.bottom())
            area.closeSubpath()
            grad = QLinearGradient(0, plot.top(), 0, plot.bottom())
            grad.setColorAt(0.0, QColor(43, 232, 255, 62))
            grad.setColorAt(1.0, QColor(43, 232, 255, 0))
            p.fillPath(area, QBrush(grad))

            line = QPainterPath()
            line.moveTo(pts[0])
            for pt in pts[1:]:
                line.lineTo(pt)
            for width, alpha in ((5.0, 30), (2.6, 90)):
                pen = QPen(QColor(43, 232, 255, alpha), width)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                p.setPen(pen)
                p.drawPath(line)
            pen = QPen(QColor(T.CYAN), 1.4)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.drawPath(line)

            last = pts[-1]
            if self._cur > 0:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(_radial(last, 16, QColor(T.CYAN), 150))
                p.drawEllipse(last, 12, 12)
                p.setBrush(QColor(255, 255, 255, 235))
                p.drawEllipse(last, 2.4, 2.4)
        else:
            _txt(p, plot, "SIN INFORMES",
                 T.font(6.8, T.QFont.Weight.DemiBold, spacing=2.4), QColor(T.DIM))


# --------------------------------------------------------------------------- #
# baldosa de dato
# --------------------------------------------------------------------------- #
class StatTile(QFrame):
    def __init__(self, title: str, value: str = "—", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("tile")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(11, 8, 11, 9)
        lay.setSpacing(1)
        self._title = QLabel(title)
        self._title.setFont(T.font(7, T.QFont.Weight.DemiBold, spacing=1.6))
        self._title.setStyleSheet(f"color:{T.MUTED}; background:transparent;")
        self._value = QLabel(value)
        self._value.setFont(T.mono(11.5, T.QFont.Weight.DemiBold, 0.2))
        self._value.setStyleSheet(f"color:{T.TEXT}; background:transparent;")
        lay.addWidget(self._title)
        lay.addWidget(self._value)

    def set_value(self, text: str, color: str | None = None) -> None:
        self._value.setText(text)
        self._value.setStyleSheet(f"color:{color or T.TEXT}; background:transparent;")


# --------------------------------------------------------------------------- #
# interruptor
# --------------------------------------------------------------------------- #
class ToggleRow(QFrame):
    toggled = Signal(bool)

    def __init__(self, title: str, desc: str, checked: bool = False,
                 tag: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("toggle")
        self.setFixedHeight(56)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._title = title
        self._desc = desc
        self._tag = tag
        self._on = checked
        self._pos = 1.0 if checked else 0.0
        self._hover = False
        self._phase = 0.0

    def is_on(self) -> bool:
        return self._on

    def set_on(self, on: bool, emit: bool = False) -> None:
        if on == self._on:
            return
        self._on = on
        if emit:
            self.toggled.emit(on)

    def toggle(self) -> None:
        self._on = not self._on
        self.toggled.emit(self._on)
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.toggle()
        super().mouseReleaseEvent(event)

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()

    def tick(self, dt: float) -> None:
        target = 1.0 if self._on else 0.0
        before = self._pos
        self._pos += (target - self._pos) * min(1.0, dt * 14.0)
        self._phase += dt
        if abs(target - self._pos) > 0.005 or abs(self._pos - before) > 0.005:
            self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        _paint_base(p)
        w, h = self.width(), self.height()
        rect = QRectF(0.5, 0.5, w - 1, h - 1)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 9 if self._hover else 5))
        p.drawRoundedRect(rect, 10, 10)
        if self._hover:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(43, 232, 255, 40), 1))
            p.drawRoundedRect(rect, 10, 10)

        _txt(p, QRectF(13, 8, w - 90, 18), self._title,
             T.font(9.5, T.QFont.Weight.DemiBold), QColor(T.TEXT),
             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        _txt(p, QRectF(13, 27, w - 90, 18), self._desc,
             T.font(7.6, T.QFont.Weight.Normal), QColor(T.MUTED),
             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        if self._tag:
            fm = QFontMetricsF(T.mono(7, T.QFont.Weight.Medium))
            tw = fm.horizontalAdvance(self._tag) + 12
            tag_rect = QRectF(w - 74 - tw, 9, tw, 14)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(T.AMBER if self._tag == "ADMIN" else T.CYAN_DEEP))
            p.setOpacity(0.16)
            p.drawRoundedRect(tag_rect, 7, 7)
            p.setOpacity(1.0)
            _txt(p, tag_rect, self._tag, T.mono(7, T.QFont.Weight.Medium),
                 QColor(T.AMBER if self._tag == "ADMIN" else T.MUTED))

        # switch
        sw, sh = 42.0, 22.0
        sr = QRectF(w - 13 - sw, (h - sh) / 2, sw, sh)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 26))
        p.drawRoundedRect(sr, sh / 2, sh / 2)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(160, 190, 225, 40), 1))
        p.drawRoundedRect(sr.adjusted(0.5, 0.5, -0.5, -0.5), sh / 2, sh / 2)
        p.setPen(Qt.PenStyle.NoPen)
        if self._pos > 0.01:
            glow = QColor(T.CYAN)
            glow.setAlpha(int(70 * self._pos))
            p.setBrush(_radial(QPointF(sr.center().x(), sr.center().y()), 26, glow, 120))
            p.setOpacity(self._pos)
            grad = QLinearGradient(sr.topLeft(), sr.topRight())
            grad.setColorAt(0.0, QColor(T.CYAN))
            grad.setColorAt(1.0, QColor(T.VIOLET))
            p.setBrush(QBrush(grad))
            p.drawRoundedRect(sr, sh / 2, sh / 2)
            p.setOpacity(1.0)
        kx = sr.left() + 3 + self._pos * (sw - 18 - 6)
        p.setBrush(QColor("#f2f8ff") if self._on else QColor("#7b8ba3"))
        p.drawEllipse(QPointF(kx + 9, sr.center().y()), 9, 9)


# --------------------------------------------------------------------------- #
# visualizador del mando
# --------------------------------------------------------------------------- #
class StickPad(QWidget):
    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._label = label
        self._x = 0.0
        self._y = 0.0
        self._pressed = False
        self.setFixedSize(104, 104)

    def set_value(self, x: float, y: float, pressed: bool) -> None:
        if (abs(x - self._x) > 0.002 or abs(y - self._y) > 0.002 or pressed != self._pressed):
            self._x, self._y, self._pressed = x, y, pressed
            self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        _paint_base(p)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        radius = rect.width() / 2
        accent = QColor(T.CYAN if not self._pressed else T.VIOLET)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 8))
        p.drawEllipse(rect)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 45), 1))
        p.drawEllipse(rect)
        p.setPen(QPen(QColor(120, 160, 210, 26), 1, Qt.PenStyle.DotLine))
        p.drawLine(QPointF(rect.center().x(), rect.top() + 16),
                   QPointF(rect.center().x(), rect.bottom() - 16))
        p.drawLine(QPointF(rect.left() + 16, rect.center().y()),
                   QPointF(rect.right() - 16, rect.center().y()))

        cx = rect.center().x() + self._x * (radius - 16)
        cy = rect.center().y() + self._y * (radius - 16)
        moving = (abs(self._x) + abs(self._y)) > 0.03 or self._pressed
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_radial(QPointF(cx, cy), 22, accent, 170 if moving else 45))
        p.drawEllipse(QPointF(cx, cy), 18 if moving else 9, 18 if moving else 9)
        p.setBrush(QColor(240, 250, 255, 240 if moving else 120))
        p.drawEllipse(QPointF(cx, cy), 4.6 if moving else 3.0, 4.6 if moving else 3.0)
        _txt(p, QRectF(0, rect.bottom() - 18, rect.width(), 14), self._label,
             T.font(7, T.QFont.Weight.DemiBold, spacing=1.6), QColor(T.MUTED))


class TriggerGauge(QWidget):
    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._label = label
        self._v = 0.0
        self._digital = False
        self.setFixedSize(40, 104)

    def set_value(self, v: float, digital: bool) -> None:
        if abs(v - self._v) > 0.002 or digital != self._digital:
            self._v, self._digital = v, digital
            self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        _paint_base(p)
        w, h = self.width(), self.height()
        _txt(p, QRectF(0, 0, w, 14), self._label,
             T.font(7, T.QFont.Weight.DemiBold, spacing=1.6),
             QColor(T.CYAN if self._v > 0.02 else T.DIM))
        bar = QRectF(w / 2 - 6, 16, 12, h - 42)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 12))
        p.drawRoundedRect(bar, 6, 6)
        if self._v > 0.01:
            fill = QRectF(bar.left(), bar.bottom() - bar.height() * self._v,
                          bar.width(), bar.height() * self._v)
            grad = QLinearGradient(fill.bottomLeft(), fill.topLeft())
            grad.setColorAt(0.0, QColor(T.CYAN))
            grad.setColorAt(1.0, QColor(T.MAGENTA))
            p.setBrush(_radial(fill.center(), 26, QColor(T.CYAN), 60))
            p.drawRoundedRect(fill, 6, 6)
            p.setBrush(QBrush(grad))
            p.drawRoundedRect(fill, 6, 6)
        _txt(p, QRectF(0, h - 18, w, 14), f"{self._v * 100:.0f}",
             T.mono(7.5, T.QFont.Weight.Medium), QColor(T.MUTED))


class FaceCluster(QWidget):
    GLYPHS = (("△", 3), ("○", 1), ("□", 2), ("✕", 0))  # arriba, derecha, izq, abajo

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(116, 112)
        self._pressed: set[int] = set()

    def set_pressed(self, buttons) -> None:
        s = {b for b in buttons if b in (0, 1, 2, 3)}
        if s != self._pressed:
            self._pressed = s
            self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        _paint_base(p)
        w, h = self.width(), self.height()
        cx, cy = w / 2, (h - 14) / 2 + 2
        off = 30.0
        pos = {
            3: QPointF(cx, cy - off), 1: QPointF(cx + off, cy),
            2: QPointF(cx - off, cy), 0: QPointF(cx, cy + off),
        }
        colors = {3: T.GREEN, 1: T.RED, 2: T.VIOLET, 0: T.CYAN}
        for glyph, idx in self.GLYPHS:
            pt = pos[idx]
            on = idx in self._pressed
            color = QColor(colors[idx])
            p.setPen(Qt.PenStyle.NoPen)
            if on:
                p.setBrush(_radial(pt, 22, color, 170))
                p.drawEllipse(pt, 20, 20)
                p.setBrush(QColor(color.red(), color.green(), color.blue(), 60))
            else:
                p.setBrush(QColor(255, 255, 255, 7))
            p.drawEllipse(pt, 13, 13)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 255 if on else 60), 1))
            p.drawEllipse(pt, 13, 13)
            _txt(p, QRectF(pt.x() - 12, pt.y() - 12, 24, 24), glyph,
                 T.font(10, T.QFont.Weight.Medium,
                        ("Segoe UI Symbol", "Segoe UI")),
                 QColor(T.TEXT if on else QColor(color.red(), color.green(), color.blue(), 150)))
        _txt(p, QRectF(0, h - 14, w, 14), "BOTONES",
             T.font(7, T.QFont.Weight.DemiBold, spacing=1.6), QColor(T.MUTED))


class KeyPill(QWidget):
    def __init__(self, label: str, key: str, wide: bool = False,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._label = label
        self._key = key
        self._on = False
        self.setFixedSize(96 if wide else 58, 22)

    def set_on(self, on: bool) -> None:
        if on != self._on:
            self._on = on
            self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        _paint_base(p)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        accent = QColor(T.CYAN)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 55 if self._on else 8))
        p.drawRoundedRect(rect, 6, 6)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), 150 if self._on else 40), 1))
        p.drawRoundedRect(rect, 6, 6)
        _txt(p, rect, self._label,
             T.font(6.6, T.QFont.Weight.DemiBold, spacing=1.2),
             QColor(T.TEXT if self._on else T.DIM))


class PadVisualizer(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.l1 = KeyPill("L1", "l1")
        self.r1 = KeyPill("R1", "r1")
        self.share = KeyPill("SHARE", "share")
        self.ps = KeyPill("PS", "ps")
        self.touch = KeyPill("TOUCHPAD", "touchpad", wide=True)
        self.options = KeyPill("OPTIONS", "options")
        self.left = StickPad("L3")
        self.right = StickPad("R3")
        self.l2 = TriggerGauge("L2")
        self.r2 = TriggerGauge("R2")
        self.faces = FaceCluster()

        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(self.l1)
        top.addStretch(1)
        top.addWidget(self.r1)

        bottom = QHBoxLayout()
        bottom.setSpacing(6)
        bottom.addWidget(self.share)
        bottom.addWidget(self.ps)
        bottom.addWidget(self.touch)
        bottom.addWidget(self.options)

        middle = QHBoxLayout()
        middle.setSpacing(10)
        middle.addWidget(self.l2)
        middle.addWidget(self.left)
        middle.addStretch(1)
        middle.addWidget(self.faces)
        middle.addStretch(1)
        middle.addWidget(self.right)
        middle.addWidget(self.r2)

        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        col.addLayout(top)
        col.addLayout(middle, 1)
        col.addLayout(bottom)

    def set_state(self, st) -> None:
        self.left.set_value(st.lx, st.ly, 7 in st.buttons)
        self.right.set_value(st.rx, st.ry, 8 in st.buttons)
        self.l2.set_value(st.l2, st.l2 > 0.03)
        self.r2.set_value(st.r2, st.r2 > 0.03)
        self.faces.set_pressed(st.buttons)
        self.l1.set_on(9 in st.buttons)
        self.r1.set_on(10 in st.buttons)
        self.share.set_on(4 in st.buttons)
        self.options.set_on(6 in st.buttons)
        self.ps.set_on(5 in st.buttons)
        self.touch.set_on(15 in st.buttons)
