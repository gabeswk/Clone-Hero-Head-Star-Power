"""Testes da máquina de estados e do conjunto detector + máquina."""

import pytest

from core.gesture_detector import GestureDetector, GestureResult
from core.state_machine import State, StateMachine, StateMachineConfig, StepOutcome
from helpers import FRAME_DT, make_baseline, make_config, make_pose

CONFIG = StateMachineConfig(cooldown_s=0.8, rearm_frames=3, no_face_grace_s=0.25)


def neutral() -> GestureResult:
    return GestureResult(valid=True, pitch_delta=0.0, below_release=True)


def down() -> GestureResult:
    return GestureResult(valid=True, pitch_delta=20.0, above_activation=True, confirmed=True)


def no_face() -> GestureResult:
    return GestureResult(valid=False)


def armed_machine() -> StateMachine:
    sm = StateMachine(CONFIG)
    sm.start()
    sm.calibration_complete()
    assert sm.state is State.ARMED
    return sm


# --- transições básicas ------------------------------------------------------
def test_initial_state_is_disabled():
    assert StateMachine(CONFIG).state is State.DISABLED


def test_start_calibrates_then_arms():
    sm = StateMachine(CONFIG)
    sm.start()
    assert sm.state is State.CALIBRATING
    sm.calibration_complete()
    assert sm.state is State.ARMED and sm.is_armed


def test_calibration_complete_is_ignored_outside_calibration():
    sm = StateMachine(CONFIG)
    sm.calibration_complete()
    assert sm.state is State.DISABLED


@pytest.mark.parametrize("setup", ["disabled", "calibrating", "paused"])
def test_never_fires_when_not_active(setup):
    sm = StateMachine(CONFIG)
    if setup in ("calibrating", "paused"):
        sm.start()
    if setup == "paused":
        sm.calibration_complete()
        sm.pause()
    assert sm.update(down(), 1.0) is StepOutcome.NONE
    assert sm.fire_count == 0


# --- disparo e prevenção de duplicatas ----------------------------------------
def test_fires_once_when_confirmed():
    sm = armed_machine()
    assert sm.update(down(), 1.0) is StepOutcome.FIRED
    assert sm.state is State.TRIGGERED
    assert sm.fire_count == 1


def test_holding_head_down_does_not_fire_again():
    sm = armed_machine()
    outcomes = [sm.update(down(), 1.0 + i * FRAME_DT) for i in range(300)]
    assert outcomes.count(StepOutcome.FIRED) == 1
    assert sm.state is State.WAITING_FOR_NEUTRAL


def test_rearms_after_neutral_and_cooldown():
    sm = armed_machine()
    sm.update(down(), 1.0)
    now = 1.0
    for _ in range(10):  # cooldown ainda não passou (0.8 s)
        now += FRAME_DT
        sm.update(neutral(), now)
    assert sm.state is State.WAITING_FOR_NEUTRAL
    now = 2.0
    sm.update(neutral(), now)
    assert sm.state is State.ARMED
    assert sm.update(down(), now + FRAME_DT) is StepOutcome.FIRED
    assert sm.fire_count == 2


def test_cooldown_blocks_even_if_neutral_is_reached_quickly():
    sm = armed_machine()
    sm.update(down(), 1.0)
    for i in range(1, 6):
        sm.update(neutral(), 1.0 + i * FRAME_DT)
    assert sm.state is State.WAITING_FOR_NEUTRAL  # < 0.8 s desde o disparo


def test_hysteresis_requires_real_neutral_to_rearm():
    sm = armed_machine()
    sm.update(down(), 1.0)
    middle = GestureResult(valid=True, pitch_delta=9.0)  # entre retorno e ativação
    for i in range(1, 60):
        sm.update(middle, 3.0 + i * FRAME_DT)
    assert sm.state is State.WAITING_FOR_NEUTRAL


def test_neutral_streak_is_reset_by_non_neutral_frame():
    sm = armed_machine()
    sm.update(down(), 1.0)
    middle = GestureResult(valid=True, pitch_delta=9.0)
    sm.update(neutral(), 3.0)
    sm.update(neutral(), 3.1)
    sm.update(middle, 3.2)
    sm.update(neutral(), 3.3)
    assert sm.state is State.WAITING_FOR_NEUTRAL
    sm.update(neutral(), 3.4)
    sm.update(neutral(), 3.5)
    assert sm.state is State.ARMED


def test_cooldown_guard_in_armed_state():
    sm = StateMachine(StateMachineConfig(cooldown_s=5.0, rearm_frames=1, no_face_grace_s=0.1))
    sm.start()
    sm.calibration_complete()
    sm.update(down(), 1.0)
    sm._go(State.ARMED, "forçado no teste")
    assert sm.update(down(), 2.0) is StepOutcome.NONE  # dentro do cooldown


# --- rosto ------------------------------------------------------------------------
def test_no_face_never_fires_and_enters_no_face_after_grace():
    sm = armed_machine()
    assert sm.update(no_face(), 1.0) is StepOutcome.NONE
    assert sm.state is State.ARMED  # dentro da tolerância
    assert sm.update(no_face(), 1.3) is StepOutcome.NONE
    assert sm.state is State.NO_FACE
    assert sm.fire_count == 0


def test_face_returning_with_head_down_does_not_fire():
    sm = armed_machine()
    sm.update(no_face(), 1.0)
    sm.update(no_face(), 1.5)
    assert sm.state is State.NO_FACE
    for i in range(20):
        assert sm.update(down(), 2.0 + i * FRAME_DT) is StepOutcome.NONE
    assert sm.state is State.WAITING_FOR_NEUTRAL


def test_recovers_from_no_face_after_neutral():
    sm = armed_machine()
    sm.update(no_face(), 1.0)
    sm.update(no_face(), 1.5)
    for i in range(5):
        sm.update(neutral(), 2.0 + i * FRAME_DT)
    assert sm.state is State.ARMED


def test_brief_face_loss_within_grace_keeps_state():
    sm = armed_machine()
    sm.update(no_face(), 1.0)
    sm.update(neutral(), 1.1)
    assert sm.state is State.ARMED


# --- pausa, foco, desativação ---------------------------------------------------------
def test_pause_blocks_and_resume_requires_neutral():
    sm = armed_machine()
    sm.pause()
    assert sm.state is State.PAUSED
    assert sm.update(down(), 1.0) is StepOutcome.NONE
    sm.resume()
    assert sm.state is State.WAITING_FOR_NEUTRAL
    assert sm.update(down(), 2.0) is StepOutcome.NONE


def test_independent_pause_reasons():
    sm = armed_machine()
    sm.pause("user")
    sm.pause("focus")
    sm.resume("focus")
    assert sm.state is State.PAUSED  # usuário ainda pausou
    sm.resume("user")
    assert sm.state is State.WAITING_FOR_NEUTRAL


def test_pause_is_ignored_while_calibrating_or_disabled():
    sm = StateMachine(CONFIG)
    sm.pause()
    assert sm.state is State.DISABLED
    sm.start()
    sm.pause()
    assert sm.state is State.CALIBRATING


def test_suppressed_when_sending_is_not_allowed():
    sm = armed_machine()
    assert sm.update(down(), 1.0, can_fire=False) is StepOutcome.SUPPRESSED
    assert sm.state is State.WAITING_FOR_NEUTRAL
    assert sm.fire_count == 0 and sm.suppressed_count == 1


def test_disable_stops_everything():
    sm = armed_machine()
    sm.disable()
    assert sm.state is State.DISABLED
    assert sm.update(down(), 1.0) is StepOutcome.NONE


def test_recalibrate_behaviour():
    sm = StateMachine(CONFIG)
    assert sm.recalibrate() is False
    sm = armed_machine()
    assert sm.recalibrate() is True
    assert sm.state is State.CALIBRATING
    assert sm.update(down(), 1.0) is StepOutcome.NONE


def test_transitions_are_recorded_and_reported():
    seen = []
    sm = StateMachine(CONFIG, on_transition=lambda old, new, why: seen.append((old, new)))
    sm.start()
    sm.calibration_complete()
    sm.update(down(), 1.0)
    assert seen[:3] == [(State.DISABLED, State.CALIBRATING), (State.CALIBRATING, State.ARMED),
                        (State.ARMED, State.TRIGGERED)]
    assert len(sm.transitions) == 3


def test_failing_callback_does_not_break_machine():
    def boom(*_):
        raise RuntimeError("falha no callback")

    sm = StateMachine(CONFIG, on_transition=boom)
    sm.start()
    assert sm.state is State.CALIBRATING


# --- integração detector + máquina com poses simuladas ---------------------------------
class Simulation:
    def __init__(self):
        self.detector = GestureDetector(make_config())
        self.detector.set_baseline(make_baseline())
        self.sm = StateMachine(CONFIG)
        self.sm.start()
        self.sm.calibration_complete()
        self.t = 0.0
        self.fires = 0

    def step(self, delta=0.0, face=True, **kwargs):
        self.t += FRAME_DT
        pose = make_pose(delta, self.t, **kwargs) if face else None
        result = self.detector.update(pose, self.t)
        if self.sm.update(result, self.t) is StepOutcome.FIRED:
            self.fires += 1

    def play(self, deltas, **kwargs):
        for delta in deltas:
            self.step(delta, **kwargs)


def test_two_separate_nods_fire_exactly_twice():
    sim = Simulation()
    sim.play([0.0] * 30)
    sim.play([8.0, 16.0, 20.0] + [20.0] * 40)    # gesto 1, cabeça fica abaixada
    sim.play([10.0, 3.0] + [0.0] * 60)           # retorno ao neutro (> cooldown)
    sim.play([8.0, 16.0, 20.0] + [20.0] * 10)    # gesto 2
    assert sim.fires == 2


def test_resting_noise_never_fires():
    sim = Simulation()
    noise = [0, 1.5, -1, 2, -2, 3, 0.5] * 40
    sim.play(noise)
    assert sim.fires == 0


def test_lateral_head_movement_never_fires():
    sim = Simulation()
    sim.play([0.0] * 20)
    sim.play([6.0, 14.0, 18.0] * 10, yaw=40.0)
    assert sim.fires == 0


def test_body_lean_never_fires():
    sim = Simulation()
    sim.play([0.0] * 20)
    sim.play([6.0, 14.0, 18.0] * 10, scale_change=0.5)
    assert sim.fires == 0


def test_face_disappearing_while_head_is_down_never_fires():
    sim = Simulation()
    sim.play([0.0] * 10)
    for _ in range(30):
        sim.step(face=False)
    sim.play([20.0] * 30)  # volta já abaixado
    assert sim.fires == 0
