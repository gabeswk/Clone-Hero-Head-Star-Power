"""Configuração compartilhada dos testes (sem webcam, sem Tkinter)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
for path in (ROOT, ROOT / "tests"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """Redireciona a pasta de dados do usuário para um diretório temporário."""
    monkeypatch.setenv("CHHSP_DATA_DIR", str(tmp_path))
    return tmp_path
