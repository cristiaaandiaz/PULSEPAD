"""Lectura del control (DualShock 4 / DualSense) en un hilo aparte.

Dos fuentes de datos combinadas:

* pygame (SDL2) -> conexion, ejes, botones y bateria "en bruto".
  SDL ya sabe hablar con el DS4 por USB y por Bluetooth (incluye el truco de
  los informes extendidos), asi que es la base fiable.
* hidapi -> lectura directa de los informes HID. Da la bateria real en pasos de
  10 %, el estado de carga y, sobre todo, el tiempo exacto entre informes, que
  es la metrica de latencia que muestra la app.
"""
from __future__ import annotations

import os
import statistics
import time
from collections import deque
from dataclasses import dataclass

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame
from PySide6.QtCore import QThread, Signal

from . import winapi

try:
    import hid as _hid
except Exception:  # pragma: no cover
    _hid = None

SONY_VID = 0x054C
MODELS = {
    0x05C4: "DualShock 4",
    0x09CC: "DualShock 4 v2",
    0x0CE6: "DualSense",
    0x0DF2: "DualSense Edge",
}

# indices de boton del joystick "en bruto" segun SDL (driver HIDAPI de PS4/PS5)
BTN_NAMES = {
    0: "cross", 1: "circle", 2: "square", 3: "triangle",
    4: "share", 5: "ps", 6: "options", 7: "l3", 8: "r3",
    9: "l1", 10: "r1",
    11: "dpad_up", 12: "dpad_down", 13: "dpad_left", 14: "dpad_right",
    15: "touchpad",
}

SDL_POWER = {
    "empty": 5, "low": 20, "medium": 50, "full": 80, "max": 100, "wired": 100,
}


@dataclass(frozen=True)
class State:
    connected: bool = False
    demo: bool = False
    name: str = ""
    model: str = ""
    transport: str = ""
    battery_pct: int | None = None
    battery_step: int | None = None
    charge: str = "unknown"          # discharging | charging | full | unknown
    battery_source: str = "none"     # hid | sdl | none
    lx: float = 0.0
    ly: float = 0.0
    rx: float = 0.0
    ry: float = 0.0
    l2: float = 0.0
    r2: float = 0.0
    hat: tuple[int, int] = (0, 0)
    buttons: tuple[int, ...] = ()
    report_hz: float = 0.0
    interval_ms: float = 0.0
    jitter_ms: float = 0.0
    poll_hz: float = 0.0
    last_report: float = 0.0
    age_ms: float = 0.0
    samples: tuple[float, ...] = ()
    hid_ok: bool = False


def init_sdl() -> None:
    """Se llama desde el hilo principal para no inicializar video en el worker."""
    pygame.display.init()
    pygame.joystick.init()


class ControllerMonitor(QThread):
    state_changed = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.max_poll = False
        self.demo = False
        self.high_priority = False
        self._hp_applied: bool | None = None
        self._stop = False
        self._joy: pygame.joystick.Joystick | None = None
        self._hid = None
        self._pid = 0
        self._hid_path: bytes | None = None
        self._hid_try = 0.0
        self._next_scan = 0.0
        self._intervals: deque[float] = deque(maxlen=160)
        self._last_report = 0.0
        self._transport = ""
        self._level: int | None = None
        self._charge = "unknown"
        self._poll_count = 0
        self._poll_ts = 0.0
        self._poll_hz = 0.0
        self._last_power_check = 0.0
        self._sdl_pct: int | None = None
        self._demo_t0 = 0.0

    # -- ciclo de vida ------------------------------------------------------
    def stop(self) -> None:
        self._stop = True
        self.wait(2000)

    def run(self) -> None:  # noqa: C901
        self._demo_t0 = time.perf_counter()
        self._poll_ts = self._demo_t0
        last_emit = 0.0
        while not self._stop:
            now = time.perf_counter()
            if self.high_priority != self._hp_applied:
                try:
                    winapi.set_current_thread_priority(self.high_priority)
                except Exception:
                    pass
                self._hp_applied = self.high_priority
            try:
                if self.demo:
                    self._step_demo(now)
                else:
                    self._scan(now)
                    self._pump()
                    self._read_hid(now)
            except Exception:
                pass

            self._poll_count += 1
            if now - self._poll_ts >= 0.5:
                self._poll_hz = self._poll_count / (now - self._poll_ts)
                self._poll_count = 0
                self._poll_ts = now

            # La interfaz recibe 25 Hz conectado y 10 Hz buscando mando.
            emit_interval = 0.04 if self._joy is not None or self.demo else 0.1
            if now - last_emit >= emit_interval:
                last_emit = now
                self.state_changed.emit(self._snapshot(now))

            # Sin mando basta comprobar eventos a 50 Hz; al conectarlo,
            # el modo normal sondea a 200 Hz y el máximo opcional a 400 Hz.
            if self._joy is None and not self.demo:
                time.sleep(0.02)
            else:
                time.sleep(0.0025 if self.max_poll else 0.005)

        self._close_hid()

    def _pump(self) -> None:
        pygame.event.pump()
        events = pygame.event.get()
        if self._joy is not None:
            for event in events:
                if event.type == pygame.JOYDEVICEREMOVED:
                    self._disconnect()
                    break

    # -- dispositivo --------------------------------------------------------
    def _scan(self, now: float) -> None:
        if self._joy is not None:
            if not pygame.joystick.get_init() or pygame.joystick.get_count() == 0:
                self._disconnect()
            return
        if now < self._next_scan:
            return
        self._next_scan = now + 0.6
        try:
            count = pygame.joystick.get_count()
        except Exception:
            return
        for index in range(count):
            try:
                joy = pygame.joystick.Joystick(index)
                joy.init()
            except Exception:
                continue
            if joy.get_numaxes() < 4:
                continue
            self._joy = joy
            self._transport = self._guess_transport(joy.get_name())
            self._intervals.clear()
            self._last_report = 0.0
            self._level = None
            self._charge = "unknown"
            self._sdl_pct = None
            self._hid_try = 0.0
            break

    def _disconnect(self) -> None:
        self._close_hid()
        self._joy = None
        self._level = None
        self._sdl_pct = None
        self._charge = "unknown"
        self._transport = ""
        self._intervals.clear()
        self._last_report = 0.0

    def _guess_transport(self, name: str) -> str:
        """Heuristica inicial; se corrige con el primer informe HID."""
        return ""

    # -- hidapi -------------------------------------------------------------
    def _open_hid(self) -> None:
        if _hid is None or self._hid is not None:
            return
        try:
            candidates = [
                d for d in _hid.enumerate(SONY_VID)
                if d.get("usage_page") == 1 and d.get("usage") == 5
                and d.get("product_id") in MODELS
            ]
        except Exception:
            return
        for dev_info in candidates:
            try:
                dev = _hid.device()
                dev.open_path(dev_info["path"])
                dev.set_nonblocking(1)
            except Exception:
                continue
            self._hid = dev
            self._pid = dev_info["product_id"]
            try:
                # los DS4 por Bluetooth solo mandan informes completos si se
                # les pide; es lo mismo que hace SDL internamente.
                dev.write(bytes([0x05, 0xFF, 0x00, 0x00, 0x00]))
            except Exception:
                pass
            return

    def _close_hid(self) -> None:
        if self._hid is not None:
            try:
                self._hid.close()
            except Exception:
                pass
            self._hid = None
            self._pid = 0

    def _read_hid(self, now: float) -> None:
        if self._hid is None:
            if self._joy is not None and now >= self._hid_try:
                self._hid_try = now + 2.0
                self._open_hid()
            return
        try:
            data = self._hid.read(96, 0)
        except Exception:
            self._close_hid()
            return
        if not data:
            return

        rid = data[0]
        if rid not in (0x01, 0x11, 0x31):
            return

        if self._last_report:
            delta = (now - self._last_report) * 1000.0
            if 0.1 < delta < 60.0:
                self._intervals.append(delta)
        self._last_report = now

        # tipo de enlace segun el informe: 0x11 / 0x31 son Bluetooth,
        # 0x01 de 64 bytes es USB (por BT el informe minimo mide 10 bytes).
        if rid in (0x11, 0x31):
            self._transport = "Bluetooth"
        elif rid == 0x01 and len(data) >= 60:
            self._transport = "USB"

        if not self._parse_battery(data, rid):
            return

    def _parse_battery(self, data: list[int], rid: int) -> bool:
        try:
            if self._pid in (0x05C4, 0x09CC):
                offset = 30 + (2 if rid == 0x11 else 0)
                if len(data) <= offset:
                    return False
                raw = data[offset]
                step = min(raw & 0x0F, 10)
                status = (raw >> 4) & 0x0F
            elif self._pid in (0x0CE6, 0x0DF2):
                offset = 53 + (1 if rid == 0x31 else 0)
                if len(data) <= offset:
                    return False
                raw = data[offset]
                step = min(raw & 0x0F, 10)
                status = (raw >> 4) & 0x0F
            else:
                return False
        except Exception:
            return False

        self._level = step
        self._charge = {0: "discharging", 1: "charging", 2: "full"}.get(status, "unknown")
        return True

    # -- demo ---------------------------------------------------------------
    def _step_demo(self, now: float) -> None:
        import math

        t = now - self._demo_t0
        self._intervals.append(7.6 + math.sin(t * 2.3) * 0.9 + math.sin(t * 11.0) * 0.35)
        self._last_report = now
        self._level = max(1, 8 - int(t // 45))
        self._charge = "charging" if int(t // 20) % 2 else "discharging"
        self._transport = "Bluetooth"
        self._pid = 0x09CC
        self._poll_hz = 1420.0

    # -- estado -------------------------------------------------------------
    def _snapshot(self, now: float) -> State:
        if self.demo:
            import math

            t = now - self._demo_t0
            pct = self._level * 10 if self._level is not None else 80
            samples = tuple(self._intervals)
            return State(
                connected=True, demo=True,
                name="Wireless Controller", model="DualShock 4 v2",
                transport="Bluetooth",
                battery_pct=pct, battery_step=self._level,
                charge=self._charge, battery_source="hid",
                lx=math.sin(t * 1.1), ly=math.cos(t * 0.7),
                rx=math.sin(t * 2.0) * 0.7, ry=math.cos(t * 1.5) * 0.7,
                l2=(math.sin(t * 0.9) + 1) / 2, r2=(math.cos(t * 1.3) + 1) / 2,
                hat=(0, 0),
                buttons=tuple(b for b, on in ((1, int(t) % 4 == 0), (3, int(t) % 6 == 1),
                                              (0, int(t) % 7 == 3), (2, int(t) % 9 == 5)) if on),
                report_hz=1000.0 / max(0.001, statistics.median(samples) if samples else 8.0),
                interval_ms=statistics.median(samples) if samples else 0.0,
                jitter_ms=self._jitter(samples),
                poll_hz=self._poll_hz, last_report=now, age_ms=0.0,
                samples=samples, hid_ok=True,
            )

        if self._joy is None:
            return State(connected=False, poll_hz=self._poll_hz)

        joy = self._joy
        try:
            lx, ly = joy.get_axis(0), joy.get_axis(1)
            rx, ry = joy.get_axis(2), joy.get_axis(3)
        except Exception:
            self._disconnect()
            return State(connected=False, poll_hz=self._poll_hz)

        axes = joy.get_numaxes()
        l2 = r2 = 0.0
        if axes >= 6:
            try:
                l2 = max(0.0, min(1.0, (joy.get_axis(4) + 1) / 2))
                r2 = max(0.0, min(1.0, (joy.get_axis(5) + 1) / 2))
            except Exception:
                pass

        try:
            buttons = tuple(
                i for i in range(joy.get_numbuttons()) if joy.get_button(i)
            )
            hat = tuple(joy.get_hat(0)) if joy.get_numhats() > 0 else (0, 0)
        except Exception:
            buttons, hat = (), (0, 0)

        # bateria: HID manda; si no hay HID, se usa el nivel de SDL (aprox.)
        if self._level is None and now - self._last_power_check > 0.7:
            self._last_power_check = now
            try:
                self._sdl_pct = SDL_POWER.get(joy.get_power_level())
            except Exception:
                self._sdl_pct = None

        samples = tuple(self._intervals)
        interval = statistics.median(samples) if samples else 0.0
        if self._level is not None:
            pct, source, charge = self._level * 10, "hid", self._charge
        elif self._sdl_pct is not None:
            pct, source, charge = self._sdl_pct, "sdl", "unknown"
        else:
            pct, source, charge = None, "none", "unknown"

        return State(
            connected=True,
            name=joy.get_name(),
            model=MODELS.get(self._pid, ""),
            transport=self._transport,
            battery_pct=pct,
            battery_step=self._level,
            charge=charge,
            battery_source=source,
            lx=lx, ly=ly, rx=rx, ry=ry, l2=l2, r2=r2,
            hat=hat, buttons=buttons,
            report_hz=(1000.0 / interval) if interval > 0 else 0.0,
            interval_ms=interval,
            jitter_ms=self._jitter(samples),
            poll_hz=self._poll_hz,
            last_report=self._last_report,
            age_ms=(now - self._last_report) * 1000.0 if self._last_report else 9999.0,
            samples=samples,
            hid_ok=self._hid is not None,
        )

    @staticmethod
    def _jitter(samples: tuple[float, ...]) -> float:
        if len(samples) < 4:
            return 0.0
        return statistics.pstdev(samples)
