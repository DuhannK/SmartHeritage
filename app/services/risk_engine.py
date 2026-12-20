"""Risk motoru: D, E, T, ana (kronik) risk, deprem senaryosu riski ve sınıflandırma.

Bu modül veritabanına dokunmaz; yalnızca saf fonksiyonlar içerir. API de simülatör de
aynı fonksiyonları çağırır, böylece uygulama ile deneyler arasında fark oluşmaz.

Tanımların tamamı: proje dokümanı "02-risk-algoritmasi".
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Iterable, Optional, Sequence

from app.config import DEFAULT_PARAMS, RISK_CLASSES, RiskParams
from app.services.seismic import seismic_score

# Veri eksikliği ve kural işaretleri
FLAG_NO_ENV_DATA = "cevresel_veri_yok"
FLAG_PARTIAL_ENV_DATA = "cevresel_veri_eksik"
FLAG_NO_TREND_DATA = "egilim_verisi_yetersiz"
FLAG_NO_MAINTENANCE = "bakim_kaydi_yok"
FLAG_NO_SEISMIC_SCENARIO = "sismik_senaryo_yok"
FLAG_SEVERITY_GUARD = "siddet_koruma_kurali"
FLAG_COLLAPSE = "agir_yapisal_hasar"
FLAG_SEISMIC_DOMINANT = "deprem_senaryosu_baskin"


@dataclass(frozen=True)
class DamageInput:
    type_code: str
    severity: int  # 1–5


@dataclass(frozen=True)
class Reading:
    timestamp: datetime
    temperature_c: Optional[float] = None
    humidity_pct: Optional[float] = None


@dataclass(frozen=True)
class EnvResult:
    value: Optional[float]  # hiç ölçüm yoksa None
    parts: dict  # {"nem": .., "donma": .., "termal": ..}; eksik olan None
    flags: tuple[str, ...] = ()


@dataclass(frozen=True)
class TimeResult:
    value: float
    parts: dict  # {"egilim": .., "bakim": ..}
    flags: tuple[str, ...] = ()


@dataclass(frozen=True)
class RiskResult:
    d: float
    e: Optional[float]
    t: float
    r: float  # ana risk puanı (kronik risk), 0–100; bakım önceliği ve sınıf bundan
    risk_class: str
    contributions: dict  # {"hasar": .., "cevre": .., "zaman": ..} ana puana katkılar
    e_parts: dict
    t_parts: dict
    s: float  # deprem senaryosu riski, 0–100 (senaryo yoksa 0)
    mu_d: Optional[float]  # senaryo depreminde beklenen hasar derecesi (0–5)
    scenario_intensity: Optional[float]
    r_combined: float  # kronik ve deprem riskinin birleşimi, 0–100
    combined_class: str
    flags: tuple[str, ...]
    params_version: str = field(default="v2")


def _clamp(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


# ---------------------------------------------------------------- D: hasar puanı


def damage_item_score(damage: DamageInput, params: RiskParams = DEFAULT_PARAMS) -> float:
    """Tek bir hasarın puanı: 20 × şiddet × tür ağırlığı (0–100)."""
    if not 1 <= damage.severity <= 5:
        raise ValueError("Hasar şiddeti 1 ile 5 arasında olmalıdır.")
    try:
        weight = params.damage_weights[damage.type_code]
    except KeyError:
        raise ValueError(f"Bilinmeyen hasar türü: {damage.type_code}") from None
    return 20.0 * damage.severity * weight


def damage_score(
    damages: Iterable[DamageInput], params: RiskParams = DEFAULT_PARAMS
) -> float:
    """Bileşenin hasar puanı: D = 100 × (1 − ∏(1 − dᵢ/100)).

    En büyük hasardan küçük olamaz, her yeni hasarla artar, 100'ü aşmaz.
    """
    remaining = 1.0
    for dmg in damages:
        remaining *= 1.0 - damage_item_score(dmg, params) / 100.0
    return 100.0 * (1.0 - remaining)


# ------------------------------------------------------------- E: çevresel puan


def _humidity_part(readings: Sequence[Reading], params: RiskParams) -> Optional[float]:
    values = [r.humidity_pct for r in readings if r.humidity_pct is not None]
    if not values:
        return None
    above = sum(1 for h in values if h > params.humidity_threshold_pct)
    return 100.0 * above / len(values)


def count_freeze_thaw_cycles(readings: Sequence[Reading]) -> Optional[int]:
    """0 °C'nin altından 0 °C ve üstüne her geçiş bir donma-çözülme döngüsüdür."""
    temps = [r.temperature_c for r in readings if r.temperature_c is not None]
    if not temps:
        return None
    cycles = 0
    frozen = temps[0] < 0
    for t in temps[1:]:
        if frozen and t >= 0:
            cycles += 1
        frozen = t < 0
    return cycles


def _thermal_part(readings: Sequence[Reading], params: RiskParams) -> Optional[float]:
    by_day: dict = defaultdict(list)
    for r in readings:
        if r.temperature_c is not None:
            by_day[r.timestamp.date()].append(r.temperature_c)
    ranges = [max(v) - min(v) for v in by_day.values() if len(v) >= 2]
    if not ranges:
        return None
    mean_range = sum(ranges) / len(ranges)
    return _clamp(100.0 * mean_range / params.thermal_max_range_c)


def environmental_score(
    readings: Iterable[Reading], as_of: datetime, params: RiskParams = DEFAULT_PARAMS
) -> EnvResult:
    """Son `env_window_days` günün ölçümlerinden çevresel puan.

    Eksik alt puan dışarıda bırakılır ve ağırlıklar yeniden ölçeklenir.
    """
    start = as_of - timedelta(days=params.env_window_days)
    window = sorted(
        (r for r in readings if start < r.timestamp <= as_of), key=lambda r: r.timestamp
    )

    cycles = count_freeze_thaw_cycles(window)
    parts = {
        "nem": _humidity_part(window, params),
        "donma": None
        if cycles is None
        else _clamp(100.0 * cycles / params.freeze_thaw_max_cycles),
        "termal": _thermal_part(window, params),
    }
    weights = {
        "nem": params.w_humidity,
        "donma": params.w_freeze_thaw,
        "termal": params.w_thermal,
    }
    available = {k: v for k, v in parts.items() if v is not None}
    if not available:
        return EnvResult(None, parts, (FLAG_NO_ENV_DATA,))

    total_w = sum(weights[k] for k in available)
    value = sum(weights[k] * v for k, v in available.items()) / total_w
    flags = (FLAG_PARTIAL_ENV_DATA,) if len(available) < len(parts) else ()
    return EnvResult(value, parts, flags)


# ------------------------------------------------------------- T: zamansal puan


def temporal_score(
    d_now: float,
    d_base: Optional[float],
    elapsed_days: Optional[float],
    months_since_maintenance: Optional[float],
    params: RiskParams = DEFAULT_PARAMS,
) -> TimeResult:
    """Zamansal puan: T = w_trend × Eğilim + w_maintenance × Bakım.

    Eğilim = hasar puanının yıllık artış hızı: (D_şimdi − D_başlangıç) / geçen yıl.
    d_base: karşılaştırma anındaki hasar puanı (en fazla `trend_window_days` önce, ya da
    ilk gözlem anı); elapsed_days: o andan bu yana geçen gün. Geçmiş `trend_min_days`
    günden kısaysa eğilim hesaplanmaz ve işaretlenir.
    months_since_maintenance: hiç bakım kaydı yoksa None.
    """
    flags = []
    if d_now <= 0 and d_base is None:
        trend = 0.0  # hiç hasar kaydı yok: izlenecek bir artış da yok
    elif d_base is None or elapsed_days is None or elapsed_days < params.trend_min_days:
        trend = 0.0
        flags.append(FLAG_NO_TREND_DATA)
    else:
        rate_per_year = (d_now - d_base) * 365.0 / elapsed_days
        trend = _clamp(100.0 * rate_per_year / params.trend_max_rate_per_year)

    if months_since_maintenance is None:
        maintenance = 100.0
        flags.append(FLAG_NO_MAINTENANCE)
    else:
        if months_since_maintenance < 0:
            raise ValueError("Bakımdan beri geçen süre negatif olamaz.")
        maintenance = _clamp(
            100.0 * months_since_maintenance / params.maintenance_max_months
        )

    value = params.w_trend * trend + params.w_maintenance * maintenance
    return TimeResult(value, {"egilim": trend, "bakim": maintenance}, tuple(flags))


# ------------------------------------------------------ birleştirme ve sınıflar


def chronic_risk(
    d: float, e: Optional[float], t: float, params: RiskParams = DEFAULT_PARAMS
) -> tuple[float, dict]:
    """R_kronik = w_d·D + w_e·E + w_t·T ve her faktörün katkısı.

    E hesaplanamadıysa (None) D ve T ağırlıkları yeniden ölçeklenir.
    """
    if e is None:
        total = params.w_damage + params.w_time
        contributions = {
            "hasar": params.w_damage / total * d,
            "cevre": 0.0,
            "zaman": params.w_time / total * t,
        }
    else:
        contributions = {
            "hasar": params.w_damage * d,
            "cevre": params.w_env * e,
            "zaman": params.w_time * t,
        }
    return sum(contributions.values()), contributions


def combined_risk(r_chronic: float, s: float) -> float:
    """Kronik ve deprem riskinin Öklid normu, 0–100'e kırpılmış (Sevieri vd., 2020)."""
    return min(100.0, math.hypot(r_chronic, s))


def _class_rank(name: str) -> int:
    return [c[0] for c in RISK_CLASSES].index(name)


def score_class(r: float) -> str:
    return next(c for c, lower in RISK_CLASSES if r >= lower)


def classify(
    r: float, damages: Sequence[DamageInput] = (), params: RiskParams = DEFAULT_PARAMS
) -> tuple[str, list[str]]:
    """Risk sınıfı ve devreye giren kurallar.

    - Tek başına `collapse_item_score` puana ulaşan hasar (ör. şiddet 5 yapısal çatlak)
      sınıfı "Kritik" yapar.
    - Yapısal türde (`severity_guard_types`) şiddeti `severity_guard_level` olan hasar
      sınıfı en az `severity_guard_min_class` yapar.
    """
    name = score_class(r)
    rules = []
    if any(damage_item_score(dmg, params) >= params.collapse_item_score for dmg in damages):
        if name != "Kritik":
            rules.append(FLAG_COLLAPSE)
        return "Kritik", rules
    guard = params.severity_guard_enabled and any(
        dmg.severity >= params.severity_guard_level and dmg.type_code in params.severity_guard_types
        for dmg in damages
    )
    if guard and _class_rank(name) > _class_rank(params.severity_guard_min_class):
        return params.severity_guard_min_class, [FLAG_SEVERITY_GUARD]
    return name, rules


def assess(
    damages: Sequence[DamageInput],
    readings: Iterable[Reading],
    as_of: datetime,
    d_base: Optional[float],
    elapsed_days: Optional[float],
    months_since_maintenance: Optional[float],
    base_vulnerability: float,
    scenario_intensity: Optional[float],
    params: RiskParams = DEFAULT_PARAMS,
) -> RiskResult:
    """Bir bileşenin `as_of` anındaki tam risk değerlendirmesi."""
    d = damage_score(damages, params)
    env = environmental_score(readings, as_of, params)
    tim = temporal_score(d, d_base, elapsed_days, months_since_maintenance, params)
    r, contributions = chronic_risk(d, env.value, tim.value, params)
    risk_class, rules = classify(r, damages, params)

    s, mu_d = seismic_score(scenario_intensity, base_vulnerability, d, params)
    r_combined = combined_risk(r, s)
    combined_class, _ = classify(r_combined, damages, params)

    flags = list(env.flags) + list(tim.flags) + rules
    if scenario_intensity is None:
        flags.append(FLAG_NO_SEISMIC_SCENARIO)
    elif s > r:
        flags.append(FLAG_SEISMIC_DOMINANT)

    return RiskResult(
        d=d,
        e=env.value,
        t=tim.value,
        r=r,
        risk_class=risk_class,
        contributions=contributions,
        e_parts=env.parts,
        t_parts=tim.parts,
        s=s,
        mu_d=mu_d,
        scenario_intensity=scenario_intensity,
        r_combined=r_combined,
        combined_class=combined_class,
        flags=tuple(flags),
        params_version=params.version,
    )
