"""Teste de integração do worker com câmera e detector falsos (sem webcam/MediaPipe)."""

import time

import numpy as np

from config.settings import Settings
from core.face_detector import FaceLandmarks
from core.game_detector import GameDetector
from core.keyboard_controller import KeyboardController
from core.state_machine import State
from core.worker import MonitorWorker
from helpers import make_face_points


class FakeCamera:
    actual_size = (640, 480)
    error = None

    def __init__(self, params):
        self._id = 0

    def open(self):
        pass

    def start(self):
        pass

    def stop(self):
        pass

    def read_latest(self, after_id=0, timeout=0.2):
        time.sleep(0.01)
        self._id += 1
        from core.camera import CapturedFrame
        return CapturedFrame(np.zeros((48, 64, 3), dtype=np.uint8), self._id, time.monotonic())


class ScriptedDetector:
    """Devolve rostos cujo pitch depende do tempo decorrido (roteiro do teste)."""

    def __init__(self, script):
        self.script = script
        self.t0 = time.monotonic()
        self.face_present = True

    def detect(self, frame, timestamp_ms):
        if not self.face_present:
            return None
        pitch = self.script(time.monotonic() - self.t0)
        return FaceLandmarks(make_face_points(pitch=pitch), 64, 48)

    def close(self):
        pass


class Backend:
    def __init__(self):
        self.downs = 0
        self.ups = 0

    def press(self, key):
        self.downs += 1

    def release(self, key):
        self.ups += 1


def make_worker(script, **overrides):
    settings = Settings(calibration_seconds=0.5, calibration_frames=10, focus_mode="ignore",
                        max_processing_fps=120, cooldown_ms=300, smoothing=0.0,
                        show_preview=False, **overrides)
    backend = Backend()
    keyboard = KeyboardController(backend, "h", hold_ms=0)
    game = GameDetector(["Clone Hero.exe"], "Clone Hero", provider=lambda: None)
    detector = ScriptedDetector(script)
    worker = MonitorWorker(settings, keyboard, game, camera_factory=FakeCamera,
                           detector_factory=lambda: detector,
                           frame_preparer=lambda frame, width, mirror: frame)
    return worker, backend, detector


def wait_for(predicate, timeout=6.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def test_single_key_press_for_one_nod_even_if_head_stays_down():
    # neutro até 1.6 s, depois abaixa e permanece abaixado
    worker, backend, _ = make_worker(lambda t: 0.0 if t < 1.6 else 22.0)
    worker.start()
    try:
        worker.start_monitoring()
        assert wait_for(lambda: worker.snapshot.calibrated)
        assert wait_for(lambda: backend.downs >= 1)
        time.sleep(1.0)  # cabeça continua abaixada: não pode repetir
        assert backend.downs == 1
        assert backend.ups == 1
        assert worker.snapshot.key_count == 1
        assert worker.snapshot.state is State.WAITING_FOR_NEUTRAL
    finally:
        worker.shutdown()


def test_nothing_is_sent_while_disabled_or_calibrating():
    worker, backend, _ = make_worker(lambda t: 25.0)  # sempre "abaixado"
    worker.start()
    try:
        time.sleep(0.5)
        assert backend.downs == 0 and worker.snapshot.state is State.DISABLED
        worker.start_monitoring()
        time.sleep(1.0)
        assert backend.downs == 0  # calibrou com a cabeça abaixada: baseline = posição atual
    finally:
        worker.shutdown()


def test_no_face_never_sends_and_reports_state():
    worker, backend, detector = make_worker(lambda t: 0.0)
    worker.start()
    try:
        worker.start_monitoring()
        assert wait_for(lambda: worker.snapshot.state is State.ARMED)
        detector.face_present = False
        assert wait_for(lambda: worker.snapshot.state is State.NO_FACE)
        assert not worker.snapshot.face_detected
        assert backend.downs == 0
    finally:
        worker.shutdown()


def test_pause_and_disable_commands():
    worker, backend, _ = make_worker(lambda t: 0.0)
    worker.start()
    try:
        worker.start_monitoring()
        assert wait_for(lambda: worker.snapshot.state is State.ARMED)
        worker.pause()
        assert wait_for(lambda: worker.snapshot.state is State.PAUSED)
        worker.toggle_pause()
        assert wait_for(lambda: worker.snapshot.state in (State.WAITING_FOR_NEUTRAL, State.ARMED))
        worker.disable()
        assert wait_for(lambda: worker.snapshot.state is State.DISABLED)
    finally:
        worker.shutdown()
    assert not worker.is_alive()


def test_focus_policy_blocks_sending_when_game_not_focused():
    from core.game_detector import ForegroundInfo

    worker, backend, _ = make_worker(lambda t: 0.0 if t < 1.6 else 22.0)
    worker._settings.focus_mode = "require_game"
    worker._game = GameDetector(["Clone Hero.exe"], "Clone Hero",
                                provider=lambda: ForegroundInfo("notepad.exe", "x"),
                                cache_seconds=0.0)
    worker.start()
    try:
        worker.start_monitoring()
        assert wait_for(lambda: worker.snapshot.calibrated)
        time.sleep(2.2)
        assert backend.downs == 0
        assert worker.snapshot.focus_message
    finally:
        worker.shutdown()
