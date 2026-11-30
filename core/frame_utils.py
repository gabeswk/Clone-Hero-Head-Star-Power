"""Pré-processamento de frames (redimensionamento e espelhamento)."""

from __future__ import annotations

import numpy as np


def prepare_frame(frame: np.ndarray, target_width: int, mirror: bool) -> np.ndarray:
    """Redimensiona (mantendo proporção) para ``target_width`` e espelha se pedido.

    Reduzir a resolução é a otimização mais eficaz de CPU: a estimativa de pose
    não precisa de mais que ~480 px de largura.
    """
    import cv2

    height, width = frame.shape[:2]
    if width > target_width:
        scale = target_width / float(width)
        frame = cv2.resize(frame, (target_width, max(1, int(round(height * scale)))),
                           interpolation=cv2.INTER_AREA)
    if mirror:
        frame = cv2.flip(frame, 1)
    return frame
