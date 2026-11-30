"""Worker de visão: captura → landmarks → pose → gesto → máquina de estados → tecla.

Modelo de threads
-----------------
* **Thread principal (Tkinter)**: só interface. Envia comandos ao worker por fila
  (métodos públicos) e *lê* o último :class:`StatusSnapshot` (troca atômica de
  referência) e o frame de prévia. Nunca faz processamento de imagem.
* **Thread ``camera-capture``** (em :mod:`core.camera`): lê a webcam e mantém só o último frame.
* **Thread ``vision-worker``** (esta classe): único dono da máquina de estados,
  do detector de gesto e do MediaPipe. Evita *locks* na lógica crítica.
* **Thread ``key-tap``** (curta, em :mod:`core.keyboard_controller`): pressiona e solta a tecla.
"""

from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

import numpy as np

from config.settings import Settings
from core.camera import CameraError, CameraParams, CameraReader
from core.face_detector import DetectorError, FaceDetector
from core.frame_utils import prepare_frame
from core.game_detector import FocusStatus, GameDetector
from core.gesture_detector import (Baseline, CalibrationState, Calibrator, GestureConfig,
                                   GestureDetector, GestureResult)
from core.head_pose import HeadPose, estimate_head_pose
from core.keyboard_controller import KeyboardController
from core.state_machine import State, StateMachine, StateMachineConfig, StepOutcome
from utils.logger import get_logger

log = get_logger("worker")

PREVIEW_FPS = 15
CAMERA_RETRY_SECONDS = 2.0
MAX_CONSECUTIVE_ERRORS = 5


@dataclass(frozen=True)
class StatusSnapshot:
    """Estado observável pela interface (imutável; troca atômica)."""

    state: State = State.DISABLED
    camera_ok: bool = False
    camera_message: str = "Webcam inativa"
    face_detected: bool = False
    calibrated: bool = False
    calibration_progress: float = 0.0
    calibration_message: str = ""
    armed: bool = False
    pitch_delta: Optional[float] = None
    yaw_delta: Optional[float] = None
    roll_delta: Optional[float] = None
    activation_threshold: float = 12.0
    release_threshold: float = 6.0
    gesture_active: bool = False
    blocked_reason: Optional[str] = None
    key_count: int = 0
    last_key_time: Optional[float] = None
    last_gesture_time: Optional[float] = None
    fps: float = 0.0
    latency_ms: Optional[float] = None
    focus_label: str = ""
    focus_message: Optional[str] = None
    fatal_error: Optional[str] = None
    sensitivity: float = 1.0
    baseline_pitch: Optional[float] = None


@dataclass(frozen=True)
class WorkerEvent:
    """Evento assíncrono para a interface (notificações, erros, tecla enviada...)."""

    kind: str
    message: str
    timestamp: float


class MonitorWorker(threading.Thread):
    """Thread que executa todo o pipeline de visão e decisão."""

    def __init__(self, settings: Settings, keyboard: KeyboardController,
                 game_detector: GameDetector, *,
                 camera_factory: Optional[Callable[[CameraParams], Any]] = None,
                 detector_factory: Optional[Callable[[], Any]] = None,
                 frame_preparer: Callable[[np.ndarray, int, bool], np.ndarray] = prepare_frame,
                 clock: Callable[[], float] = time.monotonic) -> None:
        super().__init__(name="vision-worker", daemon=True)
        self._settings = settings
        self._keyboard = keyboard
        self._game = game_detector
        self._camera_factory = camera_factory or (lambda params: CameraReader(params))
        self._detector_factory = detector_factory or (lambda: FaceDetector())
        self._prepare = frame_preparer
        self._clock = clock

        self._commands: "queue.Queue[tuple[str, Any]]" = queue.Queue()
        self.events: "queue.Queue[WorkerEvent]" = queue.Queue(maxsize=200)
        self._stop_event = threading.Event()

        self._sm = StateMachine(StateMachineConfig.from_settings(settings),
                                on_transition=self._on_transition)
        self._gesture = GestureDetector(GestureConfig.from_settings(settings))
        self._calibrator = self._new_calibrator()
        self._camera: Optional[Any] = None
        self._detector: Optional[Any] = None
        self._camera_retry_at = 0.0
        self._last_frame_id = 0

        self._camera_ok = False
        self._camera_message = "Webcam inativa"
        self._face_detected = False
        self._calibration_progress = 0.0
        self._calibration_message = ""
        self._last_result: Optional[GestureResult] = None
        self._baseline: Optional[Baseline] = None
        self._key_count = 0
        self._last_key_time: Optional[float] = None
        self._last_gesture_time: Optional[float] = None
        self._latency_ms: Optional[float] = None
        self._fps = 0.0
        self._last_frame_time: Optional[float] = None
        self._focus_label = ""
        self._focus_message: Optional[str] = None
        self._last_focus_status: Optional[FocusStatus] = None
        self._fatal_error: Optional[str] = None
        self._consecutive_errors = 0

        self._preview_enabled = settings.show_preview
        self._last_preview_time = 0.0
        self._preview: Optional[tuple[int, np.ndarray]] = None
        self._preview_counter = 0
        self._last_points: Optional[np.ndarray] = None

        self._snapshot = StatusSnapshot()
        self._keyboard.set_result_callback(self._on_key_result)

    # ------------------------------------------------------------------
    # API pública (thread-safe, chamada pela GUI/tray/atalhos)
    # ------------------------------------------------------------------
    @property
    def snapshot(self) -> StatusSnapshot:
        """Último estado publicado."""
        return self._snapshot

    def get_preview(self) -> Optional[tuple[int, np.ndarray]]:
        """Último frame anotado ``(id, imagem BGR)`` ou ``None``."""
        return self._preview

    def start_monitoring(self) -> None:
        """Inicia (ou retoma, se pausado) o monitoramento."""
        self._commands.put(("start", None))

    def pause(self) -> None:
        """Pausa o monitoramento (nenhuma tecla será enviada)."""
        self._commands.put(("pause", None))

    def resume(self) -> None:
        """Retoma após pausa do usuário."""
        self._commands.put(("resume", None))

    def toggle_pause(self) -> None:
        """Alterna pausa/retomada."""
        self._commands.put(("toggle_pause", None))

    def recalibrate(self) -> None:
        """Reinicia a calibração da posição neutra."""
        self._commands.put(("recalibrate", None))

    def disable(self) -> None:
        """Desativa o sistema e libera a webcam."""
        self._commands.put(("disable", None))

    def apply_settings(self, settings: Settings) -> None:
        """Aplica novas configurações em tempo de execução."""
        self._commands.put(("apply_settings", settings))

    def set_preview(self, enabled: bool) -> None:
        """Liga/desliga a geração do frame de prévia."""
        self._preview_enabled = bool(enabled)
        if not enabled:
            self._preview = None

    def shutdown(self, timeout: float = 3.0) -> None:
        """Encerra a thread com segurança e aguarda o término."""
        self._stop_event.set()
        if self.is_alive() and threading.current_thread() is not self:
            self.join(timeout)

    # ------------------------------------------------------------------
    # Laço principal
    # ------------------------------------------------------------------
    def run(self) -> None:
        log.info("Worker de visão iniciado")
        try:
            while not self._stop_event.is_set():
                loop_start = self._clock()
                try:
                    self._iteration()
                    self._consecutive_errors = 0
                except Exception as exc:  # noqa: BLE001 - nunca derrubar a thread
                    self._consecutive_errors += 1
                    log.exception("Erro no ciclo de processamento (%d)", self._consecutive_errors)
                    if self._consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                        self._set_fatal(f"Erros repetidos no processamento: {exc}")
                        self._consecutive_errors = 0
                period = 1.0 / max(1, self._settings.max_processing_fps)
                remaining = period - (self._clock() - loop_start)
                if remaining > 0:
                    self._stop_event.wait(remaining)
        finally:
            self._cleanup()
            log.info("Worker de visão encerrado")

    def _iteration(self) -> None:
        self._drain_commands()
        if self._sm.state is State.DISABLED:
            self._release_camera()
            self._publish()
            self._stop_event.wait(0.1)
            return
        if not self._ensure_resources():
            self._handle_pose(None, self._clock(), None)
            self._publish()
            self._stop_event.wait(0.1)
            return

        camera = self._camera
        assert camera is not None and self._detector is not None
        frame = camera.read_latest(self._last_frame_id, timeout=0.2)
        now = self._clock()
        if frame is None:
            if getattr(camera, "error", None):
                self._on_camera_lost(camera.error)
            else:
                self._handle_pose(None, now, None)  # frames parados: tratar como sem rosto
            self._publish()
            return

        self._last_frame_id = frame.frame_id
        self._update_fps(now)
        settings = self._settings
        small = self._prepare(frame.image, settings.processing_width, settings.mirror_image)
        landmarks = self._detector.detect(small, int(frame.timestamp * 1000))

        pose: Optional[HeadPose] = None
        self._last_points = None
        if landmarks is not None:
            pose = estimate_head_pose(landmarks.points, frame.timestamp)
            self._last_points = landmarks.points
        self._handle_pose(pose, now, frame.timestamp)
        self._maybe_update_preview(small, now)
        self._publish()

    # ------------------------------------------------------------------
    # Comandos
    # ------------------------------------------------------------------
    def _drain_commands(self) -> None:
        while True:
            try:
                name, payload = self._commands.get_nowait()
            except queue.Empty:
                return
            try:
                self._execute(name, payload)
            except Exception:  # noqa: BLE001
                log.exception("Erro ao executar o comando %s", name)

    def _execute(self, name: str, payload: Any) -> None:
        sm = self._sm
        if name == "start":
            if sm.state is State.DISABLED:
                self._fatal_error = None
                sm.start()
            elif sm.state is State.PAUSED:
                sm.resume("user")
        elif name == "pause":
            sm.pause("user")
        elif name == "resume":
            sm.resume("user")
        elif name == "toggle_pause":
            if sm.is_paused_by("user"):
                sm.resume("user")
            elif sm.state is not State.DISABLED:
                sm.pause("user")
        elif name == "recalibrate":
            if not sm.recalibrate():
                log.info("Recalibração ignorada: sistema desativado")
        elif name == "disable":
            sm.disable("desativado pelo usuário")
            self._keyboard.release_all()
        elif name == "apply_settings":
            self._apply_settings(payload)

    def _apply_settings(self, new: Settings) -> None:
        old = self._settings
        self._settings = new
        self._sm.set_config(StateMachineConfig.from_settings(new))
        self._gesture.set_config(GestureConfig.from_settings(new))
        self._game.configure(new.game_process_names, new.game_window_title)
        self._keyboard.configure(new.key_name, new.key_hold_ms, new.key_method)
        self._preview_enabled = new.show_preview
        camera_keys = ("camera_index", "camera_width", "camera_height", "camera_fps",
                       "exposure_auto", "exposure_value")
        if any(getattr(old, key) != getattr(new, key) for key in camera_keys):
            log.info("Parâmetros da câmera alterados; reabrindo")
            self._release_camera()
        if not new.show_preview:
            self._preview = None
        if new.focus_mode == "ignore" and self._sm.is_paused_by("focus"):
            self._sm.resume("focus")

    # ------------------------------------------------------------------
    # Recursos (webcam / detector)
    # ------------------------------------------------------------------
    def _ensure_resources(self) -> bool:
        if self._detector is None:
            try:
                self._detector = self._detector_factory()
            except DetectorError as exc:
                self._set_fatal(str(exc))
                return False
        if self._camera is None:
            now = self._clock()
            if now < self._camera_retry_at:
                return False
            s = self._settings
            params = CameraParams(s.camera_index, s.camera_width, s.camera_height, s.camera_fps,
                                  s.exposure_auto, s.exposure_value)
            camera = self._camera_factory(params)
            try:
                camera.open()
                camera.start()
            except CameraError as exc:
                self._camera_retry_at = now + CAMERA_RETRY_SECONDS
                self._set_camera_status(False, str(exc))
                return False
            self._camera = camera
            self._last_frame_id = 0
            self._set_camera_status(True, f"Webcam ativa ({camera.actual_size[0]}x{camera.actual_size[1]})")
        return True

    def _set_camera_status(self, ok: bool, message: str) -> None:
        changed = (ok != self._camera_ok) or (message != self._camera_message)
        self._camera_ok, self._camera_message = ok, message
        if changed:
            if ok:
                log.info(message)
                self._emit("camera_ok", message)
            else:
                log.error("Webcam: %s", message)
                self._emit("camera_error", message)

    def _on_camera_lost(self, reason: str) -> None:
        self._release_camera()
        self._camera_retry_at = self._clock() + CAMERA_RETRY_SECONDS
        self._set_camera_status(False, reason)

    def _release_camera(self) -> None:
        if self._camera is not None:
            try:
                self._camera.stop()
            except Exception:  # noqa: BLE001
                log.warning("Erro ao liberar a webcam", exc_info=True)
            self._camera = None
        if self._camera_ok:
            self._camera_ok = False
            self._camera_message = "Webcam inativa"
        self._face_detected = False

    def _cleanup(self) -> None:
        self._release_camera()
        if self._detector is not None:
            try:
                self._detector.close()
            except Exception:  # noqa: BLE001
                log.warning("Erro ao fechar o detector", exc_info=True)
            self._detector = None
        self._keyboard.release_all()
        self._publish()

    def _set_fatal(self, message: str) -> None:
        log.error("Erro fatal: %s", message)
        self._fatal_error = message
        self._sm.disable("erro fatal")
        self._emit("fatal", message)

    # ------------------------------------------------------------------
    # Lógica por frame
    # ------------------------------------------------------------------
    def _handle_pose(self, pose: Optional[HeadPose], now: float, capture_ts: Optional[float]) -> None:
        self._face_detected = pose is not None
        sm = self._sm

        if sm.state is State.CALIBRATING:
            status = self._calibrator.update(pose, now)
            self._calibration_progress = status.progress
            self._calibration_message = status.message
            self._last_result = None
            if status.state is CalibrationState.DONE and status.baseline is not None:
                b = status.baseline
                self._baseline = b
                self._gesture.set_baseline(b)
                log.info("Calibração: pitch=%.2f yaw=%.2f roll=%.2f razão=%.3f amostras=%d desvio=%.2f",
                         b.pitch, b.yaw, b.roll, b.nose_ratio, b.samples, b.pitch_std)
                sm.calibration_complete()
                self._emit("calibrated", "Calibração concluída")
            return

        can_fire = self._apply_focus_policy()
        result = self._gesture.update(pose, now)
        self._last_result = result
        outcome = sm.update(result, now, can_fire)
        if outcome is StepOutcome.FIRED:
            self._fire(result, capture_ts)
        elif outcome is StepOutcome.SUPPRESSED:
            log.warning("Gesto reconhecido, mas o envio foi bloqueado: %s", self._focus_message)
            self._emit("suppressed", self._focus_message or "Envio bloqueado")

    def _fire(self, result: GestureResult, capture_ts: Optional[float]) -> None:
        started = self._keyboard.tap()
        sent_at = time.monotonic()
        self._last_gesture_time = sent_at
        if capture_ts is not None:
            self._latency_ms = (sent_at - capture_ts) * 1000.0
        log.info("Gesto reconhecido: Δpitch=%.1f° Δyaw=%.1f° Δroll=%.1f° latência=%s ms",
                 result.pitch_delta, result.yaw_delta, result.roll_delta,
                 f"{self._latency_ms:.0f}" if self._latency_ms is not None else "?")
        if started:
            self._key_count += 1
            self._last_key_time = sent_at
            self._emit("key_sent", f"Tecla '{self._keyboard.key_name.upper()}' enviada")

    def _apply_focus_policy(self) -> bool:
        """Aplica a política de foco e retorna se o envio é permitido agora."""
        mode = self._settings.focus_mode
        sm = self._sm
        if mode == "ignore":
            self._focus_label, self._focus_message = "Ignorado (envia sempre)", None
            if sm.is_paused_by("focus"):
                sm.resume("focus")
            return True

        info = self._game.check()
        focused = info.status is FocusStatus.GAME_FOCUSED
        if info.status is FocusStatus.UNAVAILABLE:
            self._focus_label = "Indisponível"
            self._focus_message = (f"{info.message} O envio fica BLOQUEADO por segurança; "
                                   "mude o modo de foco para 'ignorar' se necessário.")
        elif focused:
            self._focus_label, self._focus_message = "Clone Hero em foco", None
        else:
            self._focus_label = "Outro aplicativo em foco"
            self._focus_message = "Clone Hero não está em foco; envio bloqueado."
        if info.status is not self._last_focus_status:
            log.info("Foco: %s (%s | %s)", self._focus_label, info.process_name, info.title)
            self._last_focus_status = info.status

        if mode == "pause_other":
            if not focused:
                sm.pause("focus")
            elif sm.is_paused_by("focus"):
                sm.resume("focus")
        return focused

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------
    def _new_calibrator(self) -> Calibrator:
        s = self._settings
        return Calibrator(s.calibration_frames, s.calibration_seconds, s.calibration_max_std)

    def _on_transition(self, old: State, new: State, reason: str) -> None:
        if new is State.CALIBRATING:
            self._calibrator = self._new_calibrator()
            self._calibrator.start(self._clock())
            self._gesture.set_baseline(None)
            self._baseline = None
            self._calibration_progress = 0.0
            self._calibration_message = "Mantenha a cabeça na posição neutra."
        if new is State.DISABLED:
            self._baseline = None
            self._last_result = None
            self._face_detected = False
        self._emit("state", f"{old.value} → {new.value}: {reason}")

    def _on_key_result(self, ok: bool, message: str) -> None:
        if not ok:
            self._emit("input_error", message)

    def _emit(self, kind: str, message: str) -> None:
        try:
            self.events.put_nowait(WorkerEvent(kind, message, time.monotonic()))
        except queue.Full:
            pass  # a GUI não está consumindo; descartar é melhor que bloquear

    def _update_fps(self, now: float) -> None:
        if self._last_frame_time is not None:
            dt = now - self._last_frame_time
            if dt > 0:
                self._fps = 0.9 * self._fps + 0.1 * (1.0 / dt) if self._fps else 1.0 / dt
        self._last_frame_time = now

    def _maybe_update_preview(self, small: np.ndarray, now: float) -> None:
        if not self._preview_enabled or (now - self._last_preview_time) < 1.0 / PREVIEW_FPS:
            return
        from core.overlay import draw_overlay

        self._last_preview_time = now
        r = self._last_result
        canvas = small.copy()
        draw_overlay(canvas, self._last_points, self._sm.state.value,
                     r.pitch_delta if r and r.valid else None,
                     self._settings.effective_activation, self._settings.effective_return,
                     self._calibration_progress, r.blocked_reason if r else None)
        self._preview_counter += 1
        self._preview = (self._preview_counter, canvas)

    def _publish(self) -> None:
        r = self._last_result
        s = self._settings
        sm = self._sm
        self._snapshot = StatusSnapshot(
            state=sm.state,
            camera_ok=self._camera_ok,
            camera_message=self._camera_message,
            face_detected=self._face_detected,
            calibrated=self._baseline is not None,
            calibration_progress=self._calibration_progress,
            calibration_message=self._calibration_message,
            armed=sm.is_armed,
            pitch_delta=r.pitch_delta if r and r.valid else None,
            yaw_delta=r.yaw_delta if r and r.valid else None,
            roll_delta=r.roll_delta if r and r.valid else None,
            activation_threshold=s.effective_activation,
            release_threshold=s.effective_return,
            gesture_active=bool(r and r.valid and r.above_activation),
            blocked_reason=r.blocked_reason if r else None,
            key_count=self._key_count,
            last_key_time=self._last_key_time,
            last_gesture_time=self._last_gesture_time,
            fps=self._fps,
            latency_ms=self._latency_ms,
            focus_label=self._focus_label,
            focus_message=self._focus_message,
            fatal_error=self._fatal_error,
            sensitivity=s.sensitivity,
            baseline_pitch=self._baseline.pitch if self._baseline else None,
        )
