"""Sentetik iklim üreteci.

Sıcak-kurak yaz ve soğuk kış gösteren karasal bir iklimi kabaca taklit eder. Değerler
gerçek meteoroloji ölçümü değildir; yalnızca sistemin davranışını göstermek içindir.
"""
from __future__ import annotations

import math
import random
from datetime import datetime

READING_HOURS = (3, 9, 15, 21)


def _season(moment: datetime) -> float:
    """Yaz ortasında +1, kış ortasında -1."""
    return math.cos(2 * math.pi * (moment.timetuple().tm_yday - 200) / 365)


def temperature(moment: datetime, rng: random.Random) -> float:
    season = _season(moment)
    daily_mean = 16 + 14 * season
    daily_amplitude = 5.75 + 1.75 * season
    hourly = daily_amplitude * math.cos(2 * math.pi * (moment.hour - 15) / 24)
    return round(daily_mean + hourly + rng.gauss(0, 1.5), 1)


def humidity(moment: datetime, rng: random.Random, offset: float = 0.0) -> float:
    """offset: bileşenin konumundan gelen ek nem (ör. suya yakınlık, gölge)."""
    night_boost = -6 * math.cos(2 * math.pi * (moment.hour - 15) / 24)
    value = 50 - 22 * _season(moment) + night_boost + offset + rng.gauss(0, 5)
    return round(min(100.0, max(5.0, value)), 1)


# ---------------------------------------------------------------- vektörel üretim
# Simülatör çok sayıda bileşen ve gün ürettiği için aynı formüllerin numpy sürümü.


def generate(start: datetime, n_days: int, humidity_offsets, rng):
    """Günde dört ölçüm için sıcaklık (gün, 4) ve nem (bileşen, gün, 4) dizileri üretir.

    rng: numpy.random.Generator. Sıcaklık tüm bileşenler için ortaktır; nem her bileşenin
    konum etkisine (humidity_offsets) göre değişir.
    """
    import numpy as np

    offsets = np.asarray(humidity_offsets, dtype=float)
    day_of_year = np.array(
        [(start.toordinal() + d - datetime(start.year, 1, 1).toordinal()) % 365 + 1 for d in range(n_days)]
    )
    season = np.cos(2 * np.pi * (day_of_year - 200) / 365)[:, None]
    hour_wave = np.cos(2 * np.pi * (np.array(READING_HOURS) - 15) / 24)[None, :]

    temperature_c = 16 + 14 * season + (5.75 + 1.75 * season) * hour_wave
    temperature_c = np.round(temperature_c + rng.normal(0, 1.5, temperature_c.shape), 1)

    base_humidity = 50 - 22 * season - 6 * hour_wave
    humidity_pct = base_humidity[None, :, :] + offsets[:, None, None]
    humidity_pct = humidity_pct + rng.normal(0, 5, humidity_pct.shape)
    return temperature_c, np.round(np.clip(humidity_pct, 5, 100), 1)
