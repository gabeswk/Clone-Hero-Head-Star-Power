"""Detecção da janela em foco para saber se o Clone Hero está ativo (Windows).

Usa apenas APIs do ``user32``/``kernel32`` via ctypes:
``GetForegroundWindow`` → ``GetWindowThreadProcessId`` → nome do executável
(``QueryFullProcessImageNameW``) e título da janela (``GetWindowTextW``).

Se a API não estiver disponível (ex.: sistema não-Windows) ou falhar, o status
é :attr:`FocusStatus.UNAVAILABLE` — **nunca** afirmamos que o controle de foco
está funcionando quando não está.
"""

from __future__ import annotations

import ctypes
import os
import sys
import time
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Optional, Sequence

from utils.logger import get_logger

log = get_logger("game_detector")
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


class FocusStatus(Enum):
    """Situação do foco em relação ao jogo."""

    GAME_FOCUSED = "game_focused"
    OTHER_FOCUSED = "other_focused"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class ForegroundInfo:
    """Dados brutos da janela em primeiro plano."""

    process_name: str
    title: str


@dataclass(frozen=True)
class FocusInfo:
    """Resultado de uma checagem de foco."""

    status: FocusStatus
    process_name: str = ""
    title: str = ""
    message: str = ""


ForegroundProvider = Callable[[], Optional[ForegroundInfo]]


def query_foreground_window() -> Optional[ForegroundInfo]:
    """Consulta a janela em primeiro plano. ``None`` se indisponível."""
    if sys.platform != "win32":
        return None
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)  # type: ignore[attr-defined]
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
        from ctypes import wintypes

        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ForegroundInfo("", "")
        title_buffer = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, title_buffer, 256)

        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        process_name = ""
        handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if handle:
            try:
                size = wintypes.DWORD(1024)
                path_buffer = ctypes.create_unicode_buffer(size.value)
                if kernel32.QueryFullProcessImageNameW(handle, 0, path_buffer, ctypes.byref(size)):
                    process_name = os.path.basename(path_buffer.value)
            finally:
                kernel32.CloseHandle(handle)
        return ForegroundInfo(process_name, title_buffer.value)
    except Exception:  # noqa: BLE001
        log.warning("Falha ao consultar a janela em foco", exc_info=True)
        return None


class GameDetector:
    """Decide se o Clone Hero está em foco (com cache curto para economizar CPU)."""

    def __init__(self, process_names: Sequence[str], window_title: str,
                 provider: ForegroundProvider = query_foreground_window,
                 cache_seconds: float = 0.1,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._provider = provider
        self._clock = clock
        self._cache_seconds = cache_seconds
        self._cached: Optional[FocusInfo] = None
        self._cached_at = float("-inf")
        self.configure(process_names, window_title)

    def configure(self, process_names: Sequence[str], window_title: str) -> None:
        """Atualiza nomes de processo e título esperados."""
        self._process_names = {name.strip().lower() for name in process_names if name.strip()}
        self._title = window_title.strip().lower()
        self._cached = None

    def check(self) -> FocusInfo:
        """Retorna o estado de foco atual (usa cache de poucos ms)."""
        now = self._clock()
        if self._cached is not None and (now - self._cached_at) < self._cache_seconds:
            return self._cached
        info = self._evaluate()
        self._cached, self._cached_at = info, now
        return info

    def _evaluate(self) -> FocusInfo:
        foreground = self._provider()
        if foreground is None:
            return FocusInfo(FocusStatus.UNAVAILABLE,
                             message="Detecção da janela em foco indisponível neste sistema.")
        name = foreground.process_name.lower()
        title = foreground.title.lower()
        by_process = bool(name) and name in self._process_names
        by_title = bool(self._title) and self._title in title
        if by_process or by_title:
            return FocusInfo(FocusStatus.GAME_FOCUSED, foreground.process_name, foreground.title)
        return FocusInfo(FocusStatus.OTHER_FOCUSED, foreground.process_name, foreground.title,
                         "Clone Hero não está em foco.")
