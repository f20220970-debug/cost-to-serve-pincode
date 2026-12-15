"""Tests for the cost model.

These check the properties the conclusion rests on. If any of them breaks, the
headline number is wrong, which is the point of having them in CI.
"""

from __future__ import annotations

import pytest

from cts.analysis import analyse
from cts.data import build_network
from cts.model import (
    CostParams,
    PinCode,
    attempt_cost,
    breakeven_volume,
    cost_breakdown,
    cost_to_serve,
    expected_attempts,
    line_haul_cost,
    margin,
    network_average_cost,
    route_density_factor,
)

P = CostParams()


def pin(distance: float = 10.0, volume: float = 50.0) -> PinCode:
    return PinCode("560000", "Test", distance, volume)


# --- cost behaves the way the argument requires ---------------------------


def test_cost_falls_as_volume_rises():
    """The whole break-even argument depends on this being monotonic."""
    costs = [cost_to_serve(pin(volume=v), P) for v in (5, 20, 50, 100, 300)]
    assert costs == sorted(costs, reverse=True)


def test_cost_rises_with_distance():
    costs = [cost_to_serve(pin(distance=d), P) for d in (2, 10, 25, 40)]
    assert costs == sorted(costs)


def test_line_haul_is_shared_across_the_vehicle():
    """8 parcels carry the whole trip; 120 parcels split it."""
    thin = line_haul_cost(pin(volume=8), P)
    thick = line_haul_cost(pin(volume=120), P)
    assert thin == pytest.approx(thick * 15, rel=1e-6)


def test_line_haul_stops_improving_past_vehicle_capacity():
    at_cap = line_haul_cost(pin(volume=P.line_haul_capacity), P)
    over_cap = line_haul_cost(pin(volume=P.line_haul_capacity * 4), P)
    assert at_cap == pytest.approx(over_cap)


def test_breakdown_sums_to_total():
    b = cost_breakdown(pin(), P)
    assert b["total"] == pytest.approx(b["line_haul"] + b["hub_handling"] + b["attempts"] + b["rto"])


# --- attempts -------------------------------------------------------------


def test_expected_attempts_is_at_least_one_and_under_the_cap():
    for d in (0, 10, 30, 60, 200):
        a = expected_attempts(pin(distance=d), P)
        assert 1.0 <= a <= P.max_attempts


def test_further_addresses_need_more_attempts():
    assert expected_attempts(pin(distance=40), P) > expected_attempts(pin(distance=2), P)


def test_line_haul_dominates_in_a_thin_far_pin():
    """In the tail the trip cost is split over a handful of parcels, so the
    kilometres dominate -- this is why consolidating thin routes beats paying
    riders to go faster out there."""
    b = cost_breakdown(pin(distance=35, volume=4), P)
    assert b["line_haul"] > b["attempts"] * 3


def test_attempts_dominate_across_the_network():
    """Weighted by volume the picture inverts: most parcels go to dense PIN
    codes where line-haul is pennies and rider time is the whole cost. The head
    and the tail have different cost drivers, so they need different fixes."""
    mix = analyse(build_network()).cost_mix()
    assert mix["attempts"] > mix["line_haul"]
    assert mix["attempts"] > 0.45


# --- density --------------------------------------------------------------


def test_density_factor_saturates_at_one():
    assert route_density_factor(10_000, P) == pytest.approx(1.0)
    assert route_density_factor(0, P) == 0.0


def test_density_factor_is_monotonic():
    vals = [route_density_factor(v, P) for v in (1, 10, 50, 200)]
    assert vals == sorted(vals)


# --- break-even -----------------------------------------------------------


def test_breakeven_returns_current_volume_when_already_profitable():
    p = pin(distance=2, volume=200)
    assert breakeven_volume(p, P) == pytest.approx(p.daily_volume)


def test_margin_at_breakeven_is_zero():
    p = pin(distance=30, volume=5)
    be = breakeven_volume(p, P)
    assert be is not None
    assert margin(PinCode(p.pin, p.area, p.distance_km, be), P) == pytest.approx(0.0, abs=0.05)


def test_breakeven_is_none_when_rider_time_alone_exceeds_revenue():
    """Past some distance no amount of volume saves the PIN code."""
    harsh = CostParams(base_drops_per_hour=3.0, distance_half_life_km=10.0)
    assert breakeven_volume(pin(distance=60, volume=5), harsh) is None


# --- the baseline and the headline ----------------------------------------


def test_flat_baseline_is_volume_weighted_not_a_plain_mean():
    net = build_network()
    plain = sum(cost_to_serve(p, P) for p in net) / len(net)
    weighted = network_average_cost(net, P)
    assert weighted < plain  # the cheap PIN codes carry most of the parcels


def test_loss_making_pins_are_a_minority_of_volume():
    """The finding only matters because the loss hides inside a profitable network."""
    r = analyse(build_network())
    assert 0 < r.share_of_volume_in_loss < 0.30
    assert r.daily_profit > 0


def test_every_loss_making_pin_is_a_flip():
    """Flat costing shows a positive margin everywhere, so each loss is news."""
    r = analyse(build_network())
    assert r.baseline_margin > 0
    assert len(r.flipped) == len(r.loss_making)


def test_conclusion_survives_moving_each_assumption():
    """A result that depends on one number is not a result."""
    net = build_network()
    for field, values in {
        "revenue_per_shipment": (50.0, 66.0),
        "rider_cost_per_hour": (110.0, 170.0),
        "line_haul_rate_per_km": (16.0, 28.0),
        "rto_rate": (0.02, 0.12),
    }.items():
        for v in values:
            params = CostParams(**{**P.__dict__, field: v})
            r = analyse(net, params)
            assert len(r.loss_making) >= 10, f"{field}={v} collapsed the finding"
            assert r.daily_profit > 0, f"{field}={v} made the whole network unprofitable"


def test_network_is_reproducible():
    assert [p.daily_volume for p in build_network(seed=7)] == [
        p.daily_volume for p in build_network(seed=7)
    ]
    assert [p.daily_volume for p in build_network(seed=7)] != [
        p.daily_volume for p in build_network(seed=8)
    ]
