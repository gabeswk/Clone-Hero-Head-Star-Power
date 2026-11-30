"""Utilitários de teste: rosto sintético e poses simuladas."""

from __future__ import annotations

import math

import numpy as np

from core.gesture_detector import Baseline, GestureConfig
from core.head_pose import (CHIN, EYE_OUTER_A, EYE_OUTER_B, FOREHEAD, MIN_LANDMARKS, NOSE_TIP,
                            HeadPose)

# Modelo 3D simples (mm). x → direita, y → baixo, z → longe da câmera.
_MODEL = {
    NOSE_TIP: (0.0, 0.0, -30.0),
    FOREHEAD: (0.0, -85.0, -8.0),
    CHIN: (0.0, 70.0, -12.0),
    EYE_OUTER_A: (-45.0, -35.0, 0.0),
    EYE_OUTER_B: (45.0, -35.0, 0.0),
}


def make_face_points(pitch: float = 0.0, yaw: float = 0.0, roll: float = 0.0,
                     scale: float = 1.0, center=(320.0, 240.0, 0.0)) -> np.ndarray:
    """Gera landmarks sintéticos para um rosto girado (pitch positivo = cabeça abaixada)."""
    points = np.zeros((MIN_LANDMARKS, 3))
    p, y, r = (math.radians(a) for a in (pitch, yaw, roll))
    for index, (x0, y0, z0) in _MODEL.items():
        # pitch: rotação em torno de x
        y1 = y0 * math.cos(p) - z0 * math.sin(p)
        z1 = y0 * math.sin(p) + z0 * math.cos(p)
        x1 = x0
        # yaw: rotação em torno de y
        x2 = x1 * math.cos(y) + z1 * math.sin(y)
        z2 = -x1 * math.sin(y) + z1 * math.cos(y)
        y2 = y1
        # roll: rotação em torno de z
        x3 = x2 * math.cos(r) - y2 * math.sin(r)
        y3 = x2 * math.sin(r) + y2 * math.cos(r)
        points[index] = (center[0] + scale * x3, center[1] + scale * y3, center[2] + scale * z2)
    return points


BASE_PITCH = -2.0
BASE_RATIO = 0.333
BASE_SCALE = 100.0
RATIO_PER_DEGREE = 0.0043  # relação aproximada medida no modelo sintético


def make_baseline() -> Baseline:
    """Baseline neutra usada pelos testes do detector."""
    return Baseline(pitch=BASE_PITCH, yaw=0.0, roll=0.0, nose_ratio=BASE_RATIO,
                    scale=BASE_SCALE, samples=30)


def make_pose(delta: float = 0.0, t: float = 0.0, yaw: float = 0.0, roll: float = 0.0,
              scale_change: float = 0.0, ratio_follows: bool = True) -> HeadPose:
    """Pose com ``delta`` graus de abaixamento em relação à baseline de teste."""
    ratio = BASE_RATIO + (RATIO_PER_DEGREE * delta if ratio_follows else 0.0)
    return HeadPose(pitch=BASE_PITCH + delta, yaw=yaw, roll=roll, nose_ratio=ratio,
                    scale=BASE_SCALE * (1.0 + scale_change), timestamp=t)


def make_config(**overrides) -> GestureConfig:
    """Configuração determinística: sem suavização, confirmação em 2 frames."""
    values = dict(activation=12.0, release=6.0, min_hold_s=0.03, confirm_frames=2,
                  smoothing=0.0, max_yaw=20.0, max_roll=20.0, max_scale_change=0.3,
                  min_ratio_delta=0.01, max_jump_deg=60.0, max_onset_s=1.2)
    values.update(overrides)
    return GestureConfig(**values)


FRAME_DT = 1.0 / 30.0
