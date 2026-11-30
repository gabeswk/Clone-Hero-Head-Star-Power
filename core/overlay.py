"""Desenho de informações sobre o frame de visualização (só quando a prévia está ligada)."""

from __future__ import annotations

from typing import Optional

import numpy as np

from core.head_pose import CHIN, EYE_OUTER_A, EYE_OUTER_B, FOREHEAD, NOSE_TIP

_STATE_COLORS = {  # BGR
    "ARMED": (80, 200, 80),
    "TRIGGERED": (0, 215, 255),
    "WAITING_FOR_NEUTRAL": (0, 165, 255),
    "CALIBRATING": (255, 200, 0),
    "NO_FACE": (60, 60, 230),
    "PAUSED": (180, 180, 180),
    "DISABLED": (120, 120, 120),
}


def draw_overlay(frame: np.ndarray, points: Optional[np.ndarray], state_name: str,
                 pitch_delta: Optional[float], activation: float, release: float,
                 calibration_progress: float, blocked_reason: Optional[str]) -> np.ndarray:
    """Desenha pontos-chave, eixo do rosto, estado e barra de pitch no frame (in-place)."""
    import cv2

    height, width = frame.shape[:2]
    color = _STATE_COLORS.get(state_name, (255, 255, 255))

    if points is not None and len(points) > max(CHIN, FOREHEAD, EYE_OUTER_B, NOSE_TIP):
        for index in (NOSE_TIP, FOREHEAD, CHIN, EYE_OUTER_A, EYE_OUTER_B):
            x, y = int(points[index][0]), int(points[index][1])
            cv2.circle(frame, (x, y), 3, (255, 255, 0), -1)
        top = tuple(int(c) for c in points[FOREHEAD][:2])
        bottom = tuple(int(c) for c in points[CHIN][:2])
        cv2.line(frame, top, bottom, color, 2)
        xs, ys = points[:, 0], points[:, 1]
        cv2.rectangle(frame, (int(xs.min()), int(ys.min())), (int(xs.max()), int(ys.max())), color, 1)

    cv2.putText(frame, state_name, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2, cv2.LINE_AA)
    if calibration_progress < 1.0 and state_name == "CALIBRATING":
        cv2.putText(frame, f"Calibrando {int(calibration_progress * 100)}%", (8, 42),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)
    if blocked_reason:
        cv2.putText(frame, f"bloqueado: {blocked_reason}", (8, 62),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (60, 60, 230), 1, cv2.LINE_AA)

    # Barra de pitch: 0 (neutro) à esquerda; marca de retorno (azul) e de ativação (vermelho).
    bar_x0, bar_x1, bar_y = 10, width - 10, height - 18
    span = max(activation * 1.5, 1.0)
    cv2.rectangle(frame, (bar_x0, bar_y - 6), (bar_x1, bar_y + 6), (40, 40, 40), -1)

    def to_x(value: float) -> int:
        return int(bar_x0 + (bar_x1 - bar_x0) * min(max(value, 0.0), span) / span)

    if pitch_delta is not None:
        cv2.rectangle(frame, (bar_x0, bar_y - 6), (to_x(pitch_delta), bar_y + 6), color, -1)
    cv2.line(frame, (to_x(release), bar_y - 9), (to_x(release), bar_y + 9), (255, 160, 0), 2)
    cv2.line(frame, (to_x(activation), bar_y - 9), (to_x(activation), bar_y + 9), (60, 60, 230), 2)
    cv2.putText(frame, "neutro", (bar_x0, bar_y - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.4,
                (200, 200, 200), 1, cv2.LINE_AA)
    return frame
