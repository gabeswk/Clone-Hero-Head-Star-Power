"""Gera assets/icons/app.ico e app.png a partir do ícone desenhado em gui/tray.py."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gui.tray import create_icon_image  # noqa: E402


def main() -> int:
    target = ROOT / "assets" / "icons"
    target.mkdir(parents=True, exist_ok=True)
    big = create_icon_image(256)
    big.save(target / "app.png")
    big.save(target / "app.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(f"Ícones gerados em {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
