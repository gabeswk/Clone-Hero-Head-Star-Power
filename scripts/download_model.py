"""Baixa o modelo face_landmarker.task para a pasta models/ (somente biblioteca padrão)."""

from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
       "face_landmarker/float16/1/face_landmarker.task")
TARGET = Path(__file__).resolve().parent.parent / "models" / "face_landmarker.task"
MIN_SIZE = 1_000_000  # o arquivo real tem alguns MB; menor que isso indica download corrompido


def main() -> int:
    if TARGET.is_file() and TARGET.stat().st_size > MIN_SIZE:
        print(f"Modelo já existe: {TARGET}")
        return 0
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    tmp = TARGET.with_suffix(".part")
    print(f"Baixando modelo de {URL} ...")
    try:
        with urllib.request.urlopen(URL, timeout=60) as response, open(tmp, "wb") as out:
            while chunk := response.read(65536):
                out.write(chunk)
        if tmp.stat().st_size < MIN_SIZE:
            raise OSError("arquivo baixado é pequeno demais")
        tmp.replace(TARGET)
    except Exception as exc:  # noqa: BLE001
        tmp.unlink(missing_ok=True)
        print(f"ERRO: {exc}\nBaixe manualmente a URL acima e salve em: {TARGET}", file=sys.stderr)
        return 1
    print(f"Modelo salvo em {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
