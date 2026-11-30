"""Configurações da aplicação: modelo, validação e persistência em JSON.

A fonte de verdade dos valores padrão é a dataclass :class:`Settings`.
O arquivo ``defaults.json`` é uma cópia de referência (um teste garante que
os dois estão sincronizados).
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, Callable, Optional

from utils import validators as v
from utils.logger import get_logger

log = get_logger("settings")

FOCUS_MODES = ("ignore", "require_game", "pause_other")
KEY_METHODS = ("scancode", "virtual_key")
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


@dataclass
class Settings:
    """Todas as configurações persistidas do programa."""

    # --- Webcam -------------------------------------------------------
    camera_index: int = 0
    camera_width: int = 640
    camera_height: int = 480
    camera_fps: int = 30
    mirror_image: bool = True
    exposure_auto: bool = True
    exposure_value: float = -6.0
    show_preview: bool = True
    # --- Desempenho ---------------------------------------------------
    processing_width: int = 480
    max_processing_fps: int = 30
    # --- Detecção -----------------------------------------------------
    sensitivity: float = 1.0
    activation_angle: float = 12.0
    return_angle: float = 6.0
    min_hold_ms: int = 60
    cooldown_ms: int = 800
    smoothing: float = 0.5
    confirm_frames: int = 2
    rearm_frames: int = 3
    max_yaw_deviation: float = 20.0
    max_roll_deviation: float = 20.0
    max_scale_change: float = 0.30
    min_ratio_delta: float = 0.01
    max_jump_deg: float = 25.0
    max_gesture_onset_ms: int = 1200
    no_face_grace_ms: int = 250
    invert_pitch: bool = False
    # --- Calibração ---------------------------------------------------
    calibration_seconds: float = 2.0
    calibration_frames: int = 30
    calibration_max_std: float = 3.0
    # --- Input --------------------------------------------------------
    key_name: str = "h"
    key_method: str = "scancode"
    key_hold_ms: int = 40
    test_delay_seconds: float = 3.0
    # --- Foco / jogo --------------------------------------------------
    focus_mode: str = "require_game"
    game_process_names: list[str] = field(default_factory=lambda: ["Clone Hero.exe"])
    game_window_title: str = "Clone Hero"
    # --- Atalhos globais ---------------------------------------------
    enable_hotkeys: bool = True
    hotkey_recalibrate: str = "<ctrl>+<alt>+r"
    hotkey_toggle_pause: str = "<ctrl>+<alt>+p"
    hotkey_emergency_stop: str = "<ctrl>+<alt>+s"
    # --- Interface ----------------------------------------------------
    minimize_to_tray: bool = True
    start_with_windows: bool = False
    show_notifications: bool = True
    auto_start_monitoring: bool = False
    log_level: str = "INFO"

    def to_dict(self) -> dict[str, Any]:
        """Converte para dicionário serializável em JSON."""
        return asdict(self)

    def copy(self) -> "Settings":
        """Cópia independente (listas incluídas)."""
        return Settings.from_dict(self.to_dict())[0]

    @property
    def effective_activation(self) -> float:
        """Ângulo de ativação já ajustado pela sensibilidade."""
        return self.activation_angle / self.sensitivity

    @property
    def effective_return(self) -> float:
        """Ângulo de retorno (histerese) ajustado pela sensibilidade."""
        return self.return_angle / self.sensitivity

    @classmethod
    def from_dict(cls, data: Any) -> tuple["Settings", list[str]]:
        """Cria :class:`Settings` a partir de um dicionário possivelmente inválido.

        Valores ausentes ou inválidos voltam ao padrão.

        Returns:
            Tupla ``(settings, avisos)`` com mensagens sobre valores corrigidos.
        """
        warnings: list[str] = []
        defaults = cls()
        if not isinstance(data, dict):
            return defaults, ["O conteúdo das configurações não é um objeto JSON; usando padrão."]
        values: dict[str, Any] = {}
        known = {f.name for f in fields(cls)}
        for name in known:
            default_value = getattr(defaults, name)
            if name not in data:
                values[name] = default_value
                continue
            try:
                values[name] = sanitize_value(name, data[name])
            except ValueError as exc:
                warnings.append(f"'{name}' inválido ({exc}); usando {default_value!r}.")
                values[name] = default_value
        for name in data:
            if name not in known:
                warnings.append(f"Chave desconhecida ignorada: '{name}'.")
        settings = cls(**values)
        warnings.extend(settings._fix_cross_constraints())
        return settings, warnings

    def _fix_cross_constraints(self) -> list[str]:
        """Garante relações entre campos (histerese e dimensões)."""
        notes: list[str] = []
        if self.return_angle >= self.activation_angle:
            self.return_angle = round(self.activation_angle * 0.5, 2)
            notes.append("O ângulo de retorno deve ser menor que o de ativação; ajustado.")
        return notes

    def validate_cross(self) -> list[str]:
        """Retorna erros de consistência (sem corrigir), para a tela de configurações."""
        errors: list[str] = []
        if self.return_angle >= self.activation_angle:
            errors.append("O ângulo de retorno deve ser menor que o ângulo de ativação.")
        hotkeys = [self.hotkey_recalibrate, self.hotkey_toggle_pause, self.hotkey_emergency_stop]
        if len(set(hotkeys)) != len(hotkeys):
            errors.append("Os atalhos globais precisam ser diferentes entre si.")
        return errors


# Regras por campo: nome -> função que valida/normaliza ou levanta ValueError.
_RULES: dict[str, Callable[[Any], Any]] = {
    "camera_index": lambda x: v.validate_number(x, 0, 10, integer=True),
    "camera_width": lambda x: v.validate_number(x, 160, 3840, integer=True),
    "camera_height": lambda x: v.validate_number(x, 120, 2160, integer=True),
    "camera_fps": lambda x: v.validate_number(x, 5, 120, integer=True),
    "mirror_image": v.validate_bool,
    "exposure_auto": v.validate_bool,
    "exposure_value": lambda x: v.validate_number(x, -13, 0),
    "show_preview": v.validate_bool,
    "processing_width": lambda x: v.validate_number(x, 160, 1280, integer=True),
    "max_processing_fps": lambda x: v.validate_number(x, 5, 120, integer=True),
    "sensitivity": lambda x: v.validate_number(x, 0.3, 3.0),
    "activation_angle": lambda x: v.validate_number(x, 5, 40),
    "return_angle": lambda x: v.validate_number(x, 2, 30),
    "min_hold_ms": lambda x: v.validate_number(x, 0, 500, integer=True),
    "cooldown_ms": lambda x: v.validate_number(x, 100, 5000, integer=True),
    "smoothing": lambda x: v.validate_number(x, 0.0, 0.9),
    "confirm_frames": lambda x: v.validate_number(x, 1, 10, integer=True),
    "rearm_frames": lambda x: v.validate_number(x, 1, 30, integer=True),
    "max_yaw_deviation": lambda x: v.validate_number(x, 5, 90),
    "max_roll_deviation": lambda x: v.validate_number(x, 5, 90),
    "max_scale_change": lambda x: v.validate_number(x, 0.05, 1.0),
    "min_ratio_delta": lambda x: v.validate_number(x, 0.0, 0.2),
    "max_jump_deg": lambda x: v.validate_number(x, 5, 90),
    "max_gesture_onset_ms": lambda x: v.validate_number(x, 200, 5000, integer=True),
    "no_face_grace_ms": lambda x: v.validate_number(x, 0, 2000, integer=True),
    "invert_pitch": v.validate_bool,
    "calibration_seconds": lambda x: v.validate_number(x, 0.5, 10),
    "calibration_frames": lambda x: v.validate_number(x, 10, 300, integer=True),
    "calibration_max_std": lambda x: v.validate_number(x, 0.5, 15),
    "key_name": v.validate_key_name,
    "key_method": lambda x: v.validate_choice(x, KEY_METHODS),
    "key_hold_ms": lambda x: v.validate_number(x, 5, 200, integer=True),
    "test_delay_seconds": lambda x: v.validate_number(x, 0, 15),
    "focus_mode": lambda x: v.validate_choice(x, FOCUS_MODES),
    "game_process_names": lambda x: v.validate_str_list(x, min_items=1),
    "game_window_title": lambda x: _non_empty_str(x),
    "enable_hotkeys": v.validate_bool,
    "hotkey_recalibrate": v.validate_hotkey,
    "hotkey_toggle_pause": v.validate_hotkey,
    "hotkey_emergency_stop": v.validate_hotkey,
    "minimize_to_tray": v.validate_bool,
    "start_with_windows": v.validate_bool,
    "show_notifications": v.validate_bool,
    "auto_start_monitoring": v.validate_bool,
    "log_level": lambda x: v.validate_choice(x, LOG_LEVELS),
}


def _non_empty_str(value: Any) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    raise ValueError("texto vazio")


def sanitize_value(name: str, value: Any) -> Any:
    """Valida e normaliza o valor de um campo.

    Raises:
        ValueError: se o valor for inválido ou o campo for desconhecido.
    """
    rule = _RULES.get(name)
    if rule is None:
        raise ValueError(f"campo desconhecido: {name}")
    return rule(value)


class SettingsManager:
    """Carrega, salva e restaura configurações em um arquivo JSON."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.warnings: list[str] = []

    def load(self) -> Settings:
        """Carrega as configurações; nunca levanta por JSON inválido.

        * Arquivo inexistente: cria com os padrões.
        * JSON corrompido: move o arquivo para ``*.corrupt-<timestamp>`` e usa padrões.
        * Valores inválidos: substitui apenas os campos problemáticos.
        """
        self.warnings = []
        if not self.path.exists():
            log.info("Arquivo de configuração inexistente; criando padrão em %s", self.path)
            settings = Settings()
            self._try_save(settings)
            return settings
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
            log.error("Configuração ilegível (%s). Restaurando padrão.", exc)
            self._quarantine_corrupt_file()
            self.warnings.append("O arquivo de configuração estava corrompido e foi restaurado.")
            settings = Settings()
            self._try_save(settings)
            return settings
        settings, warnings = Settings.from_dict(raw)
        self.warnings = warnings
        for message in warnings:
            log.warning("Configuração: %s", message)
        return settings

    def save(self, settings: Settings, previous: Optional[Settings] = None) -> None:
        """Salva de forma atômica (arquivo temporário + ``os.replace``).

        Raises:
            OSError: se não for possível gravar.
        """
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(settings.to_dict(), indent=2, ensure_ascii=False)
        fd, tmp_name = tempfile.mkstemp(dir=self.path.parent, prefix=".settings-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(data)
            os.replace(tmp_name, self.path)
        except OSError:
            Path(tmp_name).unlink(missing_ok=True)
            raise
        if previous is not None:
            for key, new_value in settings.to_dict().items():
                old_value = getattr(previous, key)
                if old_value != new_value:
                    log.info("Configuração alterada: %s: %r -> %r", key, old_value, new_value)

    def reset(self) -> Settings:
        """Restaura e salva os valores padrão."""
        settings = Settings()
        self._try_save(settings)
        log.info("Configurações restauradas para o padrão")
        return settings

    def _try_save(self, settings: Settings) -> None:
        try:
            self.save(settings)
        except OSError:
            log.error("Não foi possível gravar %s", self.path, exc_info=True)

    def _quarantine_corrupt_file(self) -> None:
        target = self.path.with_name(f"{self.path.name}.corrupt-{int(time.time())}")
        try:
            os.replace(self.path, target)
        except OSError:
            log.error("Não foi possível mover o arquivo corrompido", exc_info=True)
