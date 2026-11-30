"""Inicialização com o Windows (chave ``HKCU\\...\\Run``), **somente com consentimento**.

Usa apenas o registro do *usuário atual* (não exige administrador) e nunca é
chamado automaticamente: a interface pede confirmação explícita antes.
"""

from __future__ import annotations

import subprocess
import sys

from utils import paths
from utils.logger import get_logger

log = get_logger("autostart")

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "CloneHeroHeadStarPower"


class AutostartError(RuntimeError):
    """Falha ao consultar ou alterar a inicialização automática."""


def is_supported() -> bool:
    """Somente no Windows."""
    return sys.platform == "win32"


def build_command() -> str:
    """Linha de comando registrada (com aspas para caminhos com espaços)."""
    return subprocess.list2cmdline(paths.launch_command())


def is_enabled() -> bool:
    """Indica se existe a entrada de inicialização automática."""
    if not is_supported():
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, VALUE_NAME)
            return True
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise AutostartError(f"Não foi possível ler o registro: {exc}") from exc


def enable() -> None:
    """Cria a entrada de inicialização automática."""
    if not is_supported():
        raise AutostartError("Disponível apenas no Windows.")
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, build_command())
        log.info("Inicialização com o Windows ativada")
    except OSError as exc:
        raise AutostartError(f"Não foi possível gravar no registro: {exc}") from exc


def disable() -> None:
    """Remove a entrada (não falha se ela não existir)."""
    if not is_supported():
        return
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, VALUE_NAME)
        log.info("Inicialização com o Windows desativada")
    except FileNotFoundError:
        return
    except OSError as exc:
        raise AutostartError(f"Não foi possível remover do registro: {exc}") from exc
