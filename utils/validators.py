"""Funções de validação reutilizáveis (configurações, teclas, atalhos)."""

from __future__ import annotations

import re
from typing import Any, Iterable, Sequence

from utils.keymap import is_supported_key, normalize_key_name

_MODIFIERS = {"ctrl", "alt", "shift", "cmd"}
_HOTKEY_NAMES = {"space", "enter", "tab", "esc", "home", "end", "insert", "delete",
                 "page_up", "page_down", "up", "down", "left", "right"}
_FKEY = re.compile(r"^f([1-9]|1[0-9]|2[0-4])$")


def validate_number(value: Any, minimum: float, maximum: float,
                    *, integer: bool = False) -> float | int:
    """Valida um número dentro de ``[minimum, maximum]``.

    Booleanos são rejeitados (``True`` seria aceito como 1 por engano).

    Raises:
        ValueError: se o valor não for numérico, for NaN/infinito ou estiver fora do intervalo.
    """
    if isinstance(value, bool):
        raise ValueError("valor booleano não é um número válido")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"valor não numérico: {value!r}") from exc
    if number != number or number in (float("inf"), float("-inf")):
        raise ValueError("valor não finito")
    if integer:
        if number != int(number):
            raise ValueError(f"esperado inteiro, recebido {value!r}")
        number = int(number)
    if not (minimum <= number <= maximum):
        raise ValueError(f"valor {number} fora do intervalo [{minimum}, {maximum}]")
    return number


def validate_bool(value: Any) -> bool:
    """Aceita apenas booleanos reais."""
    if isinstance(value, bool):
        return value
    raise ValueError(f"esperado booleano, recebido {value!r}")


def validate_choice(value: Any, choices: Iterable[str]) -> str:
    """Valida que ``value`` está entre as opções permitidas."""
    options = tuple(choices)
    if isinstance(value, str) and value in options:
        return value
    raise ValueError(f"valor {value!r} inválido; opções: {', '.join(options)}")


def validate_key_name(value: Any) -> str:
    """Valida e normaliza o nome de uma tecla suportada."""
    if not isinstance(value, str) or not is_supported_key(value):
        raise ValueError(f"tecla não suportada: {value!r}")
    return normalize_key_name(value)


def validate_hotkey(value: Any) -> str:
    """Valida um atalho global no formato do pynput, ex.: ``<ctrl>+<alt>+r``.

    Exige ao menos um modificador e exatamente uma tecla final.
    """
    if not isinstance(value, str) or not value.strip():
        raise ValueError("atalho vazio")
    parts = [part.strip().lower() for part in value.split("+")]
    modifiers: list[str] = []
    keys: list[str] = []
    for part in parts:
        if not part:
            raise ValueError(f"atalho malformado: {value!r}")
        if part.startswith("<") and part.endswith(">"):
            name = part[1:-1]
            if name in _MODIFIERS:
                modifiers.append(name)
            elif name in _HOTKEY_NAMES or _FKEY.match(name):
                keys.append(part)
            else:
                raise ValueError(f"tecla de atalho desconhecida: {part}")
        elif len(part) == 1 and part.isalnum():
            keys.append(part)
        else:
            raise ValueError(f"tecla de atalho inválida: {part!r}")
    if not modifiers:
        raise ValueError("o atalho precisa de ao menos um modificador (<ctrl>, <alt>, <shift>)")
    if len(keys) != 1:
        raise ValueError("o atalho precisa de exatamente uma tecla final")
    return "+".join(parts)


def validate_str_list(value: Any, *, min_items: int = 0, max_items: int = 20) -> list[str]:
    """Valida uma lista de strings não vazias."""
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise ValueError("esperada uma lista de textos")
    items = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("a lista contém item inválido")
        items.append(item.strip())
    if not (min_items <= len(items) <= max_items):
        raise ValueError(f"a lista deve ter entre {min_items} e {max_items} itens")
    return items
