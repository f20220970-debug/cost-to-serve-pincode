"""Activity-based cost-to-serve model for a last-mile delivery network.

The question this answers: a network bills a flat rate per shipment, so on the
P&L every PIN code looks equally profitable. Once you cost each PIN code by the
activity it actually consumes -- line-haul kilometres, hub handling, rider
minutes, repeat attempts, returns -- some of them are losing money on every
parcel. This module computes that per-PIN cost and the volume at which a
loss-making PIN code breaks even.
"""

from __future__ import annotations

from dataclasses import dataclass

# --------------------------------------------------------------------------
# Cost drivers. Every number here is an assumption, not a measurement; they are
# order-of-magnitude figures for Indian metro last-mile and are all exposed so
# a reviewer can change one and see the answer move.
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class CostParams:
    revenue_per_shipment: float = 58.0  # flat rate billed to the client

    line_haul_rate_per_km: float = 22.0  # cost of running the hub->zone leg
    line_haul_capacity: int = 120  # shipments carried per line-haul trip

    hub_handling_per_shipment: float = 6.0  # sort, scan, bag at the hub

    rider_cost_per_hour: float = 140.0  # fully loaded rider cost
    base_drops_per_hour: float = 11.0  # drops/hour at high density, zero distance
    density_reference_volume: float = 60.0  # daily volume at which density saturates
    density_exponent: float = 0.35  # how fast route density improves with volume
    distance_half_life_km: float = 45.0  # distance at which drops/hour halves

    base_first_attempt_failure: float = 0.18  # P(nobody home) in a dense zone
    failure_distance_penalty: float = 0.0022  # extra failure per km
    max_attempts: int = 3  # after this the shipment is returned

    rto_rate: float = 0.06  # share of shipments that end up returned
    rto_cost_multiplier: float = 0.85  # a return costs ~85% of a forward leg


@dataclass(frozen=True)
class PinCode:
    pin: str
    area: str
    distance_km: float
    daily_volume: float


# --------------------------------------------------------------------------
# Activity-based costing
# --------------------------------------------------------------------------


def route_density_factor(daily_volume: float, p: CostParams) -> float:
    """How much cheaper each drop gets as a PIN code's daily volume rises.

    A rider who drops 90 parcels in one neighbourhood walks between doors; one
    who drops 6 spends the day riding between them. Saturates at 1.0.
    """
    if daily_volume <= 0:
        return 0.0
    ratio = daily_volume / p.density_reference_volume
    return min(1.0, ratio**p.density_exponent)


def drops_per_hour(pin: PinCode, p: CostParams) -> float:
    """Rider productivity, falling with distance and rising with density."""
    distance_penalty = 1.0 / (1.0 + pin.distance_km / p.distance_half_life_km)
    rate = p.base_drops_per_hour * route_density_factor(pin.daily_volume, p) * distance_penalty
    return max(rate, 0.25)  # a rider never gets slower than one drop per 4 hours


def first_attempt_failure_rate(pin: PinCode, p: CostParams) -> float:
    """Outlying addresses fail the first attempt more often."""
    rate = p.base_first_attempt_failure + p.failure_distance_penalty * pin.distance_km
    return min(rate, 0.60)


def expected_attempts(pin: PinCode, p: CostParams) -> float:
    """Mean delivery attempts per shipment, capped at max_attempts.

    attempts = 1 + P(fail) + P(fail)^2 + ... up to the cap.
    """
    f = first_attempt_failure_rate(pin, p)
    return sum(f**k for k in range(p.max_attempts))


def line_haul_cost(pin: PinCode, p: CostParams) -> float:
    """Hub-to-zone leg, shared across whatever is on the vehicle that day.

    A PIN code with 8 parcels a day still needs the vehicle to drive there, so
    it carries the whole trip cost across 8 shipments instead of 120.
    """
    shipments_per_trip = min(pin.daily_volume, p.line_haul_capacity)
    if shipments_per_trip <= 0:
        return 0.0
    trip_cost = p.line_haul_rate_per_km * pin.distance_km * 2  # out and back
    return trip_cost / shipments_per_trip


def attempt_cost(pin: PinCode, p: CostParams) -> float:
    """Rider time, priced per attempt and multiplied by expected attempts."""
    cost_per_attempt = p.rider_cost_per_hour / drops_per_hour(pin, p)
    return cost_per_attempt * expected_attempts(pin, p)


def rto_cost(pin: PinCode, p: CostParams) -> float:
    """Returns: the forward cost is already sunk, the reverse leg is extra."""
    forward = line_haul_cost(pin, p) + p.hub_handling_per_shipment
    return p.rto_rate * forward * p.rto_cost_multiplier


def cost_breakdown(pin: PinCode, p: CostParams) -> dict[str, float]:
    parts = {
        "line_haul": line_haul_cost(pin, p),
        "hub_handling": p.hub_handling_per_shipment,
        "attempts": attempt_cost(pin, p),
        "rto": rto_cost(pin, p),
    }
    parts["total"] = sum(parts.values())
    return parts


def cost_to_serve(pin: PinCode, p: CostParams) -> float:
    return cost_breakdown(pin, p)["total"]


def margin(pin: PinCode, p: CostParams) -> float:
    return p.revenue_per_shipment - cost_to_serve(pin, p)


# --------------------------------------------------------------------------
# Baseline: flat costing, which is what the P&L shows today
# --------------------------------------------------------------------------


def network_average_cost(pins: list[PinCode], p: CostParams) -> float:
    """Volume-weighted average cost per shipment across the whole network.

    This is the baseline. Under flat costing every PIN code is assumed to cost
    this much, so every PIN code shows the same margin and none looks bad.
    """
    total_volume = sum(x.daily_volume for x in pins)
    if total_volume <= 0:
        return 0.0
    return sum(cost_to_serve(x, p) * x.daily_volume for x in pins) / total_volume


def baseline_margin(pins: list[PinCode], p: CostParams) -> float:
    return p.revenue_per_shipment - network_average_cost(pins, p)


# --------------------------------------------------------------------------
# Break-even volume
# --------------------------------------------------------------------------


def breakeven_volume(
    pin: PinCode, p: CostParams, hi: float = 5000.0, tol: float = 1e-4
) -> float | None:
    """Daily volume at which this PIN code's margin reaches zero.

    Cost falls monotonically with volume (line-haul is shared over more
    shipments and route density improves), so bisect on volume. Returns None
    when the PIN code cannot break even at any volume -- that happens when it
    is so far out that rider time alone exceeds the revenue.
    """

    def margin_at(v: float) -> float:
        return margin(PinCode(pin.pin, pin.area, pin.distance_km, v), p)

    if margin_at(pin.daily_volume) >= 0:
        return pin.daily_volume  # already profitable
    if margin_at(hi) < 0:
        return None  # never profitable, however much volume you add

    lo = pin.daily_volume
    while hi - lo > tol:
        mid = (lo + hi) / 2
        if margin_at(mid) < 0:
            lo = mid
        else:
            hi = mid
    return hi
