# Cost to serve, by PIN code

A last-mile network bills a flat rate per shipment. On the P&L that makes every
PIN code look identical: one blended cost, one blended margin, nothing to act
on. This project costs each PIN code by the activity it actually consumes —
line-haul kilometres, hub handling, rider minutes, repeat attempts, returns —
and asks which ones are losing money on every parcel, and what volume would fix
them.

```bash
pip install -e ".[dev]"
python -m cts report                     # the table
python -m cts report --csv out.csv       # and a CSV
python -m cts sensitivity rider_cost_per_hour 110 125 140 155 170
python make_calculator.py                # Excel version
pytest -q
```

## The finding

Simulated Bengaluru network: 40 PIN codes, 2,338 parcels a day, flat rate
₹58/shipment.

| | Flat costing (baseline) | Activity-based |
|---|---|---|
| Cost per shipment | ₹41.58, blended | ₹22.89 to ₹731.53 |
| Margin | **+₹16.42 on every PIN code** | −₹673.53 to +₹35.11 |
| Loss-making PIN codes | **0 of 40** | **19 of 40** |

**19 of 40 PIN codes lose money on every parcel, and flat costing shows none of
them.** They carry only **12.9% of volume**, which is exactly why they hide —
but they burn **₹18,107 a day against ₹38,401 of network profit**, so the tail
is eating **32% of gross profit**.

Every one of the 19 can be fixed with density rather than abandoned. Break-even
volume runs from **25 to 100 parcels a day**, median **46**. Eleven of them are
inside 25 km and need under 50 parcels a day to turn positive.

## The head and the tail fail differently

Volume-weighted, the network's cost is **51.3% rider time** and **31.9%
line-haul**. That average is misleading, and the split is the useful part:

- **Dense PIN codes** — line-haul is pennies a parcel because it is divided
  across a full vehicle. Rider minutes are essentially the entire cost, so the
  lever is drops per hour.
- **Thin, far PIN codes** — the vehicle still has to drive there. At 4 parcels a
  day a 31 km run costs **₹333 a parcel in line-haul alone** against ₹72 of
  rider time — more than four times over. No rider productivity rescues that; the lever
  is consolidation — fewer runs, batched days, or a pickup point.

Pricing both the same way is how a network ends up optimising the wrong thing in
half its geography. There is a test pinning each behaviour, because this is the
claim the whole recommendation rests on.

## Does it survive the assumptions?

A result that depends on one number is not a result. Moving each assumption
across a wide range, the count of loss-making PIN codes stays between 17 and 21:

| Assumption | Range tested | Loss-making PIN codes |
|---|---|---|
| Revenue per shipment | ₹50 → ₹66 | 21 → 17 |
| Rider cost per hour | ₹110 → ₹170 | 17 → 20 |
| Line-haul rate per km | ₹16 → ₹28 | holds ≥ 10 |
| RTO rate | 2% → 12% | holds ≥ 10 |

`pytest` asserts those bounds, so a parameter change that collapses the finding
fails CI instead of quietly shipping.

## What is real and what is not

**Real:** the PIN codes and area names are genuine Bengaluru ones, and the hub
sits near Bellandur.

**Simulated:** distances, daily volumes and every cost figure. Volumes are drawn
from a seeded long-tailed distribution anchored to distance, because the one
structural fact this needs to reproduce is that central PIN codes carry most of
the parcels while outlying ones carry very few — that skew is the reason flat
costing misleads.

**Not used:** no operator's data, public or otherwise. The transferable thing is
the costing method and the break-even calculation; point them at real volumes
and the numbers change while the structure does not.

Every assumption lives in `CostParams` and on the Assumptions tab of the
workbook, so any of them can be replaced in one place.

## Verification

The model is implemented twice — once in Python, once as live Excel formulas —
and the two agree to the rupee on all 40 PIN codes and every summary figure
(₹41.58 blended cost, 19 loss-making, 12.9% of volume, ₹18,107/day, 32% of gross
profit). The workbook contains **490 formulas and no pasted results**, so
changing the rider rate on the Assumptions tab moves the whole model.

`pytest` covers 19 cases: cost monotonic in volume and distance, line-haul
shared correctly across a vehicle and capped at capacity, attempts bounded by
the cap, break-even actually returning zero margin, the baseline being
volume-weighted rather than a plain mean, the head/tail cost inversion, and the
sensitivity bounds above.

## Layout

```
cts/model.py       cost drivers, activity costing, break-even by bisection
cts/data.py        seeded synthetic Bengaluru network
cts/analysis.py    baseline comparison, flip detection, sensitivity
cts/cli.py         python -m cts report | sensitivity
make_calculator.py Excel build (openpyxl, formulas throughout)
tests/             19 tests, run in CI on every push
```
