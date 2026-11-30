"""Resolução de caminhos para execução normal e para executável PyInstaller.

Dois conceitos distintos:

* ``resource_path``: arquivos *empacotados* com o programa (ícones, modelos,
  defaults). Em um executável PyInstaller ficam em ``sys._MEIPASS``.
* ``user_data_dir``: arquivos *graváveis* (configurações, logs, modelo baixado).
  Ficam em ``%APPDATA%\\CloneHeroHeadStarPower`` e nunca dentro do pacote.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

APP_NAME = "CloneHeroHeadStarPower"
MODEL_FILENAME = "face_landmarker.task"
DATA_DIR_ENV = "CHHSP_DATA_DIR"


def is_frozen() -> bool:
    """Retorna ``True`` quando executado a partir de um executável PyInstaller."""
    return bool(getattr(sys, "frozen", False))


def project_root() -> Path:
    """Raiz do projeto (ou pasta temporária de extração no PyInstaller)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parent.parent


def resource_path(*parts: str) -> Path:
    """Caminho de um recurso empacotado (somente leitura)."""
    return project_root().joinpath(*parts)


def user_data_dir() -> Path:
    """Pasta gravável do usuário; é criada se não existir.

    Pode ser sobrescrita pela variável de ambiente ``CHHSP_DATA_DIR``
    (útil para testes e para uso portátil).
    """
    override = os.environ.get(DATA_DIR_ENV)
    if override:
        base = Path(override)
    else:
        appdata = os.environ.get("APPDATA")
        base = (Path(appdata) if appdata else Path.home() / ".config") / APP_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def config_path() -> Path:
    """Caminho do arquivo ``settings.json``."""
    return user_data_dir() / "settings.json"


def log_dir() -> Path:
    """Pasta de logs."""
    path = user_data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def user_models_dir() -> Path:
    """Pasta de modelos baixados pelo usuário."""
    path = user_data_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def model_search_paths(filename: str = MODEL_FILENAME) -> list[Path]:
    """Lista, em ordem de prioridade, os locais onde o modelo é procurado."""
    candidates = [
        resource_path("models", filename),
        Path.cwd() / "models" / filename,
        user_models_dir() / filename,
    ]
    unique: list[Path] = []
    for candidate in candidates:
        if candidate not in unique:
            unique.append(candidate)
    return unique


def find_model(filename: str = MODEL_FILENAME) -> Optional[Path]:
    """Retorna o primeiro arquivo de modelo existente ou ``None``."""
    for candidate in model_search_paths(filename):
        if candidate.is_file():
            return candidate
    return None


def icon_path(name: str) -> Optional[Path]:
    """Caminho de um ícone em ``assets/icons`` se existir."""
    path = resource_path("assets", "icons", name)
    return path if path.is_file() else None


def launch_command() -> list[str]:
    """Comando que reinicia este programa (usado na inicialização com o Windows)."""
    if is_frozen():
        return [sys.executable]
    interpreter = Path(sys.executable)
    pythonw = interpreter.with_name("pythonw.exe")
    if pythonw.is_file():
        interpreter = pythonw
    return [str(interpreter), str(project_root() / "main.py")]
