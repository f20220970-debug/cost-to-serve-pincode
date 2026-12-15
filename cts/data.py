"""Synthetic Bengaluru delivery network.

The PIN codes and area names are real Bengaluru ones. The distances, daily
volumes and every cost figure are simulated, seeded for reproducibility.
Nothing here is Shadowfax data or any other operator's data -- the point of the
project is the costing method, which is what transfers to real volumes.
"""

from __future__ import annotations

import random

from .model import PinCode

# Real Bengaluru PIN codes with their area names, roughly ordered from the
# centre outwards. Hub is taken to sit near Bellandur.
_AREAS: list[tuple[str, str, float]] = [
    ("560103", "Bellandur", 1.5),
    ("560102", "HSR Layout", 4.0),
    ("560034", "Koramangala", 7.0),
    ("560037", "Marathahalli", 5.0),
    ("560066", "Whitefield", 11.0),
    ("560048", "Kadugodi", 15.0),
    ("560035", "Sarjapur Road", 8.0),
    ("560100", "Electronic City", 14.0),
    ("560068", "Bommanahalli", 9.0),
    ("560076", "BTM Layout", 10.0),
    ("560029", "Jayanagar", 13.0),
    ("560011", "Basavanagudi", 16.0),
    ("560004", "Chamarajpet", 18.0),
    ("560001", "MG Road", 12.0),
    ("560025", "Richmond Town", 11.0),
    ("560008", "Ulsoor", 10.0),
    ("560038", "Indiranagar", 8.0),
    ("560071", "Domlur", 6.0),
    ("560017", "HAL", 7.0),
    ("560075", "CV Raman Nagar", 9.0),
    ("560043", "Banaswadi", 13.0),
    ("560016", "Ramamurthy Nagar", 14.0),
    ("560049", "Hoskote Road", 22.0),
    ("560067", "Hope Farm", 17.0),
    ("560087", "Varthur", 10.0),
    ("560064", "Yelahanka", 26.0),
    ("560092", "Jalahalli", 24.0),
    ("560022", "Rajajinagar", 20.0),
    ("560079", "Vijayanagar", 21.0),
    ("560072", "Nagarbhavi", 24.0),
    ("560098", "Kengeri", 29.0),
    ("560060", "Uttarahalli", 23.0),
    ("560062", "Konanakunte", 21.0),
    ("560061", "Thalaghattapura", 27.0),
    ("560082", "Anekal Road", 31.0),
    ("560099", "Chandapura", 25.0),
    ("560105", "Attibele", 34.0),
    ("560300", "Devanahalli", 41.0),
    ("562106", "Hoskote", 33.0),
    ("562157", "Nelamangala", 38.0),
]


def build_network(seed: int = 7, n: int | None = None) -> list[PinCode]:
    """Return the simulated network.

    Daily volume is drawn from a long-tailed distribution anchored to distance:
    central PIN codes carry most of the parcels, outlying ones carry very few.
    That skew is the whole reason flat costing misleads, and it is the one
    structural fact about real networks this simulation is built to reproduce.
    """
    rng = random.Random(seed)
    areas = _AREAS if n is None else _AREAS[:n]
    pins: list[PinCode] = []
    for pin, area, distance in areas:
        # volume decays with distance, with heavy noise so the pattern is not
        # a clean function of distance alone
        base = 240.0 * (0.90**distance)
        noise = rng.lognormvariate(0.0, 0.55)
        volume = max(3.0, round(base * noise, 1))
        pins.append(PinCode(pin=pin, area=area, distance_km=distance, daily_volume=volume))
    return pins
