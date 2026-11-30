"""Testes de configuração: padrão, JSON válido, JSON inválido e validação."""

import json

import pytest

from config.settings import Settings, SettingsManager, sanitize_value
from utils import paths


def test_default_values():
    s = Settings()
    assert s.key_name == "h"
    assert s.focus_mode == "require_game"
    assert s.return_angle < s.activation_angle
    assert s.sensitivity == 1.0


def test_defaults_json_matches_dataclass():
    reference = json.loads(paths.resource_path("config", "defaults.json").read_text(encoding="utf-8"))
    assert reference == Settings().to_dict()


def test_creates_file_with_defaults_when_missing(tmp_path):
    manager = SettingsManager(tmp_path / "settings.json")
    settings = manager.load()
    assert settings == Settings()
    assert (tmp_path / "settings.json").exists()


def test_loads_valid_json(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"key_name": "J", "sensitivity": 1.5, "cooldown_ms": 500}))
    settings = SettingsManager(path).load()
    assert settings.key_name == "j"
    assert settings.sensitivity == 1.5
    assert settings.cooldown_ms == 500


def test_recovers_from_corrupted_json(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{ isto não é json ")
    manager = SettingsManager(path)
    settings = manager.load()
    assert settings == Settings()
    assert manager.warnings
    assert list(tmp_path.glob("settings.json.corrupt-*"))
    assert json.loads(path.read_text())["key_name"] == "h"  # arquivo recriado


def test_recovers_from_wrong_json_type(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("[1, 2, 3]")
    manager = SettingsManager(path)
    assert manager.load() == Settings()
    assert manager.warnings


def test_invalid_fields_fall_back_individually(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"sensitivity": 99, "key_name": "h", "cooldown_ms": "abc",
                                "focus_mode": "nope", "camera_index": True, "mystery": 1}))
    manager = SettingsManager(path)
    settings = manager.load()
    assert settings.sensitivity == 1.0
    assert settings.cooldown_ms == Settings().cooldown_ms
    assert settings.focus_mode == "require_game"
    assert settings.camera_index == 0
    assert len(manager.warnings) >= 4


@pytest.mark.parametrize("value", [0.29, 3.01, -1, "x", None, float("nan"), float("inf"), True])
def test_sensitivity_rejects_invalid_values(value):
    with pytest.raises(ValueError):
        sanitize_value("sensitivity", value)


@pytest.mark.parametrize("value", [0.3, 1.0, 2.5, 3.0, "1.2"])
def test_sensitivity_accepts_valid_values(value):
    assert 0.3 <= sanitize_value("sensitivity", value) <= 3.0


def test_return_angle_must_be_below_activation():
    settings, warnings = Settings.from_dict({"activation_angle": 10, "return_angle": 15})
    assert settings.return_angle < settings.activation_angle
    assert warnings
    assert Settings(activation_angle=10, return_angle=15).validate_cross()


def test_duplicate_hotkeys_are_reported():
    s = Settings(hotkey_recalibrate="<ctrl>+<alt>+r", hotkey_toggle_pause="<ctrl>+<alt>+r")
    assert any("atalhos" in e.lower() for e in s.validate_cross())


def test_save_and_reload_roundtrip(tmp_path):
    manager = SettingsManager(tmp_path / "s.json")
    original = Settings(key_name="k", sensitivity=2.0, game_process_names=["A.exe", "B.exe"])
    manager.save(original)
    assert manager.load() == original
    assert not list(tmp_path.glob(".settings-*.tmp"))  # sem temporários sobrando


def test_reset_restores_defaults(tmp_path):
    manager = SettingsManager(tmp_path / "s.json")
    manager.save(Settings(key_name="k"))
    assert manager.reset() == Settings()
    assert manager.load() == Settings()


def test_effective_thresholds_follow_sensitivity():
    s = Settings(sensitivity=2.0, activation_angle=12, return_angle=6)
    assert s.effective_activation == 6.0 and s.effective_return == 3.0


def test_copy_is_independent():
    a = Settings()
    b = a.copy()
    b.game_process_names.append("X.exe")
    assert a.game_process_names == ["Clone Hero.exe"]


def test_paths_use_data_dir_override(data_dir):
    assert paths.user_data_dir() == data_dir
    assert paths.config_path().parent == data_dir
    assert paths.log_dir().is_dir()
