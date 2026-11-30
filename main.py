"""Ponto de entrada do Clone Hero Head Star Power."""

from __future__ import annotations

import argparse
import ctypes
import sys
from typing import Optional, Sequence

from config.settings import SettingsManager
from utils import logger, paths
from utils.single_instance import SingleInstance

APP_TITLE = "Clone Hero Head Star Power"


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Interpreta os argumentos de linha de comando."""
    parser = argparse.ArgumentParser(description=APP_TITLE)
    parser.add_argument("--start", action="store_true", help="inicia o monitoramento ao abrir")
    parser.add_argument("--minimized", action="store_true", help="abre minimizado (bandeja)")
    parser.add_argument("--debug", action="store_true", help="força nível de log DEBUG")
    return parser.parse_args(argv)


def _message_box(text: str) -> None:
    """Exibe uma caixa de mensagem nativa (funciona mesmo sem Tkinter)."""
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, text, APP_TITLE, 0x10)  # type: ignore[attr-defined]
    else:
        print(text, file=sys.stderr)


def _enable_dpi_awareness() -> None:
    """Evita interface borrada em telas com escala > 100%."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - cosmético
        pass


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Executa a aplicação e retorna o código de saída."""
    args = parse_args(argv)
    logger.setup_logging("DEBUG" if args.debug else "INFO")
    log = logger.get_logger("main")
    log.info("=== %s iniciando (frozen=%s) ===", APP_TITLE, paths.is_frozen())

    manager = SettingsManager(paths.config_path())
    settings = manager.load()
    if args.debug:
        settings.log_level = "DEBUG"
    logger.set_level(settings.log_level)

    guard = SingleInstance()
    if not guard.is_primary:
        log.warning("Outra instância já está em execução")
        _message_box("O programa já está em execução (veja a bandeja do Windows).")
        return 1

    _enable_dpi_awareness()
    try:
        from app import Application

        app = Application(manager, settings, start_monitoring=args.start,
                          start_minimized=args.minimized)
        return app.run()
    except Exception as exc:  # noqa: BLE001 - registrar e avisar o usuário
        log.exception("Erro fatal na aplicação")
        _message_box(f"Erro fatal: {exc}\n\nConsulte o log em:\n{paths.log_dir()}")
        return 1
    finally:
        guard.release()
        log.info("=== Encerrado ===")


if __name__ == "__main__":
    sys.exit(main())
