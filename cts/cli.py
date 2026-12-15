"""Command line entry point: python -m cts"""

from __future__ import annotations

import argparse
import csv
import sys

from .analysis import analyse, sensitivity
from .data import build_network
from .model import CostParams

_FIELDS = sorted(CostParams().__dict__)


def _rupees(x: float) -> str:
    return f"Rs {x:,.2f}"


def report(args: argparse.Namespace) -> int:
    net = build_network(seed=args.seed)
    params = CostParams(**{**CostParams().__dict__, **dict(args.set or [])})
    r = analyse(net, params)

    print(f"Network: {len(r.pins)} PIN codes, {sum(p.daily_volume for p in r.pins):,.0f} parcels/day")
    print()
    print("BASELINE  flat per-shipment costing")
    print(f"  average cost  {_rupees(r.average_cost)}   revenue {_rupees(params.revenue_per_shipment)}")
    print(f"  every PIN code shows a margin of {_rupees(r.baseline_margin)}; none looks loss-making")
    print()
    print("ACTIVITY-BASED  line-haul + handling + attempts + RTO, per PIN code")
    print(f"  loss-making PIN codes      {len(r.loss_making)} of {len(r.pins)}")
    print(f"  share of parcel volume     {r.share_of_volume_in_loss:.1%}")
    print(f"  loss in those PIN codes    {_rupees(r.daily_loss)}/day")
    print(f"  network profit             {_rupees(r.daily_profit)}/day")
    drag = r.daily_loss / (r.daily_profit + r.daily_loss)
    print(f"  the tail costs             {drag:.0%} of gross profit")
    print()
    mix = r.cost_mix()
    print("COST MIX  " + "   ".join(f"{k} {v:.1%}" for k, v in mix.items()))
    print()
    print(f"{'PIN':<8}{'Area':<20}{'km':>6}{'vol/day':>9}{'cost':>9}{'margin':>10}{'breakeven':>12}")
    for p in sorted(r.pins, key=lambda x: x.margin):
        be = f"{p.breakeven_volume:,.0f}/day" if p.breakeven_volume else "never"
        print(
            f"{p.pin:<8}{p.area:<20}{p.distance_km:>6.1f}{p.daily_volume:>9.1f}"
            f"{p.cost:>9.2f}{p.margin:>+10.2f}{be:>12}"
        )

    if args.csv:
        with open(args.csv, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(
                ["pin", "area", "distance_km", "daily_volume", "line_haul", "hub_handling",
                 "attempts", "rto", "total_cost", "margin", "flat_margin", "flipped", "breakeven_volume"]
            )
            for p in sorted(r.pins, key=lambda x: x.margin):
                b = p.breakdown
                w.writerow([
                    p.pin, p.area, p.distance_km, p.daily_volume,
                    round(b["line_haul"], 2), round(b["hub_handling"], 2),
                    round(b["attempts"], 2), round(b["rto"], 2), round(p.cost, 2),
                    round(p.margin, 2), round(p.baseline_margin, 2), p.flipped,
                    round(p.breakeven_volume, 1) if p.breakeven_volume else "",
                ])
        print(f"\nwrote {args.csv}")
    return 0


def sens(args: argparse.Namespace) -> int:
    net = build_network(seed=args.seed)
    print(f"{args.field}: how many of {len(net)} PIN codes are loss-making\n")
    for value, count in sensitivity(net, args.field, args.values):
        bar = "#" * count
        print(f"  {value:>10.4g}  {count:>3}  {bar}")
    return 0


def _kv(text: str) -> tuple[str, float]:
    key, _, value = text.partition("=")
    if key not in _FIELDS:
        raise argparse.ArgumentTypeError(f"unknown parameter {key!r}; choose from {', '.join(_FIELDS)}")
    return key, float(value)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="cts", description=__doc__)
    ap.add_argument("--seed", type=int, default=7)
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("report", help="cost-to-serve per PIN code against the flat baseline")
    r.add_argument("--set", type=_kv, action="append", metavar="KEY=VALUE",
                   help="override a cost assumption, repeatable")
    r.add_argument("--csv", help="also write the table to this file")
    r.set_defaults(func=report)

    s = sub.add_parser("sensitivity", help="move one assumption, count loss-making PIN codes")
    s.add_argument("field", choices=_FIELDS)
    s.add_argument("values", nargs="+", type=float)
    s.set_defaults(func=sens)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
