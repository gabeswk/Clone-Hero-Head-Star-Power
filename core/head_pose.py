"""Estimativa de orientação da cabeça a partir de landmarks 3D do MediaPipe.

Convenção dos landmarks (MediaPipe Face Landmarker):

* ``x`` cresce para a direita da imagem e ``y`` cresce para baixo;
* ``z`` é a profundidade relativa: **valores menores = mais perto da câmera**,
  em escala aproximadamente igual à de ``x``.

Os pontos recebidos por este módulo já devem estar em unidades de pixel
(``x*largura``, ``y*altura``, ``z*largura``) para que os três eixos tenham a
mesma escala.

Métricas produzidas (todas relativas a uma baseline calibrada depois):

``pitch``
    Inclinação do eixo testa→queixo em relação ao plano da imagem, em graus.
    **Aumenta quando a cabeça abaixa** (o queixo se afasta da câmera e a testa se
    aproxima). Usa ``hypot(dx, dy)`` no denominador, portanto não é afetada por
    roll nem por distância.
``yaw`` / ``roll``
    Giro lateral e inclinação lateral, a partir do vetor entre os cantos
    externos dos olhos. Servem para *bloquear* gestos laterais.
``nose_ratio``
    Posição do nariz ao longo da linha olhos→queixo (fração adimensional,
    somente 2D). É uma medida independente do pitch 3D, usada para
    confirmação cruzada: quando a cabeça abaixa, o nariz "desce" em direção ao queixo.
``scale``
    Distância 3D entre os cantos externos dos olhos; muda quando o corpo se
    aproxima/afasta da câmera.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

import numpy as np

# Índices do modelo de 468 landmarks.
NOSE_TIP = 1
FOREHEAD = 10
CHIN = 152
EYE_OUTER_A = 33
EYE_OUTER_B = 263
MIN_LANDMARKS = 468
_EPS = 1e-6


@dataclass(frozen=True)
class HeadPose:
    """Medidas de orientação da cabeça em um frame."""

    pitch: float
    yaw: float
    roll: float
    nose_ratio: float
    scale: float
    timestamp: float


def estimate_head_pose(points: np.ndarray, timestamp: float) -> Optional[HeadPose]:
    """Calcula :class:`HeadPose` a partir de landmarks ``(N, 3)`` em pixels.

    Returns:
        ``None`` se os pontos forem insuficientes ou geometricamente degenerados.
    """
    pts = np.asarray(points, dtype=np.float64)
    if pts.ndim != 2 or pts.shape[1] != 3 or pts.shape[0] <= max(
            NOSE_TIP, FOREHEAD, CHIN, EYE_OUTER_A, EYE_OUTER_B):
        return None
    if not np.all(np.isfinite(pts[[NOSE_TIP, FOREHEAD, CHIN, EYE_OUTER_A, EYE_OUTER_B]])):
        return None

    forehead, chin = pts[FOREHEAD], pts[CHIN]
    eye_a, eye_b = pts[EYE_OUTER_A], pts[EYE_OUTER_B]
    nose = pts[NOSE_TIP]

    # --- Pitch: eixo vertical do rosto ---------------------------------
    vertical = chin - forehead
    horizontal_extent = math.hypot(vertical[0], vertical[1])
    if horizontal_extent < _EPS:
        return None
    pitch = math.degrees(math.atan2(vertical[2], horizontal_extent))

    # --- Yaw / roll: eixo entre os olhos -------------------------------
    eyes = eye_b - eye_a
    if eyes[0] < 0:  # garante orientação consistente mesmo com imagem espelhada
        eyes = -eyes
    eye_distance = float(np.linalg.norm(eyes))
    planar = math.hypot(eyes[0], eyes[1])
    if eye_distance < _EPS or planar < _EPS:
        return None
    roll = math.degrees(math.atan2(eyes[1], eyes[0]))
    yaw = math.degrees(math.atan2(eyes[2], planar))

    # --- Razão do nariz na linha olhos→queixo (2D) ---------------------
    eye_mid = (eye_a[:2] + eye_b[:2]) / 2.0
    axis = chin[:2] - eye_mid
    axis_len_sq = float(np.dot(axis, axis))
    if axis_len_sq < _EPS:
        return None
    nose_ratio = float(np.dot(nose[:2] - eye_mid, axis) / axis_len_sq)

    return HeadPose(pitch=pitch, yaw=yaw, roll=roll, nose_ratio=nose_ratio,
                    scale=eye_distance, timestamp=timestamp)
