"""Ajustes reales de Windows que afectan al input lag.

Todo lo de aqui es reversible y se puede consultar antes de tocar nada.
Nada requiere permisos de administrador salvo lo marcado explicitamente.
"""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

IS_WIN = sys.platform == "win32"

NORMAL_PRIORITY_CLASS = 0x00000020
HIGH_PRIORITY_CLASS = 0x00000080
THREAD_PRIORITY_NORMAL = 0
THREAD_PRIORITY_HIGHEST = 2

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True) if IS_WIN else None
winmm = ctypes.WinDLL("winmm", use_last_error=True) if IS_WIN else None

if IS_WIN:
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.GetCurrentThread.restype = wintypes.HANDLE
    kernel32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.SetPriorityClass.restype = wintypes.BOOL
    kernel32.SetThreadPriority.argtypes = [wintypes.HANDLE, ctypes.c_int]
    kernel32.SetThreadPriority.restype = wintypes.BOOL
    winmm.timeBeginPeriod.argtypes = [wintypes.UINT]
    winmm.timeBeginPeriod.restype = wintypes.UINT
    winmm.timeEndPeriod.argtypes = [wintypes.UINT]
    winmm.timeEndPeriod.restype = wintypes.UINT


# --- prioridad --------------------------------------------------------------
def set_process_priority(high: bool) -> bool:
    """HIGH_PRIORITY_CLASS evita que Windows deje el hilo de sondeo sin CPU."""
    if not IS_WIN:
        return False
    cls = HIGH_PRIORITY_CLASS if high else NORMAL_PRIORITY_CLASS
    return bool(kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), cls))


def set_current_thread_priority(high: bool) -> bool:
    if not IS_WIN:
        return False
    prio = THREAD_PRIORITY_HIGHEST if high else THREAD_PRIORITY_NORMAL
    return bool(kernel32.SetThreadPriority(kernel32.GetCurrentThread(), prio))


# --- resolucion del temporizador -------------------------------------------
class TimerResolution:
    """timeBeginPeriod(1) baja el grano del planificador de 15.6 ms a 1 ms."""

    def __init__(self) -> None:
        self._active = False

    @property
    def active(self) -> bool:
        return self._active

    def enable(self, ms: int = 1) -> bool:
        if not IS_WIN or self._active:
            return self._active
        self._active = winmm.timeBeginPeriod(ms) == 0
        return self._active

    def disable(self) -> None:
        if IS_WIN and self._active:
            winmm.timeEndPeriod(1)
            self._active = False


timer_resolution = TimerResolution()


# --- Game DVR / captura en segundo plano -----------------------------------
# Claves por usuario (HKCU): no hace falta administrador.
_GAMEDVR_VALUES = [
    (r"System\GameConfigStore", "GameDVR_Enabled"),
    (r"SOFTWARE\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled"),
    (r"SOFTWARE\Microsoft\Windows\CurrentVersion\GameDVR", "HistoricalCaptureEnabled"),
]
_GAMEBAR_VALUES = [
    (r"SOFTWARE\Microsoft\GameBar", "AutoGameModeEnabled"),
]


def _read_dw(path: str, name: str) -> int | None:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_READ) as k:
            val, _ = winreg.QueryValueEx(k, name)
            return int(val)
    except OSError:
        return None


def _write_dw(path: str, name: str, value: int) -> bool:
    import winreg

    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, int(value))
        return True
    except OSError:
        return False


def gamedvr_state() -> bool | None:
    """True = grabacion de fondo activada, False = desactivada, None = desconocido."""
    states = []
    for path, name in _GAMEDVR_VALUES + _GAMEBAR_VALUES:
        v = _read_dw(path, name)
        if v is not None:
            states.append(bool(v))
    if not states:
        return None
    return any(states)


def set_gamedvr(enabled: bool) -> bool:
    ok = True
    for path, name in _GAMEDVR_VALUES + _GAMEBAR_VALUES:
        ok = _write_dw(path, name, 1 if enabled else 0) and ok
    return ok


# --- plan de energia -------------------------------------------------------
def activate_high_performance_plan() -> bool:
    """Lanza powercfg con UAC para poner el plan de energia en alto rendimiento."""
    if not IS_WIN:
        return False
    try:
        rc = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", "powercfg.exe", "/setactive SCHEME_MIN", None, 1
        )
        return rc > 32
    except Exception:
        return False
