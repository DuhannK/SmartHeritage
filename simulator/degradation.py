"""Bozulma simülatörü.

Her bileşenin gizli bir "gerçek hasar" değeri H (0–100) vardır ve her gün artar.
Risk algoritması H'yi göremez; yalnızca gürültülü denetim kayıtlarını ve çevresel
ölçümleri görür. H'nin `failure_level` değerini aştığı gün "doğru cevap"tır.

Önemli sınır: `env_sensitivity` ve `maintenance_sensitivity` sıfırdan büyükken çevre ve
bakım gecikmesi bozulmayı hızlandırır; yani kurgu çok değişkenli yöntemin lehinedir.
Bu yüzden deneyler, ikisinin de sıfır olduğu bir kontrol senaryosuyla birlikte çalıştırılır.
Sonuçlar gerçek yapılar hakkında kanıt değildir; algoritmanın teknik davranışını gösterir.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from app.config import DEFAULT_PARAMS, RiskParams
from app.services import risk_engine
from app.services.risk_engine import DamageInput, Reading
from simulator import climate

START = datetime(2024, 1, 1)
DAYS_PER_MONTH = 30.44
SIM_DAMAGE_TYPE = "yapisal_catlak"  # ağırlığı 1.0; D doğrudan gözlenen şiddeti yansıtır

TYPOLOGIES = ("masif_tas", "basit_tas", "moloz_tas")
TYPOLOGY_SHARE = (0.3, 0.4, 0.3)
FRAGILITY = {"masif_tas": 0.8, "basit_tas": 1.0, "moloz_tas": 1.3}


@dataclass(frozen=True)
class SimConfig:
    n_components: int = 60
    n_days: int = 900
    warmup_days: int = 180          # ilk değerlendirmeden önce biriken gözlem süresi
    assess_every: int = 30          # değerlendirme aralığı (gün)
    label_horizon: int = 180        # "yakında bozulacak" tanımı (gün)
    failure_level: float = 80.0
    base_rate_median: float = 0.013  # günlük H artışı (ortanca)
    base_rate_sigma: float = 0.6
    env_sensitivity: float = 1.0          # 0: çevre bozulmayı etkilemez (kontrol)
    maintenance_sensitivity: float = 1.0  # 0: bakım gecikmesi bozulmayı etkilemez (kontrol)
    humidity_effect: float = 1.5
    freeze_thaw_effect: float = 2.0
    maintenance_effect: float = 1.0
    daily_noise_sigma: float = 0.5
    inspection_noise: float = 6.0   # denetimde H'nin gözlem hatası (standart sapma)
    inspection_min_days: int = 30
    inspection_max_days: int = 90


@dataclass
class SimRun:
    config: SimConfig
    seed: int
    typology: np.ndarray            # (n,) yığma tipi kodu
    months_since_maintenance0: np.ndarray  # (n,) başlangıçta son bakımdan beri geçen ay
    temperature: np.ndarray         # (gün, 4)
    humidity: np.ndarray            # (n, gün, 4)
    h: np.ndarray                   # (n, gün) gerçek hasar
    fail_day: np.ndarray            # (n,) bozulma günü; bozulmadıysa -1
    inspections: list               # bileşen başına [(gün, şiddet 0–5), ...]


def observed_severity(h_value: float, noise: float) -> int:
    return int(np.clip(np.rint((h_value + noise) / 20.0), 0, 5))


def simulate(config: SimConfig = SimConfig(), seed: int = 0) -> SimRun:
    rng = np.random.default_rng(seed)
    n, days = config.n_components, config.n_days

    typology = rng.choice(TYPOLOGIES, size=n, p=TYPOLOGY_SHARE)
    fragility = np.array([FRAGILITY[t] for t in typology])
    humidity_offset = rng.uniform(0, 25, n)
    months0 = rng.uniform(0, 72, n)
    h = rng.uniform(0, 35, n)
    rate = config.base_rate_median * np.exp(config.base_rate_sigma * rng.standard_normal(n))

    temperature, humidity = climate.generate(START, days, humidity_offset, rng)

    # Günlük stres etkenleri
    humid_share = (humidity > DEFAULT_PARAMS.humidity_threshold_pct).mean(axis=2)  # (n, gün)
    flat = temperature.reshape(-1)
    thaw = np.zeros_like(flat, dtype=bool)
    thaw[1:] = (flat[:-1] < 0) & (flat[1:] >= 0)
    freeze_thaw_day = thaw.reshape(days, -1).any(axis=1)  # (gün,)

    env_stress = config.humidity_effect * humid_share + config.freeze_thaw_effect * freeze_thaw_day[None, :]
    months = months0[:, None] + np.arange(days)[None, :] / DAYS_PER_MONTH
    maint_stress = config.maintenance_effect * np.minimum(months / 60.0, 1.0)

    # Duyarlılık 0 iken stresin yerine ortalaması konur; böylece senaryolar arasında
    # ortalama bozulma hızı aynı kalır, yalnızca stresin bilgi değeri kaybolur.
    es, ms = config.env_sensitivity, config.maintenance_sensitivity
    env_mult = 1 + es * env_stress + (1 - es) * env_stress.mean()
    maint_mult = 1 + ms * maint_stress + (1 - ms) * maint_stress.mean()

    sigma = config.daily_noise_sigma
    history = np.empty((n, days))
    for day in range(days):
        noise = rng.lognormal(-sigma**2 / 2, sigma, n)  # ortalaması 1
        growth = rate * fragility * env_mult[:, day] * maint_mult[:, day] * (1 + h / 100.0) * noise
        h = np.minimum(100.0, h + growth)
        history[:, day] = h

    failed = history >= config.failure_level
    fail_day = np.where(failed.any(axis=1), failed.argmax(axis=1), -1)

    intervals = rng.integers(config.inspection_min_days, config.inspection_max_days + 1, n)
    inspections = []
    for i in range(n):
        first = int(rng.integers(0, intervals[i]))
        visits = range(first, days, int(intervals[i]))
        errors = rng.normal(0, config.inspection_noise, len(visits))
        inspections.append([(d, observed_severity(history[i, d], e)) for d, e in zip(visits, errors)])

    return SimRun(config, seed, typology, months0, temperature, humidity, history, fail_day, inspections)


def severity_at(run: SimRun, component: int, day: int):
    """`day` gününe kadarki son denetimde gözlenen şiddet; denetim yoksa None."""
    latest = None
    for visit_day, severity in run.inspections[component]:
        if visit_day > day:
            break
        latest = severity
    return latest


def _damage_inputs(severity) -> list:
    return [DamageInput(SIM_DAMAGE_TYPE, severity)] if severity else []


def _readings(run: SimRun, component: int, day: int, window_days: int) -> list:
    readings = []
    for d in range(max(0, day - window_days + 1), day + 1):
        base = START + timedelta(days=d)
        for slot, hour in enumerate(climate.READING_HOURS):
            readings.append(
                Reading(base.replace(hour=hour), float(run.temperature[d, slot]), float(run.humidity[component, d, slot]))
            )
    return readings


def assessment_days(config: SimConfig) -> range:
    return range(config.warmup_days, config.n_days - config.label_horizon + 1, config.assess_every)


def features(run: SimRun, params: RiskParams = DEFAULT_PARAMS) -> pd.DataFrame:
    """Her değerlendirme gününde, henüz bozulmamış her bileşen için D, E, T ve doğru cevap.

    D, E ve T uygulamanın kullandığı risk motoruyla hesaplanır. Ağırlıklar bu aşamada
    uygulanmaz; böylece aynı tablo farklı ağırlıklarla yeniden değerlendirilebilir.
    """
    config = run.config
    rows = []
    for day in assessment_days(config):
        as_of = START + timedelta(days=day, hours=23)
        for i in range(config.n_components):
            fail = int(run.fail_day[i])
            if fail != -1 and fail <= day:
                continue
            severity = severity_at(run, i, day)
            past = severity_at(run, i, day - params.trend_window_days)
            d = risk_engine.damage_score(_damage_inputs(severity), params)
            d_past = None if past is None else risk_engine.damage_score(_damage_inputs(past), params)
            env = risk_engine.environmental_score(_readings(run, i, day, params.env_window_days), as_of, params)
            months = run.months_since_maintenance0[i] + day / DAYS_PER_MONTH
            tim = risk_engine.temporal_score(d, d_past, months, params)
            ttf = fail - day if fail != -1 else np.inf
            rows.append(
                {
                    "seed": run.seed,
                    "day": day,
                    "component": i,
                    "typology": run.typology[i],
                    "D": d,
                    "E": env.value,
                    "T": tim.value,
                    "T_egilim": tim.parts["egilim"],
                    "T_bakim": tim.parts["bakim"],
                    "max_severity": severity or 0,
                    "H_true": run.h[i, day],
                    "ttf": ttf,
                    "fails_soon": ttf <= config.label_horizon,
                }
            )
    return pd.DataFrame(rows)


def chronic_score(frame: pd.DataFrame, w_d: float, w_e: float, w_t: float) -> pd.Series:
    """R_kronik'in tablo üzerinde vektörel hesabı (risk_engine.chronic_risk ile aynı formül)."""
    return w_d * frame["D"] + w_e * frame["E"] + w_t * frame["T"]
