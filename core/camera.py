"""Captura de webcam em thread própria, sempre expondo apenas o frame mais recente.

Não há fila de frames: a thread de captura sobrescreve um único slot. O
consumidor (worker de visão) pega o frame mais novo e descarta os antigos, o
que mantém a latência mínima mesmo se o processamento for mais lento que a câmera.
"""

from __future__ import annotations

import sys
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

import numpy as np

from utils.logger import get_logger

log = get_logger("camera")

MAX_CONSECUTIVE_FAILURES = 30


class CameraError(RuntimeError):
    """Erro ao abrir ou ler a webcam."""


@dataclass(frozen=True)
class CameraParams:
    """Parâmetros de abertura da câmera."""

    index: int = 0
    width: int = 640
    height: int = 480
    fps: int = 30
    exposure_auto: bool = True
    exposure_value: float = -6.0


@dataclass(frozen=True)
class CapturedFrame:
    """Frame capturado com identificador sequencial e instante de captura."""

    image: np.ndarray
    frame_id: int
    timestamp: float


def _open_capture(index: int) -> Any:
    """Abre ``cv2.VideoCapture`` tentando DirectShow, depois MSMF, depois automático."""
    import cv2

    if sys.platform == "win32":
        backends = [("DirectShow", cv2.CAP_DSHOW), ("MSMF", cv2.CAP_MSMF), ("auto", cv2.CAP_ANY)]
    else:
        backends = [("auto", cv2.CAP_ANY)]
    for name, backend in backends:
        capture = cv2.VideoCapture(index, backend)
        if capture.isOpened():
            log.info("Webcam %d aberta com backend %s", index, name)
            return capture
        capture.release()
    raise CameraError(f"Não foi possível abrir a webcam {index}. "
                      "Verifique se ela está conectada e não está em uso por outro aplicativo.")


class CameraReader:
    """Lê a webcam continuamente e mantém só o último frame."""

    def __init__(self, params: CameraParams,
                 capture_factory: Optional[Callable[[int], Any]] = None) -> None:
        self.params = params
        self._capture_factory = capture_factory or _open_capture
        self._capture: Any = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._cond = threading.Condition()
        self._latest: Optional[CapturedFrame] = None
        self._frame_counter = 0
        self.error: Optional[str] = None
        self.actual_size: tuple[int, int] = (0, 0)

    # -- ciclo de vida ----------------------------------------------------
    def open(self) -> None:
        """Abre e configura a câmera.

        Raises:
            CameraError: se não abrir ou se não entregar um frame de teste.
        """
        capture = self._capture_factory(self.params.index)
        try:
            self._configure(capture)
            ok, frame = capture.read()
            if not ok or frame is None:
                raise CameraError("A webcam abriu, mas não entregou imagem.")
        except Exception:
            capture.release()
            raise
        self._capture = capture
        self.actual_size = (int(frame.shape[1]), int(frame.shape[0]))
        log.info("Webcam inicializada: %dx%d (solicitado %dx%d @ %d fps)",
                 self.actual_size[0], self.actual_size[1],
                 self.params.width, self.params.height, self.params.fps)

    def _configure(self, capture: Any) -> None:
        import cv2

        p = self.params
        capture.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, p.width)
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, p.height)
        capture.set(cv2.CAP_PROP_FPS, p.fps)
        capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        if p.exposure_auto:
            capture.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.75)
        else:
            capture.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)
            if not capture.set(cv2.CAP_PROP_EXPOSURE, p.exposure_value):
                log.warning("A câmera não aceitou o ajuste manual de exposição")

    def start(self) -> None:
        """Inicia a thread de captura (``open`` deve ter sido chamado)."""
        if self._capture is None:
            raise CameraError("Câmera não foi aberta")
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="camera-capture", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Para a thread e libera a câmera."""
        self._stop.set()
        with self._cond:
            self._cond.notify_all()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None
        if self._capture is not None:
            try:
                self._capture.release()
            except Exception:  # noqa: BLE001
                log.warning("Erro ao liberar a webcam", exc_info=True)
            self._capture = None
            log.info("Webcam liberada")

    # -- leitura ---------------------------------------------------------
    def _loop(self) -> None:
        failures = 0
        while not self._stop.is_set():
            try:
                ok, frame = self._capture.read()
            except Exception as exc:  # noqa: BLE001
                ok, frame = False, None
                log.error("Exceção ao ler a webcam: %s", exc)
            if not ok or frame is None:
                failures += 1
                if failures >= MAX_CONSECUTIVE_FAILURES:
                    self.error = "A webcam parou de enviar imagens (desconectada ou ocupada)."
                    log.error(self.error)
                    with self._cond:
                        self._cond.notify_all()
                    return
                time.sleep(0.01)
                continue
            failures = 0
            with self._cond:
                self._frame_counter += 1
                self._latest = CapturedFrame(frame, self._frame_counter, time.monotonic())
                self._cond.notify_all()

    def read_latest(self, after_id: int = 0, timeout: float = 0.2) -> Optional[CapturedFrame]:
        """Aguarda um frame mais novo que ``after_id`` e o retorna.

        Returns:
            O frame mais recente, ou ``None`` em caso de timeout/erro/parada.
        """
        deadline = time.monotonic() + timeout
        with self._cond:
            while not self._stop.is_set() and self.error is None:
                if self._latest is not None and self._latest.frame_id > after_id:
                    return self._latest
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                self._cond.wait(remaining)
        return None

    @property
    def is_running(self) -> bool:
        """``True`` enquanto a thread de captura está ativa."""
        return self._thread is not None and self._thread.is_alive()


def list_cameras(max_index: int = 5, skip: Optional[int] = None) -> list[int]:
    """Sonda os primeiros índices e retorna os que abrem (operação lenta; rode em thread)."""
    import cv2

    found: list[int] = []
    for index in range(max_index):
        if index == skip:
            found.append(index)
            continue
        backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
        capture = cv2.VideoCapture(index, backend)
        try:
            if capture.isOpened():
                found.append(index)
        finally:
            capture.release()
    return found
