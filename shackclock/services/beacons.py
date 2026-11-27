"""NCDXF/IBP beacon schedule.

18 beacons x 5 bands; each transmits 10 s per band, cycling every 3 minutes, synchronized
to UTC. In slot s (0..17, s = (seconds into the 3-minute cycle) // 10) the beacon on band
index b is BEACONS[(s - b) % 18].
"""
from __future__ import annotations

from datetime import datetime

BANDS = [("20m", 14.100), ("17m", 18.110), ("15m", 21.150), ("12m", 24.930), ("10m", 28.200)]

# (call, location, lat, lon) -- approximate site coordinates
BEACONS = [
    ("4U1UN", "United Nations NY", 40.75, -73.97),
    ("VE8AT", "Eureka, Nunavut", 79.99, -85.95),
    ("W6WX", "Mt. Umunhum, CA", 37.16, -121.90),
    ("KH6RS", "Maui, Hawaii", 20.75, -156.43),
    ("ZL6B", "Masterton, NZ", -41.06, 175.60),
    ("VK6RBP", "Rolystone, Australia", -32.11, 116.05),
    ("JA2IGY", "Mt. Asama, Japan", 34.46, 136.78),
    ("RR9O", "Novosibirsk, Russia", 54.99, 82.90),
    ("VR2B", "Hong Kong", 22.27, 114.15),
    ("4S7B", "Colombo, Sri Lanka", 6.89, 79.86),
    ("ZS6DN", "Pretoria, S. Africa", -25.90, 28.27),
    ("5Z4B", "Kikuyu, Kenya", -1.25, 36.67),
    ("4X6TU", "Tel Aviv, Israel", 32.06, 34.77),
    ("OH2B", "Lohja, Finland", 60.32, 24.83),
    ("CS3B", "Madeira", 32.71, -16.95),
    ("LU4AA", "Buenos Aires, Arg.", -34.62, -58.36),
    ("OA4B", "Lima, Peru", -12.07, -76.95),
    ("YV5B", "Caracas, Venezuela", 10.43, -66.85),
]

SLOT_S = 10
CYCLE_S = SLOT_S * len(BEACONS)  # 180


def slot_info(t: datetime) -> tuple[int, float]:
    """Current slot index and seconds remaining in it."""
    secs = (t.hour * 3600 + t.minute * 60 + t.second + t.microsecond / 1e6) % CYCLE_S
    slot = int(secs // SLOT_S)
    return slot, SLOT_S - (secs - slot * SLOT_S)


def beacon_on(slot: int, band_index: int) -> int:
    return (slot - band_index) % len(BEACONS)


def schedule(t: datetime):
    """List of (band, freq, current_beacon, next_beacon) for the given UTC time."""
    slot, _ = slot_info(t)
    return [(name, f, BEACONS[beacon_on(slot, b)], BEACONS[beacon_on(slot + 1, b)])
            for b, (name, f) in enumerate(BANDS)]
