"""Ventana principal de PulsePad."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from . import theme as T
from . import winapi
from .widgets import (
    BatteryGauge, PadVisualizer, Shell, Sparkline, StatTile, StatusPill, ToggleRow,
)

CONFIG_PATH = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "PulsePad" / "config.json"

APP_QSS = f"""
QWidget {{ color: {T.TEXT}; }}
QFrame#card {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(13,21,38,238), stop:1 rgba(9,14,26,228));
    border: 1px solid rgba(43,232,255,30);
    border-radius: 16px;
}}
QFrame#tile {{
    background: rgba(255,255,255,7);
    border: 1px solid rgba(120,160,210,26);
    border-radius: 10px;
}}
QPushButton#win {{
    background: transparent; color: {T.MUTED}; border: none;
    border-radius: 7px; padding: 0px;
}}
QPushButton#win:hover {{ background: rgba(255,255,255,22); color: {T.TEXT}; }}
QPushButton#ghost {{
    background: rgba(43,232,255,14); color: {T.CYAN};
    border: 1px solid rgba(43,232,255,60); border-radius: 9px;
    padding: 7px 12px;
}}
QPushButton#ghost:hover {{ background: rgba(43,232,255,30); }}
QLabel {{ background: transparent; }}
"""


def _load_config() -> dict:
    try:
        return json.loads(CONFIG_PATH.read_text("utf-8"))
    except Exception:
        return {}


def _save_config(cfg: dict) -> None:
    try:
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps(cfg, indent=2), "utf-8")
    except Exception:
        pass


def _label(text: str, font: QFont, color: str, spacing: float = 0.0) -> QLabel:
    lab = QLabel(text)
    lab.setFont(font)
    lab.setStyleSheet(f"color:{color}; background:transparent;")
    return lab


def _set_text(lab: QLabel, text: str) -> None:
    """setText solo si cambia: si no, Qt rehace la maquetacion en cada refresco."""
    if lab.text() != text:
        lab.setText(text)


def _set_css(lab: QLabel, css: str) -> None:
    """setStyleSheet es caro (reparsea y repule el estilo); solo si cambia."""
    if lab.property("padCss") != css:
        lab.setProperty("padCss", css)
        lab.setStyleSheet(css)


class LogoMark(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(30, 30)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        c = QRectF(4, 4, 22, 22)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(T.CYAN), 1.6))
        p.drawArc(c, 30 * 16, 260 * 16)
        p.setPen(QPen(QColor(T.VIOLET), 1.6))
        p.drawArc(c, 210 * 16, 120 * 16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(T.CYAN))
        p.drawEllipse(c.center(), 3.4, 3.4)


def _card() -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("card")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(16, 13, 16, 14)
    lay.setSpacing(9)
    return frame, lay


class MainWindow(QWidget):
    def __init__(self, monitor, demo: bool = False) -> None:
        super().__init__()
        self.monitor = monitor
        self.cfg = _load_config()
        self.state = None
        self._last_tick = time.perf_counter()
        self._feedback_timer = QTimer(self)
        self._feedback_timer.setSingleShot(True)
        self._feedback_timer.timeout.connect(lambda: self.feedback.setText(""))

        self.setWindowTitle("PulsePad")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(1020, 720)
        self.resize(1140, 780)
        self.setStyleSheet(APP_QSS)

        shell = Shell(self)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(shell)

        root = QVBoxLayout(shell)
        root.setContentsMargins(26, 18, 26, 22)
        root.setSpacing(14)
        root.addLayout(self._build_header())
        body = QHBoxLayout()
        body.setSpacing(14)
        body.addWidget(self._build_left(), 5)
        body.addLayout(self._build_right(), 6)
        root.addLayout(body, 1)

        self._animated = [self.gauge, self.pill, self.spark]
        for row in self.rows:
            self._animated.append(row)

        self._ticker = QTimer(self)
        self._ticker.setInterval(33)
        self._ticker.timeout.connect(self._tick)
        self._ticker.start()

        self._apply_saved_settings()
        monitor.state_changed.connect(self._on_state)

        if demo:
            self.pill.set_state(True, "CONECTADO", "DEMO")

    # -- construccion -------------------------------------------------------
    def _build_header(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(11)
        row.addWidget(LogoMark())
        title_box = QVBoxLayout()
        title_box.setSpacing(0)
        title_box.addWidget(_label("PULSEPAD", T.font(15, QFont.Weight.DemiBold, spacing=4.2), T.TEXT))
        title_box.addWidget(_label("DUALSHOCK / DUALSENSE · MONITOR DE ENLACE",
                                   T.font(6.8, QFont.Weight.Medium, spacing=2.2), T.MUTED))
        row.addLayout(title_box)
        row.addStretch(1)

        self.feedback = _label("", T.font(8, QFont.Weight.Medium, spacing=0.4), T.GREEN)
        self.feedback.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.feedback)

        for text, slot, name in (
            ("—", self.showMinimized, "min"),
            ("✕", self.close, "close"),
        ):
            btn = QPushButton(text)
            btn.setObjectName("win")
            btn.setFixedSize(30, 26)
            btn.setFont(T.font(9, QFont.Weight.Medium, ("Segoe UI Symbol", "Segoe UI")))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if name == "close":
                btn.setStyleSheet("QPushButton#win { background: transparent; }"
                                  "QPushButton#win:hover { background: rgba(255,61,110,60);"
                                  f" color: {T.TEXT}; }}")
            btn.clicked.connect(slot)
            row.addWidget(btn)
        return row

    def _build_left(self) -> QFrame:
        card, lay = _card()

        top = QHBoxLayout()
        top.setSpacing(8)
        self.pill = StatusPill()
        self.age = _label("", T.mono(7.5, QFont.Weight.Medium), T.DIM)
        self.age.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.pill)
        top.addStretch(1)
        top.addWidget(self.age)
        lay.addLayout(top)

        self.gauge = BatteryGauge()
        self.gauge.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        lay.addWidget(self.gauge, 1)

        self.device = _label("Buscando control…", T.font(11, QFont.Weight.DemiBold), T.TEXT)
        lay.addWidget(self.device)
        self.subdevice = _label("Enciende el mando y mantenlo emparejado",
                                T.font(7.8, QFont.Weight.Normal), T.MUTED)
        lay.addWidget(self.subdevice)

        tiles = QHBoxLayout()
        tiles.setSpacing(7)
        self.t_link = StatTile("ENLACE", "—")
        self.t_jitter = StatTile("JITTER", "—")
        self.t_level = StatTile("NIVEL", "—")
        for tile in (self.t_link, self.t_jitter, self.t_level):
            tiles.addWidget(tile)
        lay.addLayout(tiles)

        lay.addSpacing(2)
        tips = QFrame()
        tips.setObjectName("tile")
        tips_lay = QVBoxLayout(tips)
        tips_lay.setContentsMargins(11, 8, 11, 9)
        tips_lay.setSpacing(3)
        tips_lay.addWidget(_label("PARA BAJAR LATENCIA DE VERDAD",
                                  T.font(6.6, QFont.Weight.DemiBold, spacing=1.8), T.MUTED))
        for line in (
            "· Cable USB: ~4 ms frente a 8-12 ms por Bluetooth.",
            "· Cierra Steam Input / DS4Windows si no los usas.",
            "· En juegos: VSync off y pantalla completa exclusiva.",
        ):
            tips_lay.addWidget(_label(line, T.font(7.6, QFont.Weight.Normal), "#8ea2c0"))
        lay.addWidget(tips)
        return card

    def _build_right(self) -> QVBoxLayout:
        col = QVBoxLayout()
        col.setSpacing(14)

        latency, llay = _card()
        head = QHBoxLayout()
        head.addWidget(_label("LATENCIA DE ENLACE", T.font(7.4, QFont.Weight.DemiBold, spacing=2.2), T.MUTED))
        head.addStretch(1)
        self.t_source = _label("—", T.mono(7, QFont.Weight.Medium), T.MUTED)
        head.addWidget(self.t_source)
        llay.addLayout(head)

        value = QHBoxLayout()
        value.setSpacing(6)
        self.big_ms = _label("—", T.font(34, QFont.Weight.DemiBold, spacing=-1.0), T.TEXT)
        self.big_ms.setFixedHeight(44)
        unit = _label("ms", T.font(11, QFont.Weight.Medium), T.CYAN)
        unit.setAlignment(Qt.AlignmentFlag.AlignBottom)
        self.link_detail = _label("", T.font(8, QFont.Weight.Medium), T.MUTED)
        self.link_detail.setAlignment(Qt.AlignmentFlag.AlignBottom)
        value.addWidget(self.big_ms)
        value.addWidget(unit)
        value.addSpacing(8)
        value.addWidget(self.link_detail)
        value.addStretch(1)
        llay.addLayout(value)

        self.spark = Sparkline()
        llay.addWidget(self.spark, 1)
        latency.setMinimumHeight(158)
        col.addWidget(latency, 3)

        lag, glay = _card()
        glay.addWidget(_label("REDUCIR INPUT LAG", T.font(7.4, QFont.Weight.DemiBold, spacing=2.2), T.MUTED))
        self.rows: list[ToggleRow] = []
        self.t_priority = ToggleRow("Prioridad del proceso", "Windows da CPU al hilo de sondeo antes que a otros")
        self.t_poll = ToggleRow("Sondeo de enlace máximo", "Lee cada informe HID sin pausas (más Hz, menos jitter)")
        self.t_dvr = ToggleRow("Desactivar Game DVR", "Corta la grabación de fondo y el overlay de Windows")
        for row in (self.t_priority, self.t_poll, self.t_dvr):
            glay.addWidget(row)
            self.rows.append(row)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.btn_plan = QPushButton("⚡  Plan de energía: alto rendimiento")
        self.btn_plan.setObjectName("ghost")
        self.btn_plan.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_plan.setFont(T.font(8, QFont.Weight.DemiBold, spacing=0.6))
        self.btn_plan.clicked.connect(self._high_performance_plan)
        foot.addWidget(self.btn_plan)
        foot.addStretch(1)
        self.poll_label = _label("", T.mono(7, QFont.Weight.Medium), T.DIM)
        foot.addWidget(self.poll_label)
        glay.addLayout(foot)

        self.t_priority.toggled.connect(self._toggle_priority)
        self.t_poll.toggled.connect(self._toggle_poll)
        self.t_dvr.toggled.connect(self._toggle_dvr)
        col.addWidget(lag, 4)

        vis, vlay = _card()
        vhead = QHBoxLayout()
        vhead.addWidget(_label("TELEMETRÍA EN VIVO", T.font(7.4, QFont.Weight.DemiBold, spacing=2.2), T.MUTED))
        vhead.addStretch(1)
        self.hid_label = _label("", T.mono(7, QFont.Weight.Medium), T.DIM)
        vhead.addWidget(self.hid_label)
        vlay.addLayout(vhead)
        self.pad = PadVisualizer()
        vlay.addWidget(self.pad, 1)
        col.addWidget(vis, 4)
        return col

    # -- ajustes ------------------------------------------------------------
    def _apply_saved_settings(self) -> None:
        state = winapi.gamedvr_state()
        cfg = self.cfg
        self._quiet = True
        self.t_priority.set_on(bool(cfg.get("priority", False)))
        self.t_poll.set_on(bool(cfg.get("max_poll", False)))
        self.t_dvr.set_on(state is False if state is not None else bool(cfg.get("dvr_off", False)))
        for row in self.rows:
            row._pos = 1.0 if row.is_on() else 0.0
        self._toggle_priority(self.t_priority.is_on())
        self._toggle_poll(self.t_poll.is_on())
        self._quiet = False

    def _notify(self, text: str, ok: bool = True) -> None:
        if getattr(self, "_quiet", False):
            return
        self.feedback.setText(text)
        self.feedback.setStyleSheet(f"color:{T.GREEN if ok else T.RED}; background:transparent;")
        self._feedback_timer.start(4200)

    def _toggle_priority(self, on: bool) -> None:
        ok = winapi.set_process_priority(on)
        self.monitor.high_priority = on
        if on:
            winapi.timer_resolution.enable(1)
        else:
            winapi.timer_resolution.disable()
        self.cfg["priority"] = on
        _save_config(self.cfg)
        self._notify("Prioridad alta activada" if on else "Prioridad normal",
                     ok or not on)

    def _toggle_poll(self, on: bool) -> None:
        self.monitor.max_poll = on
        self.cfg["max_poll"] = on
        _save_config(self.cfg)
        self._notify("Sondeo máximo activado" if on else "Sondeo normal")

    def _toggle_dvr(self, on: bool) -> None:
        ok = winapi.set_gamedvr(not on)
        self.cfg["dvr_off"] = on
        _save_config(self.cfg)
        if ok:
            self._notify("Game DVR desactivado" if on else "Game DVR restaurado")
        else:
            self._notify("No se pudo escribir en el registro", ok=False)

    def _high_performance_plan(self) -> None:
        if winapi.activate_high_performance_plan():
            self._notify("Plan de energía cambiado (UAC)")
        else:
            self._notify("UAC cancelado o no disponible", ok=False)

    # -- ciclo --------------------------------------------------------------
    def _tick(self) -> None:
        now = time.perf_counter()
        dt = min(0.1, now - self._last_tick)
        self._last_tick = now
        for widget in self._animated:
            widget.tick(dt)

    def _on_state(self, st) -> None:
        self.state = st
        self.pill.set_state(st.connected,
                            "CONECTADO" if st.connected else "DESCONECTADO",
                            "DEMO" if st.demo else st.transport.upper())
        self.gauge.set_state(st.battery_pct, st.charge, st.connected, st.battery_source)

        if st.connected:
            live = st.age_ms < 200
            _set_text(self.age, "● EN VIVO" if live else "● SIN FLUJO")
            _set_css(self.age,
                     f"color:{T.GREEN if live else T.AMBER}; background:transparent;")
        else:
            _set_text(self.age, "")

        if st.connected:
            name = st.model or st.name or "Control"
            _set_text(self.device, name)
            parts = []
            if st.transport:
                parts.append(st.transport.upper())
            if st.battery_source == "hid":
                parts.append("BATERÍA DIRECTA HID")
            elif st.battery_source == "sdl":
                parts.append("BATERÍA ESTIMADA (SDL)")
            _set_text(self.subdevice, " · ".join(parts) if parts else "Enlace activo")
        else:
            _set_text(self.device, "Sin control detectado")
            _set_text(self.subdevice, "Enciende el mando y mantenlo emparejado")

        _set_text(self.big_ms, f"{st.interval_ms:.1f}" if st.interval_ms else "—")
        _set_css(self.big_ms,
                 f"color:{T.TEXT if st.interval_ms else T.DIM}; background:transparent;")
        _set_text(self.link_detail,
                  f"{st.report_hz:.0f} Hz · jitter {st.jitter_ms:.2f} ms"
                  if st.interval_ms else "sin informes")
        self.spark.set_data(st.samples, st.interval_ms)
        _set_text(self.t_source, ("HID DIRECTO" if st.hid_ok else "SDL") if st.connected else "—")
        _set_css(self.t_source,
                 f"color:{T.CYAN if st.hid_ok else T.AMBER}; background:transparent;")
        self.t_link.set_value(f"{st.report_hz:.0f} Hz" if st.report_hz else "—")
        self.t_jitter.set_value(f"{st.jitter_ms:.2f} ms" if st.interval_ms else "—")
        self.t_level.set_value(f"{st.battery_step}/10" if st.battery_step is not None else "—",
                               T.GREEN if st.charge in ("charging", "full") else None)
        _set_text(self.poll_label, f"SONDEO {round(st.poll_hz / 10) * 10:.0f} Hz")
        _set_text(self.hid_label, "HID OK" if st.hid_ok else "HID N/D")
        self.pad.set_state(st)

    def closeEvent(self, event) -> None:
        self._ticker.stop()
        winapi.timer_resolution.disable()
        super().closeEvent(event)

    def changeEvent(self, event) -> None:
        # minimizada u oculta no hay nada que animar: se para el reloj de repintado
        if event.type() == QEvent.Type.WindowStateChange:
            if self.isMinimized():
                self._ticker.stop()
            elif self.isVisible():
                self._last_tick = time.perf_counter()
                self._ticker.start()
        super().changeEvent(event)
