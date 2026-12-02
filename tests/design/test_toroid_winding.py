"""Ring-core winding layout: hand-checked counts and lengths."""

from __future__ import annotations

import math

import pytest

from aipe_magnetics_database.common.errors import InvalidInputError
from aipe_magnetics_design.geometry.toroid_winding import layer_capacity, toroid_winding

CORE = dict(outer_diameter=0.0469, inner_diameter=0.0241, height=0.0180)   # a 47 mm ring


def test_capacity_is_the_number_of_touching_circles():
    # six circles of diameter d fit exactly on a circle of radius d
    assert layer_capacity(1.0e-3, 1.0e-3) == 6
    assert layer_capacity(0.4e-3, 1.0e-3) == 0
    assert layer_capacity(1.0e-3, 1.0e-3, coverage=0.5) == 3


def test_single_layer_counts_and_length():
    d = 1.0e-3
    w = toroid_winding(**CORE, turns=40, conductor_outer_diameter=d)
    centre = 0.0241 / 2 - d / 2
    assert len(w.layers) == 1 and w.fits
    assert w.layers[0].capacity == math.floor(math.pi / math.asin(d / (2 * centre)))
    assert w.layers[0].capacity == 72
    perimeter = 2 * 0.0180 + 2 * (0.0469 - 0.0241) / 2
    assert w.mean_turn_length == pytest.approx(perimeter + math.pi * d)
    assert w.wire_length == pytest.approx(40 * (perimeter + math.pi * d))
    assert w.remaining_hole_diameter == pytest.approx(0.0241 - 2 * d)
    assert w.bore_fill_factor == pytest.approx(40 * d ** 2 / 0.0241 ** 2)


def test_second_layer_is_shorter_in_count_and_longer_in_length():
    d = 1.0e-3
    w = toroid_winding(**CORE, turns=100, conductor_outer_diameter=d)
    assert [l.turns for l in w.layers] == [72, 28]
    assert w.layers[1].capacity < w.layers[0].capacity
    assert w.layers[1].turn_length - w.layers[0].turn_length == pytest.approx(2 * math.pi * d)
    assert w.wound_outer_diameter == pytest.approx(0.0469 + 4 * d)


def test_winding_that_would_close_the_bore_does_not_fit():
    w = toroid_winding(**CORE, turns=2000, conductor_outer_diameter=1.0e-3)
    assert not w.fits and w.placed_turns < 2000
    assert w.remaining_hole_diameter >= 0.5 * 0.0241 - 1e-12        # the default open bore is kept
    more = toroid_winding(**CORE, turns=2000, conductor_outer_diameter=1.0e-3, minimum_hole_fraction=0.2)
    assert more.placed_turns > w.placed_turns


def test_insulation_reduces_the_bore_and_lengthens_the_turn():
    bare = toroid_winding(**CORE, turns=10, conductor_outer_diameter=1.0e-3)
    taped = toroid_winding(**CORE, turns=10, conductor_outer_diameter=1.0e-3, insulation=0.5e-3)
    assert taped.layers[0].capacity < bare.layers[0].capacity
    assert taped.mean_turn_length == pytest.approx(bare.mean_turn_length + 8 * 0.5e-3)


def test_invalid_input_is_refused():
    with pytest.raises(InvalidInputError):
        toroid_winding(outer_diameter=0.01, inner_diameter=0.02, height=0.01, turns=5, conductor_outer_diameter=1e-3)
    with pytest.raises(InvalidInputError):
        toroid_winding(**CORE, turns=0, conductor_outer_diameter=1e-3)
