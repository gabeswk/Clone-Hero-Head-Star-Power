"""Calibração e detecção do gesto "abaixar a cabeça".

Fluxo por frame (:meth:`GestureDetector.update`):

1. Calcula deltas em relação à baseline (pitch, yaw, roll, razão do nariz, escala).
2. Rejeita *outliers* (saltos impossíveis entre frames) e aplica suavização EMA.
3. Compara com limiares com **histerese**: ``activation`` (sobe) e ``release`` (desce).
4. Bloqueia o gesto quando houver giro lateral, inclinação, movimento do corpo,
   discordância entre pitch 3D e razão do nariz, ou início lento (drift de postura).
5. Só confirma após ``confirm_frames`` frames consecutivos **e** ``min_hold_s`` de permanência.

Um gesto "contaminado" (bloqueado em algum instante enquanto acima do limiar)
só volta a valer depois que a cabeça retornar ao neutro.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from config.settings import Settings
from core.head_pose import HeadPose
from utils.logger import get_logger

log = get_logger("gesture")


@dataclass(frozen=True)
class GestureConfig:
    """Parâmetros numéricos do detector (derivados de :class:`Settings`)."""

    activation: float = 12.0
    release: float = 6.0
    min_hold_s: float = 0.06
    confirm_frames: int = 2
    smoothing: float = 0.5
    max_yaw: float = 20.0
    max_roll: float = 20.0
    max_scale_change: float = 0.30
    min_ratio_delta: float = 0.01
    max_jump_deg: float = 25.0
    max_onset_s: float = 1.2
    invert_pitch: bool = False

    @classmethod
    def from_settings(cls, s: Settings) -> "GestureConfig":
        """Constrói a configuração aplicando a sensibilidade aos ângulos."""
        return cls(
            activation=s.effective_activation,
            release=s.effective_return,
            min_hold_s=s.min_hold_ms / 1000.0,
            confirm_frames=s.confirm_frames,
            smoothing=s.smoothing,
            max_yaw=s.max_yaw_deviation,
            max_roll=s.max_roll_deviation,
            max_scale_change=s.max_scale_change,
            min_ratio_delta=s.min_ratio_delta,
            max_jump_deg=s.max_jump_deg,
            max_onset_s=s.max_gesture_onset_ms / 1000.0,
            invert_pitch=s.invert_pitch,
        )


@dataclass(frozen=True)
class Baseline:
    """Pose neutra de referência."""

    pitch: float
    yaw: float
    roll: float
    nose_ratio: float
    scale: float
    samples: int = 0
    pitch_std: float = 0.0


@dataclass(frozen=True)
class GestureResult:
    """Resultado da análise de um frame."""

    valid: bool
    pitch_delta: float = 0.0
    yaw_delta: float = 0.0
    roll_delta: float = 0.0
    ratio_delta: float = 0.0
    scale_change: float = 0.0
    above_activation: bool = False
    below_release: bool = False
    confirmed: bool = False
    blocked_reason: Optional[str] = None
    outlier: bool = False


class CalibrationState(Enum):
    """Situação da calibração."""

    RUNNING = "running"
    DONE = "done"


@dataclass(frozen=True)
class CalibrationStatus:
    """Progresso da calibração."""

    state: CalibrationState
    progress: float
    message: str = ""
    baseline: Optional[Baseline] = None


class Calibrator:
    """Coleta poses neutras e calcula a baseline (mediana, robusta a outliers).

    A calibração termina quando **ambos** os mínimos são atingidos
    (quantidade de frames e duração). Se a cabeça se mover demais durante a
    coleta (desvio-padrão do pitch acima de ``max_std``), a coleta reinicia.
    """

    def __init__(self, min_frames: int, min_seconds: float, max_std: float) -> None:
        self.min_frames = max(1, int(min_frames))
        self.min_seconds = max(0.0, float(min_seconds))
        self.max_std = float(max_std)
        self._samples: list[HeadPose] = []
        self._started_at: Optional[float] = None
        self.restarts = 0

    def start(self, now: float) -> None:
        """Reinicia a coleta."""
        self._samples.clear()
        self._started_at = now
        self.restarts = 0

    def update(self, pose: Optional[HeadPose], now: float) -> CalibrationStatus:
        """Processa um frame (``None`` = sem rosto) e retorna o progresso."""
        if self._started_at is None:
            self._started_at = now
        if pose is None:
            return CalibrationStatus(CalibrationState.RUNNING, self._progress(now),
                                     "Rosto não detectado. Olhe para a câmera.")
        self._samples.append(pose)
        progress = self._progress(now)
        if len(self._samples) >= self.min_frames and (now - self._started_at) >= self.min_seconds:
            pitches = [p.pitch for p in self._samples]
            std = statistics.pstdev(pitches)
            if std > self.max_std:
                self.restarts += 1
                log.warning("Calibração instável (desvio %.2f° > %.2f°); reiniciando coleta",
                            std, self.max_std)
                self._samples.clear()
                self._started_at = now
                return CalibrationStatus(CalibrationState.RUNNING, 0.0,
                                         "Movimento detectado; mantenha a cabeça parada.")
            baseline = Baseline(
                pitch=statistics.median(pitches),
                yaw=statistics.median(p.yaw for p in self._samples),
                roll=statistics.median(p.roll for p in self._samples),
                nose_ratio=statistics.median(p.nose_ratio for p in self._samples),
                scale=statistics.median(p.scale for p in self._samples),
                samples=len(self._samples),
                pitch_std=std,
            )
            return CalibrationStatus(CalibrationState.DONE, 1.0, "Calibração concluída.", baseline)
        return CalibrationStatus(CalibrationState.RUNNING, progress,
                                 "Mantenha a cabeça na posição neutra.")

    def _progress(self, now: float) -> float:
        frames_part = min(1.0, len(self._samples) / self.min_frames)
        if self.min_seconds <= 0 or self._started_at is None:
            time_part = 1.0
        else:
            time_part = min(1.0, max(0.0, (now - self._started_at) / self.min_seconds))
        return min(frames_part, time_part)


class GestureDetector:
    """Detector do gesto de abaixar a cabeça (sem estado de máquina; só análise)."""

    OUTLIER_LIMIT = 3  # após N saltos consecutivos, o novo valor é aceito como real
    RATIO_REASON = "pitch não confirmado"

    def __init__(self, config: GestureConfig) -> None:
        self.config = config
        self.baseline: Optional[Baseline] = None
        self._reset_dynamic()

    # -- configuração ---------------------------------------------------
    def set_config(self, config: GestureConfig) -> None:
        """Troca os parâmetros sem perder a baseline."""
        self.config = config

    def set_baseline(self, baseline: Optional[Baseline]) -> None:
        """Define a pose neutra e zera o estado dinâmico."""
        self.baseline = baseline
        self._reset_dynamic()

    def reset(self) -> None:
        """Zera filtros e contadores (mantém a baseline)."""
        self._reset_dynamic()

    def _reset_dynamic(self) -> None:
        self._smooth: Optional[tuple[float, float, float, float, float]] = None
        self._outlier_run = 0
        self._qualifying_frames = 0
        self._hold_start: Optional[float] = None
        self._tainted = False
        self._last_neutral_time: Optional[float] = None

    # -- análise --------------------------------------------------------
    def update(self, pose: Optional[HeadPose], now: float) -> GestureResult:
        """Analisa um frame. ``pose=None`` indica ausência de rosto."""
        cfg = self.config
        if pose is None:
            self._reset_dynamic()
            return GestureResult(valid=False)
        if self.baseline is None:
            return GestureResult(valid=True)

        base = self.baseline
        sign = -1.0 if cfg.invert_pitch else 1.0
        raw = (
            sign * (pose.pitch - base.pitch),
            pose.yaw - base.yaw,
            pose.roll - base.roll,
            pose.nose_ratio - base.nose_ratio,
            (pose.scale / base.scale - 1.0) if base.scale > 0 else 0.0,
        )

        outlier = False
        if self._smooth is None:
            self._smooth = raw
            self._last_neutral_time = now
        elif abs(raw[0] - self._smooth[0]) > cfg.max_jump_deg and self._outlier_run < self.OUTLIER_LIMIT:
            self._outlier_run += 1
            outlier = True
        else:
            self._outlier_run = 0
            alpha = 1.0 - cfg.smoothing
            self._smooth = tuple(alpha * r + (1.0 - alpha) * s  # type: ignore[assignment]
                                 for r, s in zip(raw, self._smooth))

        pitch_d, yaw_d, roll_d, ratio_d, scale_d = self._smooth
        above = pitch_d >= cfg.activation
        below = pitch_d <= cfg.release

        if below:
            self._last_neutral_time = now
            self._tainted = False

        blocked: Optional[str] = None
        if above:
            blocked = self._block_reason(yaw_d, roll_d, ratio_d, scale_d, now)
            # Falha só na confirmação cruzada do nariz não "contamina": pode ser ruído de um frame.
            if blocked is not None and blocked != self.RATIO_REASON:
                self._tainted = True
        if self._tainted and blocked is None and above:
            blocked = "contaminado"

        qualifying = above and blocked is None and not outlier
        if qualifying:
            if self._hold_start is None:
                self._hold_start = now
            self._qualifying_frames += 1
        elif not above:
            self._hold_start = None
            self._qualifying_frames = 0
        # acima do limiar mas bloqueado: zera a contagem
        if above and blocked is not None:
            self._hold_start = None
            self._qualifying_frames = 0

        confirmed = (
            qualifying
            and self._qualifying_frames >= cfg.confirm_frames
            and self._hold_start is not None
            and (now - self._hold_start) >= cfg.min_hold_s
        )
        return GestureResult(
            valid=True, pitch_delta=pitch_d, yaw_delta=yaw_d, roll_delta=roll_d,
            ratio_delta=ratio_d, scale_change=scale_d, above_activation=above,
            below_release=below, confirmed=confirmed, blocked_reason=blocked, outlier=outlier,
        )

    def _block_reason(self, yaw_d: float, roll_d: float, ratio_d: float,
                      scale_d: float, now: float) -> Optional[str]:
        cfg = self.config
        if abs(yaw_d) > cfg.max_yaw:
            return "giro lateral"
        if abs(roll_d) > cfg.max_roll:
            return "inclinação lateral"
        if abs(scale_d) > cfg.max_scale_change:
            return "movimento do corpo"
        if ratio_d < cfg.min_ratio_delta:
            return self.RATIO_REASON
        if self._last_neutral_time is not None and (now - self._last_neutral_time) > cfg.max_onset_s:
            return "início lento"
        return None
