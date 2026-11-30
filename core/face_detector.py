"""Detecção de landmarks faciais com MediaPipe Face Landmarker (Tasks API, CPU).

O modelo ``face_landmarker.task`` **não** é distribuído no pacote PyPI do
MediaPipe: precisa estar em ``models/`` (veja ``models/README.md`` e
``scripts/setup.bat``). O arquivo é lido para memória e passado por
``model_asset_buffer`` para evitar problemas do MediaPipe com caminhos
Windows contendo caracteres acentuados (ex.: ``C:\\Users\\João``).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np

from utils import paths
from utils.logger import get_logger

log = get_logger("face_detector")

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
             "face_landmarker/float16/1/face_landmarker.task")


class DetectorError(RuntimeError):
    """Falha ao inicializar ou executar o detector facial."""


class ModelNotFoundError(DetectorError):
    """O arquivo do modelo não foi encontrado."""


@dataclass(frozen=True)
class FaceLandmarks:
    """Landmarks de um rosto em unidades de pixel do frame processado.

    ``points`` tem formato ``(N, 3)``: ``x`` e ``y`` em pixels; ``z`` na mesma
    escala de ``x`` (menor = mais perto da câmera).
    """

    points: np.ndarray
    width: int
    height: int


class FaceDetector:
    """Encapsula o ``FaceLandmarker`` do MediaPipe em modo VIDEO (síncrono)."""

    def __init__(self, model_path: Optional[Path] = None) -> None:
        self._last_timestamp_ms = 0
        self._landmarker = None
        path = model_path or paths.find_model()
        if path is None or not Path(path).is_file():
            searched = "\n".join(f"  - {p}" for p in paths.model_search_paths())
            raise ModelNotFoundError(
                "Modelo 'face_landmarker.task' não encontrado. Execute scripts\\setup.bat "
                f"ou baixe-o de:\n  {MODEL_URL}\nLocais pesquisados:\n{searched}")
        try:
            import mediapipe as mp
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision
        except ImportError as exc:
            raise DetectorError("MediaPipe não está instalado. Execute: pip install -r requirements.txt") from exc

        self._mp = mp
        try:
            model_bytes = Path(path).read_bytes()
            options = vision.FaceLandmarkerOptions(
                base_options=mp_python.BaseOptions(
                    model_asset_buffer=model_bytes,
                    delegate=mp_python.BaseOptions.Delegate.CPU,
                ),
                running_mode=vision.RunningMode.VIDEO,
                num_faces=1,
                min_face_detection_confidence=0.5,
                min_face_presence_confidence=0.5,
                min_tracking_confidence=0.5,
                output_face_blendshapes=False,
                output_facial_transformation_matrixes=False,
            )
            self._landmarker = vision.FaceLandmarker.create_from_options(options)
        except Exception as exc:  # noqa: BLE001
            raise DetectorError(f"Falha ao carregar o modelo MediaPipe: {exc}") from exc
        log.info("FaceLandmarker carregado de %s (CPU)", path)

    def detect(self, frame_bgr: np.ndarray, timestamp_ms: int) -> Optional[FaceLandmarks]:
        """Detecta o rosto principal.

        Args:
            frame_bgr: imagem BGR (``uint8``), já redimensionada.
            timestamp_ms: tempo em ms; é forçado a ser estritamente crescente
                (exigência do modo VIDEO).

        Returns:
            Landmarks ou ``None`` se nenhum rosto foi encontrado.
        """
        import cv2

        if self._landmarker is None:
            raise DetectorError("Detector já foi fechado")
        timestamp_ms = max(int(timestamp_ms), self._last_timestamp_ms + 1)
        self._last_timestamp_ms = timestamp_ms

        height, width = frame_bgr.shape[:2]
        rgb = np.ascontiguousarray(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB))
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect_for_video(image, timestamp_ms)
        if not result.face_landmarks:
            return None
        landmarks = result.face_landmarks[0]
        points = np.fromiter(
            (value for lm in landmarks for value in (lm.x * width, lm.y * height, lm.z * width)),
            dtype=np.float64, count=len(landmarks) * 3,
        ).reshape(-1, 3)
        return FaceLandmarks(points=points, width=width, height=height)

    def close(self) -> None:
        """Libera os recursos do MediaPipe."""
        if self._landmarker is not None:
            try:
                self._landmarker.close()
            except Exception:  # noqa: BLE001
                log.warning("Erro ao fechar o FaceLandmarker", exc_info=True)
            self._landmarker = None
            log.info("FaceLandmarker liberado")
