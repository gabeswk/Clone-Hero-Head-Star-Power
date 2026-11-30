"""Envio de teclas no Windows via ``SendInput`` (ctypes, sem dependências extras).

Por que ``SendInput`` com *scancode*?
    Jogos feitos em Unity (como o Clone Hero) leem o teclado por mensagens/
    RawInput/DirectInput e muitas vezes ignoram eventos baseados apenas em
    *virtual-key*. Eventos com ``KEYEVENTF_SCANCODE`` se parecem com os de um
    teclado físico e têm a melhor compatibilidade. O modo ``virtual_key`` fica
    disponível como alternativa.

Limitações documentadas:
    * Se o Clone Hero for executado **como administrador**, este programa também
      precisa ser (UIPI bloqueia injeção de input em processos de maior privilégio).
    * Jogos com anti-cheat que filtram eventos "injetados" podem ignorar o input
      (não é o caso do Clone Hero, mas vale registrar).
"""

from __future__ import annotations

import ctypes
import sys
import threading
import time
from ctypes import wintypes
from typing import Callable, Optional, Protocol

from utils.keymap import ResolvedKey, resolve_key
from utils.logger import get_logger

log = get_logger("keyboard")

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008
MAPVK_VK_TO_VSC = 0


class InputError(RuntimeError):
    """Falha ao enviar input de teclado."""


class KeyBackend(Protocol):
    """Interface de um backend de teclado (permite mocks nos testes)."""

    def press(self, key: ResolvedKey) -> None: ...
    def release(self, key: ResolvedKey) -> None: ...


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),  # ULONG_PTR
    ]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _INPUT_UNION(ctypes.Union):
    # Todos os membros precisam existir para que sizeof(INPUT) seja o correto (40 bytes em x64).
    _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUT_UNION)]


class WindowsSendInputBackend:
    """Backend real baseado em ``user32.SendInput``."""

    def __init__(self, method: str = "scancode") -> None:
        if sys.platform != "win32":
            raise InputError("SendInput só está disponível no Windows")
        self.method = method
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)  # type: ignore[attr-defined]
        self._user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
        self._user32.SendInput.restype = wintypes.UINT
        self._user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
        self._user32.MapVirtualKeyW.restype = wintypes.UINT

    def press(self, key: ResolvedKey) -> None:
        self._send(key, key_up=False)

    def release(self, key: ResolvedKey) -> None:
        self._send(key, key_up=True)

    def _send(self, key: ResolvedKey, key_up: bool) -> None:
        flags = KEYEVENTF_KEYUP if key_up else 0
        vk, scan = key.vk, 0
        if self.method == "scancode":
            scan = self._user32.MapVirtualKeyW(key.vk, MAPVK_VK_TO_VSC)
            if scan == 0:
                raise InputError(f"Não foi possível obter o scancode de {key.name!r}")
            vk = 0
            flags |= KEYEVENTF_SCANCODE
            if key.extended:
                flags |= KEYEVENTF_EXTENDEDKEY
        event = _INPUT(type=INPUT_KEYBOARD)
        event.ki = _KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)
        sent = self._user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(_INPUT))
        if sent != 1:
            raise InputError(f"SendInput falhou (erro {ctypes.get_last_error()})")


class KeyboardController:
    """Envia *toques* (pressionar + soltar) de uma tecla configurável.

    Garantias:
        * a tecla **sempre** é solta (``finally``), mesmo em caso de erro;
        * toques não se sobrepõem: se um toque está em andamento, outro é recusado;
        * o toque é feito em uma thread curta para não bloquear o laço de visão.
    """

    def __init__(self, backend: Optional[KeyBackend] = None, key_name: str = "h",
                 hold_ms: int = 40, method: str = "scancode",
                 on_result: Optional[Callable[[bool, str], None]] = None) -> None:
        self._backend = backend
        self._method = method
        self._key = resolve_key(key_name)
        self._hold_s = max(0.0, hold_ms / 1000.0)
        self._on_result = on_result
        self._tap_lock = threading.Lock()
        self._idle = threading.Event()
        self._idle.set()
        self._pressed = False
        self.taps_sent = 0

    # -- configuração ---------------------------------------------------
    def set_result_callback(self, callback: Optional[Callable[[bool, str], None]]) -> None:
        """Define o callback chamado (em outra thread) após cada toque."""
        self._on_result = callback

    @property
    def key_name(self) -> str:
        """Nome da tecla configurada."""
        return self._key.name

    def configure(self, key_name: str, hold_ms: int, method: str) -> None:
        """Atualiza tecla, duração do toque e método de envio."""
        self._key = resolve_key(key_name)
        self._hold_s = max(0.0, hold_ms / 1000.0)
        if method != self._method:
            self._method = method
            self._backend = None  # será recriado sob demanda
        log.info("Tecla configurada: %s (método=%s, toque=%.0f ms)",
                 self._key.name, self._method, self._hold_s * 1000)

    def _get_backend(self) -> KeyBackend:
        if self._backend is None:
            self._backend = WindowsSendInputBackend(self._method)
        return self._backend

    # -- envio ----------------------------------------------------------
    def tap(self, blocking: bool = False) -> bool:
        """Dispara um toque da tecla.

        Returns:
            ``True`` se o toque foi iniciado; ``False`` se outro estava em andamento.
        """
        if not self._tap_lock.acquire(blocking=False):
            log.warning("Toque ignorado: outro toque ainda em andamento")
            return False
        self._idle.clear()
        if blocking:
            self._do_tap()
        else:
            threading.Thread(target=self._do_tap, name="key-tap", daemon=True).start()
        return True

    def _do_tap(self) -> None:
        key = self._key
        ok, message = True, f"Tecla '{key.name}' enviada"
        try:
            backend = self._get_backend()
            backend.press(key)
            self._pressed = True
            if self._hold_s:
                time.sleep(self._hold_s)
        except Exception as exc:  # noqa: BLE001 - registrar e informar a GUI
            ok, message = False, f"Falha ao enviar '{key.name}': {exc}"
            log.error(message, exc_info=True)
        finally:
            self._safe_release(key)
            self._tap_lock.release()
            self._idle.set()
        if ok:
            self.taps_sent += 1
            log.info(message)
        if self._on_result is not None:
            try:
                self._on_result(ok, message)
            except Exception:  # noqa: BLE001
                log.exception("Erro no callback de resultado do teclado")

    def _safe_release(self, key: ResolvedKey) -> None:
        if not self._pressed:
            return
        try:
            self._get_backend().release(key)
        except Exception:  # noqa: BLE001
            log.error("Falha ao soltar a tecla '%s'", key.name, exc_info=True)
        finally:
            self._pressed = False

    def release_all(self) -> None:
        """Garante que a tecla não fique pressionada (chamado ao encerrar)."""
        self._safe_release(self._key)

    def wait_idle(self, timeout: float = 2.0) -> bool:
        """Aguarda o fim de um toque em andamento (útil em testes e no encerramento)."""
        return self._idle.wait(timeout)
