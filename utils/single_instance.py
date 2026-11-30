"""Impede duas instâncias simultâneas (duas instâncias enviariam a tecla em dobro)."""

from __future__ import annotations

import ctypes
import sys
from typing import Optional

from utils.logger import get_logger

log = get_logger("single_instance")
_ERROR_ALREADY_EXISTS = 183
_MUTEX_NAME = "Local\\CloneHeroHeadStarPower.SingleInstance"


class SingleInstance:
    """Mutex nomeado do Windows. Em outros sistemas, sempre permite."""

    def __init__(self) -> None:
        self._handle: Optional[int] = None
        self.is_primary = True
        if sys.platform != "win32":
            return
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
            kernel32.CreateMutexW.restype = ctypes.c_void_p
            kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
            handle = kernel32.CreateMutexW(None, False, _MUTEX_NAME)
            self._handle = handle
            self.is_primary = ctypes.get_last_error() != _ERROR_ALREADY_EXISTS
        except Exception:  # noqa: BLE001 - não impedir a execução por falha do guard
            log.warning("Não foi possível criar o mutex de instância única", exc_info=True)
            self.is_primary = True

    def release(self) -> None:
        """Libera o mutex."""
        if self._handle and sys.platform == "win32":
            try:
                kernel32 = ctypes.WinDLL("kernel32")  # type: ignore[attr-defined]
                kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
                kernel32.CloseHandle(ctypes.c_void_p(self._handle))
            except Exception:  # noqa: BLE001
                log.debug("Falha ao liberar mutex", exc_info=True)
            self._handle = None
