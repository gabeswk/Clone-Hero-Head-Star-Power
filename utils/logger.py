"""Configuração de logging com rotação de arquivo.

Nenhuma imagem da webcam nem dado pessoal é registrado: apenas eventos do
programa (estados, gestos, inputs, erros).
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

from utils import paths

LOGGER_NAME = "chhsp"
LOG_FILENAME = "clone_hero_head_sp.log"
MAX_BYTES = 1_000_000
BACKUP_COUNT = 3
_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(threadName)s | %(message)s"
VALID_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


def get_logger(name: str) -> logging.Logger:
    """Retorna um logger filho do logger raiz da aplicação."""
    if name.startswith(LOGGER_NAME):
        return logging.getLogger(name)
    return logging.getLogger(f"{LOGGER_NAME}.{name}")


def setup_logging(level: str = "INFO", directory: Optional[Path] = None,
                  console: bool = True) -> Path:
    """Configura (ou reconfigura) o logging da aplicação.

    Pode ser chamada várias vezes sem duplicar handlers.

    Returns:
        Caminho do arquivo de log.
    """
    directory = directory or paths.log_dir()
    directory.mkdir(parents=True, exist_ok=True)
    log_file = directory / LOG_FILENAME

    root = logging.getLogger(LOGGER_NAME)
    root.setLevel(_to_level(level))
    root.propagate = False
    for handler in list(root.handlers):
        root.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(_FORMAT)
    file_handler = RotatingFileHandler(
        log_file, maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    # Em executável "windowed" sys.stderr é None.
    if console and sys.stderr is not None:
        stream_handler = logging.StreamHandler(sys.stderr)
        stream_handler.setFormatter(formatter)
        root.addHandler(stream_handler)
    return log_file


def set_level(level: str) -> None:
    """Altera o nível de log em tempo de execução."""
    logging.getLogger(LOGGER_NAME).setLevel(_to_level(level))


def _to_level(level: str) -> int:
    value = logging.getLevelName(str(level).upper())
    return value if isinstance(value, int) else logging.INFO
