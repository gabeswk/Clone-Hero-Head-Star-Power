"""Ícone da bandeja do Windows (``pystray``) e geração do ícone do app.

``pystray`` + ``Pillow`` são dependências adicionais justificadas: o Tkinter
não possui suporte nativo a ícone de bandeja.
"""

from __future__ import annotations

import math
from typing import Callable, Optional

from utils.logger import get_logger

log = get_logger("tray")


def create_icon_image(size: int = 64):
    """Gera o ícone do aplicativo (estrela laranja sobre fundo escuro) com Pillow."""
    from PIL import Image, ImageDraw

    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=size // 5, fill=(29, 32, 41, 255))
    cx = cy = size / 2
    outer, inner = size * 0.40, size * 0.17
    points = []
    for i in range(10):
        radius = outer if i % 2 == 0 else inner
        angle = -math.pi / 2 + i * math.pi / 5
        points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle) + size * 0.03))
    draw.polygon(points, fill=(255, 159, 28, 255))
    return image


def tray_available() -> bool:
    """Indica se ``pystray`` pode ser importado."""
    try:
        import pystray  # noqa: F401
        return True
    except Exception:  # noqa: BLE001 - pystray pode falhar por backend ausente
        return False


class TrayController:
    """Gerencia o ícone da bandeja e seu menu."""

    def __init__(self, title: str, callbacks: dict[str, Callable[[], None]]) -> None:
        self._title = title
        self._callbacks = callbacks
        self._icon: Optional[object] = None

    @property
    def running(self) -> bool:
        """``True`` se o ícone está ativo."""
        return self._icon is not None

    def start(self) -> bool:
        """Cria o ícone em uma thread própria. Retorna ``False`` se indisponível."""
        if self._icon is not None:
            return True
        try:
            import pystray

            def action(name: str):
                return lambda icon, item: self._callbacks[name]()

            menu = pystray.Menu(
                pystray.MenuItem("Mostrar janela", action("show"), default=True),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Iniciar monitoramento", action("start")),
                pystray.MenuItem("Pausar / Retomar", action("toggle_pause")),
                pystray.MenuItem("Recalibrar", action("recalibrate")),
                pystray.MenuItem("Parar monitoramento", action("stop")),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Encerrar", action("quit")),
            )
            icon = pystray.Icon("CloneHeroHeadSP", create_icon_image(64), self._title, menu)
            icon.run_detached()
            self._icon = icon
            log.info("Ícone da bandeja criado")
            return True
        except Exception:  # noqa: BLE001
            log.error("Não foi possível criar o ícone da bandeja", exc_info=True)
            self._icon = None
            return False

    def stop(self) -> None:
        """Remove o ícone da bandeja."""
        icon, self._icon = self._icon, None
        if icon is not None:
            try:
                icon.stop()  # type: ignore[attr-defined]
            except Exception:  # noqa: BLE001
                log.warning("Erro ao remover o ícone da bandeja", exc_info=True)

    def notify(self, message: str, title: str = "Clone Hero Head Star Power") -> None:
        """Exibe uma notificação do Windows (se o ícone estiver ativo)."""
        if self._icon is None:
            return
        try:
            self._icon.notify(message, title)  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            log.debug("Notificação não suportada", exc_info=True)
