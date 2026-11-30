"""Testes dos validadores e do mapa de teclas."""

import pytest

from utils import validators as v
from utils.keymap import resolve_key


def test_number_range_and_integer():
    assert v.validate_number("5", 0, 10, integer=True) == 5
    assert v.validate_number(2.5, 0, 10) == 2.5
    for bad in (11, -1, "abc", None, True, float("nan")):
        with pytest.raises(ValueError):
            v.validate_number(bad, 0, 10)
    with pytest.raises(ValueError):
        v.validate_number(2.5, 0, 10, integer=True)


def test_bool_and_choice():
    assert v.validate_bool(True) is True
    with pytest.raises(ValueError):
        v.validate_bool("true")
    assert v.validate_choice("a", ["a", "b"]) == "a"
    with pytest.raises(ValueError):
        v.validate_choice("c", ["a", "b"])


@pytest.mark.parametrize("name,vk", [("h", 0x48), ("H", 0x48), ("space", 0x20), ("f5", 0x74),
                                     ("7", 0x37), ("up", 0x26)])
def test_valid_keys(name, vk):
    assert resolve_key(name).vk == vk
    assert v.validate_key_name(name) == name.lower()


@pytest.mark.parametrize("name", ["", "hh", "ctrl+h", "é", None, 5, "f13"])
def test_invalid_keys(name):
    with pytest.raises(ValueError):
        v.validate_key_name(name)


def test_extended_flag_for_arrow_keys():
    assert resolve_key("up").extended
    assert not resolve_key("h").extended


@pytest.mark.parametrize("hotkey", ["<ctrl>+<alt>+r", "<ctrl>+<shift>+<f9>", "<alt>+1", "<ctrl>+<space>"])
def test_valid_hotkeys(hotkey):
    assert v.validate_hotkey(hotkey) == hotkey


@pytest.mark.parametrize("hotkey", ["", "r", "<ctrl>", "<ctrl>+<alt>", "<ctrl>++r", "<ctrl>+<foo>+r",
                                    "<ctrl>+r+t", None, "ctrl+r"])
def test_invalid_hotkeys(hotkey):
    with pytest.raises(ValueError):
        v.validate_hotkey(hotkey)


def test_str_list():
    assert v.validate_str_list([" a.exe ", "b.exe"], min_items=1) == ["a.exe", "b.exe"]
    for bad in ("a.exe", [], [""], [1], None):
        with pytest.raises(ValueError):
            v.validate_str_list(bad, min_items=1)
