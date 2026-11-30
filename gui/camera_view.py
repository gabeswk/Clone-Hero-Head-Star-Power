"""Widget que exibe a prévia da webcam (frame BGR anotado pelo worker)."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Optional

import numpy as np

from gui.styles import COLORS


class CameraView(ttk.Frame):
    """Mostra frames BGR (``numpy``) em um ``tk.Label`` via Pillow."""

    def __init__(self, master: tk.Misc, width: int = 480, height: int = 360) -> None:
        super().__init__(master, style="Card.TFrame")
        self._width, self._height = width, height
        self._label = tk.Label(self, bg="#000000", fg=COLORS["muted"], width=1, height=1,
                               text="Prévia desligada", compound="center")
        self._label.pack(fill="both", expand=True)
        self._photo: Optional[object] = None
        self._last_id = -1

    def show_frame(self, frame_id: int, frame_bgr: np.ndarray) -> None:
        """Exibe o frame se for diferente do último exibido."""
        if frame_id == self._last_id:
            return
        from PIL import Image, ImageTk

        self._last_id = frame_id
        image = Image.fromarray(np.ascontiguousarray(frame_bgr[:, :, ::-1]))
        if image.width > self._width:
            ratio = self._width / image.width
            image = image.resize((self._width, int(image.height * ratio)))
        self._photo = ImageTk.PhotoImage(image)  # mantém referência para não ser coletado
        self._label.configure(image=self._photo, text="", width=image.width, height=image.height)

    def clear(self, message: str = "Prévia desligada") -> None:
        """Remove a imagem e mostra uma mensagem."""
        self._last_id = -1
        self._photo = None
        self._label.configure(image="", text=message, width=40, height=12)
