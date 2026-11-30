"""Testes do controlador de teclado com backend simulado."""

import threading
import time

import pytest

from core.keyboard_controller import InputError, KeyboardController


class RecordingBackend:
    def __init__(self, fail_press=False, press_delay=0.0):
        self.events = []
        self.fail_press = fail_press
        self.press_delay = press_delay

    def press(self, key):
        if self.fail_press:
            raise InputError("falha simulada")
        self.events.append(("down", key.name))
        if self.press_delay:
            time.sleep(self.press_delay)

    def release(self, key):
        self.events.append(("up", key.name))


def test_tap_presses_then_releases_once():
    backend = RecordingBackend()
    controller = KeyboardController(backend, "h", hold_ms=0)
    assert controller.tap(blocking=True)
    assert backend.events == [("down", "h"), ("up", "h")]
    assert controller.taps_sent == 1


def test_key_is_configurable():
    backend = RecordingBackend()
    controller = KeyboardController(backend, "h", hold_ms=0)
    controller.configure("space", 0, "scancode")
    controller.tap(blocking=True)
    assert backend.events[0] == ("down", "space")


def test_invalid_key_is_rejected():
    with pytest.raises(ValueError):
        KeyboardController(RecordingBackend(), "nao-existe")


def test_overlapping_taps_are_refused():
    backend = RecordingBackend(press_delay=0.2)
    controller = KeyboardController(backend, "h", hold_ms=0)
    assert controller.tap() is True
    time.sleep(0.05)
    assert controller.tap() is False
    assert controller.wait_idle(2.0)
    assert [e[0] for e in backend.events] == ["down", "up"]


def test_failure_is_reported_and_lock_released():
    results = []
    backend = RecordingBackend(fail_press=True)
    controller = KeyboardController(backend, "h", hold_ms=0, on_result=lambda ok, msg: results.append(ok))
    controller.tap(blocking=True)
    assert results == [False]
    assert controller.taps_sent == 0
    backend.fail_press = False
    assert controller.tap(blocking=True)  # não ficou travado


def test_release_all_is_safe_when_idle():
    backend = RecordingBackend()
    controller = KeyboardController(backend, "h", hold_ms=0)
    controller.release_all()
    assert backend.events == []


def test_async_tap_result_callback():
    done = threading.Event()
    controller = KeyboardController(RecordingBackend(), "h", hold_ms=0,
                                    on_result=lambda ok, msg: done.set())
    controller.tap()
    assert done.wait(2.0)
