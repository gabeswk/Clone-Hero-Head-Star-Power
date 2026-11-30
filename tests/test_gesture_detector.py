"""Testes do detector de gesto e do calibrador."""

import pytest

from config.settings import Settings
from core.gesture_detector import (CalibrationState, Calibrator, GestureConfig, GestureDetector)
from helpers import FRAME_DT, make_baseline, make_config, make_pose


def run(detector, deltas, start=0.0, **pose_kwargs):
    """Alimenta o detector com uma sequência de deltas e devolve os resultados."""
    results = []
    for i, delta in enumerate(deltas):
        results.append(detector.update(make_pose(delta, start + i * FRAME_DT, **pose_kwargs),
                                       start + i * FRAME_DT))
    return results


def new_detector(**overrides):
    detector = GestureDetector(make_config(**overrides))
    detector.set_baseline(make_baseline())
    return detector


# --- limiares -----------------------------------------------------------
def test_movement_below_threshold_never_confirms():
    results = run(new_detector(), [8.0] * 40)
    assert not any(r.confirmed for r in results)
    assert not any(r.above_activation for r in results)


def test_movement_above_threshold_confirms():
    results = run(new_detector(), [0.0] * 10 + [20.0] * 10)
    assert any(r.confirmed for r in results)
    assert not any(r.confirmed for r in results[:10])


def test_confirm_frames_are_required():
    results = run(new_detector(confirm_frames=4, min_hold_s=0.0), [0.0] * 5 + [20.0] * 6)
    confirmed_at = [i for i, r in enumerate(results) if r.confirmed]
    assert confirmed_at[0] == 5 + 3  # 4º frame consecutivo acima do limiar


def test_min_hold_time_is_required():
    detector = new_detector(confirm_frames=1, min_hold_s=0.2)
    results = run(detector, [0.0] * 5 + [20.0] * 12)
    first = next(i for i, r in enumerate(results) if r.confirmed)
    assert (first - 5) * FRAME_DT >= 0.2 - 1e-9


def test_hysteresis_band_is_neither_above_nor_below():
    results = run(new_detector(), [0.0] * 5 + [9.0] * 5)
    last = results[-1]
    assert not last.above_activation and not last.below_release
    assert run(new_detector(), [3.0] * 3)[-1].below_release


def test_sensitivity_scales_thresholds():
    low = GestureConfig.from_settings(Settings(sensitivity=0.5))
    high = GestureConfig.from_settings(Settings(sensitivity=2.0))
    assert low.activation == pytest.approx(24.0)
    assert high.activation == pytest.approx(6.0)
    assert high.release < high.activation


def test_invert_pitch_flips_direction():
    """Com o sinal do pitch invertido, só o pitch muda; o nariz continua seguindo a geometria."""
    from core.head_pose import HeadPose
    from helpers import BASE_PITCH, BASE_RATIO, BASE_SCALE, RATIO_PER_DEGREE

    def inverted_pose(delta, t):  # cabeça abaixa `delta`, mas o pitch 3D diminui
        return HeadPose(BASE_PITCH - delta, 0.0, 0.0, BASE_RATIO + RATIO_PER_DEGREE * delta,
                        BASE_SCALE, t)

    normal = new_detector()
    inverted = new_detector(invert_pitch=True)
    frames = [(0.0, i * FRAME_DT) for i in range(5)] + [(20.0, (5 + i) * FRAME_DT) for i in range(10)]
    assert not any(normal.update(inverted_pose(d, t), t).confirmed for d, t in frames)
    assert any(inverted.update(inverted_pose(d, t), t).confirmed for d, t in frames)


# --- bloqueios ------------------------------------------------------------
def test_lateral_turn_blocks_gesture():
    results = run(new_detector(), [0.0] * 5 + [20.0] * 10, yaw=35.0)
    assert not any(r.confirmed for r in results)
    assert any(r.blocked_reason == "giro lateral" for r in results)


def test_head_tilt_blocks_gesture():
    results = run(new_detector(), [0.0] * 5 + [20.0] * 10, roll=30.0)
    assert not any(r.confirmed for r in results)
    assert any(r.blocked_reason == "inclinação lateral" for r in results)


def test_body_movement_blocks_gesture():
    results = run(new_detector(), [0.0] * 5 + [20.0] * 10, scale_change=0.5)
    assert not any(r.confirmed for r in results)
    assert any(r.blocked_reason == "movimento do corpo" for r in results)


def test_unconfirmed_pitch_blocks_gesture():
    results = run(new_detector(), [0.0] * 5 + [20.0] * 10, ratio_follows=False)
    assert not any(r.confirmed for r in results)


def test_slow_drift_is_ignored_until_returning_to_neutral():
    detector = new_detector(max_onset_s=1.0)
    ramp = [i * 0.1 for i in range(0, 220)]  # 0 → 22° em ~7 s (6°→12° leva 2 s > 1 s)
    results = run(detector, ramp + [22.0] * 30)
    assert not any(r.confirmed for r in results)
    assert any(r.blocked_reason == "início lento" for r in results)
    # volta ao neutro e faz um gesto rápido: volta a funcionar
    start = 9.0
    again = run(detector, [0.0] * 5 + [20.0] * 6, start=start)
    assert any(r.confirmed for r in again)


def test_blocked_gesture_stays_tainted_until_neutral():
    detector = new_detector()
    run(detector, [0.0] * 5)
    run(detector, [20.0] * 5, start=0.2, yaw=40.0)  # contaminado por giro
    after = run(detector, [20.0] * 10, start=0.4, yaw=0.0)  # giro acabou, ainda abaixado
    assert not any(r.confirmed for r in after)
    assert after[-1].blocked_reason == "contaminado"
    recovered = run(detector, [0.0] * 5 + [20.0] * 8, start=1.0)
    assert any(r.confirmed for r in recovered)


# --- ruído ------------------------------------------------------------------
def test_single_frame_spike_is_rejected_as_outlier():
    detector = new_detector(max_jump_deg=25.0)
    results = run(detector, [0.0] * 10 + [60.0] + [0.0] * 5)
    assert results[10].outlier
    assert not any(r.confirmed for r in results)


def test_persistent_jump_is_eventually_accepted():
    detector = new_detector(max_jump_deg=25.0, confirm_frames=1, min_hold_s=0.0)
    results = run(detector, [0.0] * 10 + [60.0] * 12)
    assert any(r.outlier for r in results)
    assert any(r.confirmed for r in results)


def test_smoothing_attenuates_short_spikes():
    detector = new_detector(smoothing=0.8, max_jump_deg=90.0)
    results = run(detector, [0.0] * 10 + [30.0] + [0.0] * 5)
    assert not any(r.above_activation for r in results)


def test_no_face_returns_invalid_and_resets_tracking():
    detector = new_detector()
    run(detector, [0.0] * 3 + [20.0])
    result = detector.update(None, 1.0)
    assert not result.valid and not result.confirmed
    # após a perda, a contagem de confirmação recomeça
    first = detector.update(make_pose(20.0, 1.1), 1.1)
    assert not first.confirmed


def test_without_baseline_nothing_is_confirmed():
    detector = GestureDetector(make_config())
    result = detector.update(make_pose(30.0), 0.0)
    assert result.valid and not result.confirmed


# --- calibrador -------------------------------------------------------------
def test_calibration_requires_frames_and_duration():
    cal = Calibrator(min_frames=10, min_seconds=1.0, max_std=3.0)
    cal.start(0.0)
    status = None
    for i in range(10):  # 10 frames em 0.3 s: falta duração
        status = cal.update(make_pose(0.0, i * 0.03), i * 0.03)
    assert status.state is CalibrationState.RUNNING
    status = cal.update(make_pose(0.0, 1.05), 1.05)
    assert status.state is CalibrationState.DONE
    assert status.baseline.pitch == pytest.approx(-2.0)
    assert status.progress == 1.0


def test_calibration_ignores_frames_without_face():
    cal = Calibrator(min_frames=5, min_seconds=0.0, max_std=3.0)
    cal.start(0.0)
    for i in range(20):
        status = cal.update(None, i * 0.03)
    assert status.state is CalibrationState.RUNNING
    assert "Rosto" in status.message


def test_calibration_restarts_when_head_moves():
    cal = Calibrator(min_frames=10, min_seconds=0.0, max_std=2.0)
    cal.start(0.0)
    status = None
    for i in range(10):
        status = cal.update(make_pose(15.0 if i % 2 else -15.0, i * 0.03), i * 0.03)
    assert status.state is CalibrationState.RUNNING
    assert cal.restarts == 1
    assert status.progress == 0.0


def test_calibration_uses_median_robust_to_outlier():
    cal = Calibrator(min_frames=11, min_seconds=0.0, max_std=50.0)
    cal.start(0.0)
    status = None
    for i in range(11):
        delta = 30.0 if i == 3 else 0.0
        status = cal.update(make_pose(delta, i * 0.03), i * 0.03)
    assert status.state is CalibrationState.DONE
    assert status.baseline.pitch == pytest.approx(-2.0)
