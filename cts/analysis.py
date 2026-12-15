"""Compare activity-based cost-to-serve against the flat-costing baseline."""

from __future__ import annotations

from dataclasses import dataclass

from .model import (
    CostParams,
    PinCode,
    baseline_margin,
    breakeven_volume,
    cost_breakdown,
    cost_to_serve,
    margin,
    network_average_cost,
)


@dataclass
class PinResult:
    pin: str
    area: str
    distance_km: float
    daily_volume: float
    cost: float
    margin: float
    baseline_margin: float
    flipped: bool  # profitable under flat costing, loss-making once costed properly
    breakeven_volume: float | None
    breakdown: dict[str, float]

    @property
    def daily_margin(self) -> float:
        return self.margin * self.daily_volume


@dataclass
class NetworkResult:
    params: CostParams
    pins: list[PinResult]

    @property
    def average_cost(self) -> float:
        total_v = sum(p.daily_volume for p in self.pins)
        return sum(p.cost * p.daily_volume for p in self.pins) / total_v

    @property
    def baseline_margin(self) -> float:
        return self.params.revenue_per_shipment - self.average_cost

    @property
    def loss_making(self) -> list[PinResult]:
        return [p for p in self.pins if p.margin < 0]

    @property
    def flipped(self) -> list[PinResult]:
        return [p for p in self.pins if p.flipped]

    @property
    def never_profitable(self) -> list[PinResult]:
        return [p for p in self.pins if p.breakeven_volume is None]

    @property
    def daily_loss(self) -> float:
        """Rupees a day lost in the loss-making PIN codes."""
        return -sum(p.daily_margin for p in self.loss_making)

    @property
    def daily_profit(self) -> float:
        return sum(p.daily_margin for p in self.pins)

    @property
    def share_of_volume_in_loss(self) -> float:
        total = sum(p.daily_volume for p in self.pins)
        return sum(p.daily_volume for p in self.loss_making) / total

    def cost_mix(self) -> dict[str, float]:
        """Volume-weighted share of total cost by activity."""
        total_v = sum(p.daily_volume for p in self.pins)
        mix: dict[str, float] = {}
        for key in ("line_haul", "hub_handling", "attempts", "rto"):
            weighted = sum(p.breakdown[key] * p.daily_volume for p in self.pins) / total_v
            mix[key] = weighted
        grand = sum(mix.values())
        return {k: v / grand for k, v in mix.items()}


def analyse(pins: list[PinCode], params: CostParams | None = None) -> NetworkResult:
    p = params or CostParams()
    flat_margin = baseline_margin(pins, p)

    results: list[PinResult] = []
    for pin in pins:
        m = margin(pin, p)
        results.append(
            PinResult(
                pin=pin.pin,
                area=pin.area,
                distance_km=pin.distance_km,
                daily_volume=pin.daily_volume,
                cost=cost_to_serve(pin, p),
                margin=m,
                baseline_margin=flat_margin,
                # The flip that matters: flat costing says this PIN code earns
                # the network-average margin, activity costing says it loses.
                flipped=flat_margin >= 0 > m,
                breakeven_volume=breakeven_volume(pin, p),
                breakdown=cost_breakdown(pin, p),
            )
        )
    return NetworkResult(params=p, pins=results)


def sensitivity(pins: list[PinCode], field: str, values: list[float]) -> list[tuple[float, int]]:
    """How many PIN codes go loss-making as one assumption moves.

    One number moving the headline result is the first thing a reviewer will
    push on, so the model ships with the answer rather than waiting for it.
    """
    out: list[tuple[float, int]] = []
    for v in values:
        params = CostParams(**{**CostParams().__dict__, field: v})
        out.append((v, len(analyse(pins, params).loss_making)))
    return out
