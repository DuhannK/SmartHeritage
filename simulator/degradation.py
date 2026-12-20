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

from app.config import DEFAULT_PARAMS, V1_PARAMS, RiskParams
from app.services import risk_engine
from app.services.risk_engine import DamageInput, Reading
from simulator import climate

START = datetime(2024, 1, 1)
PRE_DAYS = 365  # 0. günden önce üretilen iklim geçmişi (yıllık çevre penceresi için)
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
    temperature: np.ndarray         # (PRE_DAYS + gün, 4); 0. gün = indeks PRE_DAYS
    humidity: np.ndarray            # (n, PRE_DAYS + gün, 4)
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

    temperature, humidity = climate.generate(
        START - timedelta(days=PRE_DAYS), PRE_DAYS + days, humidity_offset, rng
    )

    # Günlük stres etkenleri (yalnızca simülasyon günleri)
    humid_share = (humidity[:, PRE_DAYS:] > DEFAULT_PARAMS.humidity_threshold_pct).mean(axis=2)  # (n, gün)
    flat = temperature[PRE_DAYS:].reshape(-1)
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


def readings(run: SimRun, component: int, day: int, window_days: int) -> list:
    """Bir bileşenin `day` gününe kadarki son `window_days` günlük ölçümleri (motorun girdisi)."""
    out = []
    for d in range(day - window_days + 1, day + 1):
        base = START + timedelta(days=d)
        k = d + PRE_DAYS
        for slot, hour in enumerate(climate.READING_HOURS):
            out.append(Reading(base.replace(hour=hour), float(run.temperature[k, slot]), float(run.humidity[component, k, slot])))
    return out


def as_of(day: int) -> datetime:
    return START + timedelta(days=day, hours=23)


class EnvCalculator:
    """risk_engine.environmental_score ile aynı formülün, tüm bileşenler için vektörel hesabı.

    365 günlük pencerede motoru her bileşen ve gün için ayrı çağırmak çok yavaş olduğu için
    kümülatif toplamlar kullanılır. Eşitlik tests/test_simulator.py içinde sınanır.
    """

    def __init__(self, run: SimRun, params: RiskParams):
        self.params = params
        temps = run.temperature.reshape(-1)                      # (G*4,)
        thaw = np.zeros(temps.shape, dtype=float)
        thaw[1:] = (temps[:-1] < 0) & (temps[1:] >= 0)           # k: (k-1, k) çifti
        self.thaw_cum = np.concatenate([[0.0], np.cumsum(thaw)])
        humid = (run.humidity > params.humidity_threshold_pct).reshape(run.humidity.shape[0], -1)
        self.humid_cum = np.concatenate([np.zeros((humid.shape[0], 1)), np.cumsum(humid, axis=1)], axis=1)
        daily_range = run.temperature.max(axis=1) - run.temperature.min(axis=1)
        self.range_cum = np.concatenate([[0.0], np.cumsum(daily_range)])
        self.per_day = run.temperature.shape[1]

    def scores(self, day: int) -> np.ndarray:
        p = self.params
        first_day = day - p.env_window_days + 1 + PRE_DAYS
        last_day = day + PRE_DAYS
        lo, hi = first_day * self.per_day, (last_day + 1) * self.per_day  # okuma indeksleri [lo, hi)
        n_read = hi - lo
        nem = 100.0 * (self.humid_cum[:, hi] - self.humid_cum[:, lo]) / n_read
        cycles = self.thaw_cum[hi] - self.thaw_cum[lo + 1]           # pencere içindeki çiftler
        donma = min(100.0, 100.0 * cycles / p.freeze_thaw_max_cycles)
        mean_range = (self.range_cum[last_day + 1] - self.range_cum[first_day]) / (last_day - first_day + 1)
        termal = min(100.0, 100.0 * mean_range / p.thermal_max_range_c)
        return p.w_humidity * nem + p.w_freeze_thaw * donma + p.w_thermal * termal


def assessment_days(config: SimConfig) -> range:
    return range(config.warmup_days, config.n_days - config.label_horizon + 1, config.assess_every)


def _trend_v1(d: float, d_past, params: RiskParams = V1_PARAMS) -> float:
    """v1 eğilimi: son 90 gündeki artış, +30 puan = 100 (karşılaştırma için korunur)."""
    if d_past is None:
        return 0.0
    return float(np.clip(100.0 * (d - d_past) / 30.0, 0, 100))


def features(run: SimRun, params: RiskParams = DEFAULT_PARAMS) -> pd.DataFrame:
    """Her değerlendirme gününde, henüz bozulmamış her bileşen için v1 ve v2 alt puanları.

    D ve v2'nin T'si uygulamanın risk motoruyla, E ise motorla aynı formülün vektörel
    sürümüyle hesaplanır. Ağırlıklar bu aşamada uygulanmaz; böylece aynı tablo farklı
    ağırlıklarla yeniden değerlendirilebilir.
    """
    config = run.config
    env_v2, env_v1 = EnvCalculator(run, params), EnvCalculator(run, V1_PARAMS)
    rows = []
    for day in assessment_days(config):
        e2, e1 = env_v2.scores(day), env_v1.scores(day)
        for i in range(config.n_components):
            fail = int(run.fail_day[i])
            if fail != -1 and fail <= day:
                continue
            visits = [(d, sev) for d, sev in run.inspections[i] if d <= day]
            severity = visits[-1][1] if visits else None
            d = risk_engine.damage_score(_damage_inputs(severity), params)
            months = run.months_since_maintenance0[i] + day / DAYS_PER_MONTH

            # v2: yıllık artış hızı (en fazla 3 yıl geriye, ya da ilk denetimden bu yana)
            if visits:
                base_day = max(visits[0][0], day - params.trend_window_days)
                base_sev = severity_at(run, i, base_day)
                d_base = risk_engine.damage_score(_damage_inputs(base_sev), params)
                tim = risk_engine.temporal_score(d, d_base, day - base_day, months, params)
            else:
                tim = risk_engine.temporal_score(d, None, None, months, params)

            # v1: son 90 gündeki artış
            past = severity_at(run, i, day - 90)
            d_past = None if past is None else risk_engine.damage_score(_damage_inputs(past), params)
            trend_v1 = _trend_v1(d, d_past)

            ttf = fail - day if fail != -1 else np.inf
            rows.append(
                {
                    "seed": run.seed,
                    "day": day,
                    "component": i,
                    "typology": run.typology[i],
                    "D": d,
                    "E": float(e2[i]),
                    "T": tim.value,
                    "T_egilim": tim.parts["egilim"],
                    "T_bakim": tim.parts["bakim"],
                    "E_v1": float(e1[i]),
                    "T_v1": 0.6 * trend_v1 + 0.4 * tim.parts["bakim"],
                    "T_egilim_v1": trend_v1,
                    "max_severity": severity or 0,
                    "H_true": run.h[i, day],
                    "ttf": ttf,
                    "fails_soon": ttf <= config.label_horizon,
                }
            )
    return pd.DataFrame(rows)


def chronic_score(frame: pd.DataFrame, w_d: float, w_e: float, w_t: float, version: str = "v2") -> pd.Series:
    """Ana (kronik) riskin tablo üzerinde vektörel hesabı (risk_engine.chronic_risk ile aynı)."""
    if version == "v1":
        return w_d * frame["D"] + w_e * frame["E_v1"] + w_t * frame["T_v1"]
    return w_d * frame["D"] + w_e * frame["E"] + w_t * frame["T"]
