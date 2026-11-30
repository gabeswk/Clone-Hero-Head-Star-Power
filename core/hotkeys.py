"""Atalhos globais (funcionam mesmo com o jogo em foco) via ``pynput``.

Os callbacks rodam na thread do ``pynput``; quem os registra deve apenas
*enfileirar* trabalho para a thread da interface (veja ``gui.main_window.UiBridge``).
"""

from __future__ import annotations

from typing import Callable, Optional

from utils.logger import get_logger

log = get_logger("hotkeys")


class GlobalHotkeys:
    """Registra e gerencia atalhos globais."""

    def __init__(self) -> None:
        self._listener: Optional[object] = None
        self.available = True
        self.error: Optional[str] = None

    def start(self, mapping: dict[str, Callable[[], None]]) -> bool:
        """(Re)inicia o listener com ``{"<ctrl>+<alt>+r": callback}``.

        Returns:
            ``True`` se o listener foi iniciado.
        """
        self.stop()
        if not mapping:
            return False
        try:
            from pynput import keyboard

            listener = keyboard.GlobalHotKeys(mapping)
            listener.daemon = True
            listener.start()
            self._listener = listener
            log.info("Atalhos globais ativos: %s", ", ".join(mapping))
            return True
        except Exception as exc:  # noqa: BLE001
            self.available = False
            self.error = f"Atalhos globais indisponíveis: {exc}"
            log.error(self.error, exc_info=True)
            return False

    def stop(self) -> None:
        """Remove os atalhos."""
        listener = self._listener
        self._listener = None
        if listener is not None:
            try:
                listener.stop()  # type: ignore[attr-defined]
            except Exception:  # noqa: BLE001
                log.warning("Erro ao parar atalhos globais", exc_info=True)
