"""Tabela de teclas suportadas (nomes → virtual-key codes do Windows)."""

from __future__ import annotations

from dataclasses import dataclass

_NAMED_KEYS: dict[str, int] = {
    "space": 0x20, "enter": 0x0D, "tab": 0x09, "esc": 0x1B, "backspace": 0x08,
    "shift": 0x10, "ctrl": 0x11, "alt": 0x12,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22,
}
_PUNCTUATION: dict[str, int] = {
    ";": 0xBA, "=": 0xBB, ",": 0xBC, "-": 0xBD, ".": 0xBE, "/": 0xBF,
    "`": 0xC0, "[": 0xDB, "\\": 0xDC, "]": 0xDD, "'": 0xDE,
}
# Teclas que exigem KEYEVENTF_EXTENDEDKEY ao usar scancode.
EXTENDED_KEYS = frozenset({0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x24, 0x23, 0x21, 0x22})


@dataclass(frozen=True)
class ResolvedKey:
    """Tecla resolvida para o formato do Windows."""

    name: str
    vk: int
    extended: bool


def _build_table() -> dict[str, int]:
    table: dict[str, int] = dict(_NAMED_KEYS)
    table.update(_PUNCTUATION)
    for code in range(ord("a"), ord("z") + 1):
        table[chr(code)] = ord(chr(code).upper())
    for digit in range(10):
        table[str(digit)] = ord("0") + digit
    for number in range(1, 13):
        table[f"f{number}"] = 0x70 + number - 1
    return table


KEY_TABLE: dict[str, int] = _build_table()


def normalize_key_name(name: str) -> str:
    """Normaliza o nome (minúsculas, sem espaços nas pontas)."""
    return str(name).strip().lower()


def is_supported_key(name: str) -> bool:
    """Indica se ``name`` é uma tecla suportada."""
    return normalize_key_name(name) in KEY_TABLE


def resolve_key(name: str) -> ResolvedKey:
    """Converte um nome de tecla em :class:`ResolvedKey`.

    Raises:
        ValueError: se a tecla não for suportada.
    """
    normalized = normalize_key_name(name)
    if normalized not in KEY_TABLE:
        raise ValueError(f"Tecla não suportada: {name!r}")
    vk = KEY_TABLE[normalized]
    return ResolvedKey(normalized, vk, vk in EXTENDED_KEYS)


def supported_key_names() -> list[str]:
    """Lista ordenada de nomes de teclas aceitos."""
    return sorted(KEY_TABLE)
