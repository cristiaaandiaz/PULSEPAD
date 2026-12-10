"""Diagnostico por consola:  python main.py --check"""
from __future__ import annotations

import time

from .controller import MODELS, SONY_VID, init_sdl

try:
    import hid as _hid
except Exception:
    _hid = None


def run() -> int:
    print("PulsePad - diagnostico de enlace\n")

    init_sdl()
    import pygame

    pygame.event.pump()
    count = pygame.joystick.get_count()
    print(f"SDL/pygame : {count} mando(s) detectado(s)")
    for i in range(count):
        joy = pygame.joystick.Joystick(i)
        joy.init()
        print(f"  [{i}] {joy.get_name()}")
        print(f"      ejes={joy.get_numaxes()} botones={joy.get_numbuttons()} hats={joy.get_numhats()}")
        print(f"      bateria SDL = {joy.get_power_level()}")

    print(f"\nhidapi     : {'disponible' if _hid else 'NO disponible'}")
    if _hid:
        devices = _hid.enumerate(SONY_VID)
        print(f"  interfaces Sony (VID 0x{SONY_VID:04x}): {len(devices)}")
        for d in devices:
            print(f"  - PID 0x{d['product_id']:04x} {d.get('product_string')} "
                  f"usage {d.get('usage_page')}/{d.get('usage')}")
        candidates = [d for d in devices
                      if d.get("usage_page") == 1 and d.get("usage") == 5]
        if not candidates:
            print("  -> sin interfaz de juego (usage 1/5): el mando esta apagado o no emparejado")
        for d in candidates:
            try:
                dev = _hid.device()
                dev.open_path(d["path"])
                dev.set_nonblocking(1)
            except Exception as exc:
                print(f"  -> no se pudo abrir PID 0x{d['product_id']:04x}: {exc}")
                continue
            print(f"  -> abierto PID 0x{d['product_id']:04x}, leyendo 3 s de informes...")
            try:
                dev.write(bytes([0x05, 0xFF, 0x00, 0x00, 0x00]))
            except Exception:
                pass
            t0 = time.perf_counter()
            seen: dict[int, int] = {}
            battery = None
            while time.perf_counter() - t0 < 3.0:
                data = dev.read(96, 0)
                if data:
                    rid = data[0]
                    seen[rid] = seen.get(rid, 0) + 1
                    if battery is None:
                        battery = _battery(data, rid, d["product_id"])
                time.sleep(0.001)
            dur = time.perf_counter() - t0
            total = sum(seen.values())
            print(f"     informes: {total} en {dur:.2f}s -> {total / dur:.0f} Hz")
            print(f"     ids: { {hex(k): v for k, v in seen.items()} }")
            print(f"     bateria: {battery or 'no detectada'}")
            dev.close()
    print("\nListo.")
    return 0


def _battery(data, rid, pid) -> str | None:
    if pid in (0x05C4, 0x09CC):
        off = 30 + (2 if rid == 0x11 else 0)
    elif pid in (0x0CE6, 0x0DF2):
        off = 53 + (1 if rid == 0x31 else 0)
    else:
        return None
    if len(data) <= off:
        return None
    raw = data[off]
    return f"{min(raw & 0x0F, 10) * 10}% (nivel {raw & 0x0F}/10, estado 0x{raw >> 4:x})"


__all__ = ["run", "MODELS"]
