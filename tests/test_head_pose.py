"""Testes da estimativa de orientação com landmarks sintéticos."""

import numpy as np
import pytest

from core.head_pose import estimate_head_pose
from helpers import make_face_points


def pose(**kwargs):
    result = estimate_head_pose(make_face_points(**kwargs), 0.0)
    assert result is not None
    return result


def test_pitch_increases_when_head_lowers():
    neutral = pose(pitch=0).pitch
    assert pose(pitch=15).pitch - neutral == pytest.approx(15, abs=1.5)
    assert pose(pitch=-15).pitch < neutral


def test_pitch_is_monotonic():
    values = [pose(pitch=p).pitch for p in range(-20, 41, 5)]
    assert values == sorted(values)


def test_nose_ratio_increases_when_head_lowers():
    assert pose(pitch=15).nose_ratio - pose(pitch=0).nose_ratio > 0.03


def test_pitch_is_invariant_to_translation_and_distance():
    base = pose(pitch=12).pitch
    moved = pose(pitch=12, center=(100.0, 400.0, 0.0)).pitch
    farther = pose(pitch=12, scale=0.5).pitch
    assert moved == pytest.approx(base, abs=1e-6)
    assert farther == pytest.approx(base, abs=1e-6)


def test_scale_tracks_distance():
    assert pose(scale=0.5).scale == pytest.approx(pose(scale=1.0).scale * 0.5)


def test_roll_is_measured_and_pitch_is_robust_to_roll():
    assert pose(roll=15).roll == pytest.approx(15, abs=0.5)
    assert pose(pitch=12, roll=20).pitch == pytest.approx(pose(pitch=12).pitch, abs=1.0)


def test_yaw_is_measured():
    assert abs(pose(yaw=25).yaw) == pytest.approx(25, abs=1.0)
    assert abs(pose(yaw=0).yaw) < 0.5


def test_pure_yaw_does_not_look_like_a_nod():
    assert abs(pose(yaw=30).pitch - pose(yaw=0).pitch) < 3.0


def test_invalid_inputs_return_none():
    assert estimate_head_pose(np.zeros((10, 3)), 0.0) is None
    assert estimate_head_pose(np.zeros((478, 3)), 0.0) is None  # pontos degenerados
    broken = make_face_points()
    broken[10, 0] = np.nan
    assert estimate_head_pose(broken, 0.0) is None
    assert estimate_head_pose(np.zeros((478, 2)), 0.0) is None
