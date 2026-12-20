"""Veritabanı kayıtlarını risk motoruna bağlayan katman.

Risk motoru (risk_engine, seismic) veritabanını bilmez; bu modül kayıtları okuyup
motorun beklediği sade girdilere çevirir ve sonucu saklar.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models
from app.config import DEFAULT_PARAMS, RISK_CLASSES, RiskParams
from app.services import risk_engine
from app.services.explain import RECOMMENDATIONS, build_explanation
from app.services.risk_engine import DamageInput, Reading, RiskResult

DAYS_PER_MONTH = 30.44
MAINTENANCE_KINDS = ("bakim", "restorasyon")  # "denetim" bakım sayılmaz


def damage_inputs(component: models.Component, as_of: datetime) -> list[DamageInput]:
    """`as_of` anında aktif olan hasarlar, her biri o andaki son gözlem şiddetiyle."""
    result = []
    for damage in component.damages:
        if damage.status == "onarildi" and damage.repaired_at and damage.repaired_at <= as_of:
            continue
        seen = [o for o in damage.observations if o.observed_at <= as_of]
        if seen:
            latest = max(seen, key=lambda o: o.observed_at)
            result.append(DamageInput(damage.type_code, latest.severity))
    return result


def trend_baseline(
    component: models.Component, as_of: datetime, params: RiskParams
) -> tuple[Optional[float], Optional[float]]:
    """Yıllık artış hızı için karşılaştırma noktası: (o andaki hasar puanı, geçen gün).

    Karşılaştırma anı = en fazla `trend_window_days` önce, gözlem geçmişi daha kısaysa
    ilk gözlemin yapıldığı an. Hiç gözlem yoksa (None, None).
    """
    first = min(
        (o.observed_at for dmg in component.damages for o in dmg.observations if o.observed_at <= as_of),
        default=None,
    )
    if first is None:
        return None, None
    base = max(first, as_of - timedelta(days=params.trend_window_days))
    elapsed = (as_of - base).total_seconds() / 86400.0
    return risk_engine.damage_score(damage_inputs(component, base), params), elapsed


def months_since_maintenance(component: models.Component, as_of: datetime) -> Optional[float]:
    dates = [
        m.performed_at
        for m in component.maintenance_records
        if m.kind in MAINTENANCE_KINDS and m.performed_at <= as_of
    ]
    if not dates:
        return None
    return (as_of - max(dates)).days / DAYS_PER_MONTH


def window_readings(
    db: Session, component_id: int, as_of: datetime, params: RiskParams
) -> list[Reading]:
    start = as_of - timedelta(days=params.env_window_days)
    rows = db.execute(
        select(
            models.Measurement.measured_at,
            models.Measurement.temperature_c,
            models.Measurement.humidity_pct,
        ).where(
            models.Measurement.component_id == component_id,
            models.Measurement.measured_at > start,
            models.Measurement.measured_at <= as_of,
        )
    ).all()
    return [Reading(*row) for row in rows]


def compute(
    db: Session,
    component: models.Component,
    as_of: Optional[datetime] = None,
    params: RiskParams = DEFAULT_PARAMS,
    scenario_intensity: Optional[float] = None,
) -> tuple[RiskResult, str]:
    """Bileşenin `as_of` anındaki risk sonucu ve açıklama metni.

    scenario_intensity verilirse yapının kayıtlı senaryo şiddeti yerine o kullanılır
    ("ne olur?" denemesi; hiçbir şey kaydedilmez).
    """
    as_of = as_of or datetime.now()
    intensity = scenario_intensity if scenario_intensity is not None else component.structure.scenario_intensity
    d_base, elapsed = trend_baseline(component, as_of, params)
    result = risk_engine.assess(
        damages=damage_inputs(component, as_of),
        readings=window_readings(db, component.id, as_of, params),
        as_of=as_of,
        d_base=d_base,
        elapsed_days=elapsed,
        months_since_maintenance=months_since_maintenance(component, as_of),
        base_vulnerability=params.typology_vulnerability[component.masonry_typology],
        scenario_intensity=intensity,
        params=params,
    )
    return result, build_explanation(result)


def to_dict(component_id: int, as_of: datetime, result: RiskResult, explanation: str) -> dict:
    return {
        "component_id": component_id,
        "as_of": as_of,
        "d": result.d,
        "e": result.e,
        "t": result.t,
        "r": result.r,
        "risk_class": result.risk_class,
        "contributions": result.contributions,
        "e_parts": result.e_parts,
        "t_parts": result.t_parts,
        "s": result.s,
        "mu_d": result.mu_d,
        "scenario_intensity": result.scenario_intensity,
        "r_combined": result.r_combined,
        "combined_class": result.combined_class,
        "flags": list(result.flags),
        "explanation": explanation,
        "params_version": result.params_version,
    }


def snapshot(db: Session, component: models.Component, as_of: Optional[datetime] = None) -> None:
    """Güncel riski hesaplayıp günün kaydı olarak saklar (varsa günceller)."""
    as_of = as_of or datetime.now()
    db.flush()
    db.refresh(component)
    result, explanation = compute(db, component, as_of)
    row = db.execute(
        select(models.RiskAssessment).where(
            models.RiskAssessment.component_id == component.id,
            models.RiskAssessment.assessed_on == as_of.date(),
        )
    ).scalar_one_or_none()
    if row is None:
        row = models.RiskAssessment(component_id=component.id, assessed_on=as_of.date())
        db.add(row)
    row.as_of = as_of
    row.d, row.e, row.t, row.r = result.d, result.e, result.t, result.r
    row.risk_class = result.risk_class
    row.s, row.r_combined, row.combined_class = result.s, result.r_combined, result.combined_class
    row.details = {
        "contributions": result.contributions,
        "e_parts": result.e_parts,
        "t_parts": result.t_parts,
        "flags": list(result.flags),
        "mu_d": result.mu_d,
    }
    row.explanation = explanation
    row.params_version = result.params_version


def has_pending_flag(component: models.Component) -> bool:
    return any(f.status == "bekliyor" for f in component.seismic_flags)


def priorities(
    db: Session,
    components: list[models.Component],
    as_of: Optional[datetime] = None,
    scenario_intensity: Optional[float] = None,
    order: Optional[str] = None,
) -> list[dict]:
    """Bileşenleri bakım önceliğine göre sıralar.

    order: "kronik" (varsayılan) ana risk puanına, "birlesik" deprem senaryosu dahil
    puana göre sıralar. scenario_intensity verilirse varsayılan sıra "birlesik" olur.
    """
    as_of = as_of or datetime.now()
    order = order or ("birlesik" if scenario_intensity is not None else "kronik")
    items = []
    for component in components:
        result, _ = compute(db, component, as_of, scenario_intensity=scenario_intensity)
        items.append(
            {
                "structure_id": component.structure_id,
                "structure_name": component.structure.name,
                "component_id": component.id,
                "component_name": component.name,
                "component_type": component.component_type,
                "r": result.r,
                "risk_class": result.risk_class,
                "d": result.d,
                "e": result.e,
                "t": result.t,
                "s": result.s,
                "mu_d": result.mu_d,
                "r_combined": result.r_combined,
                "combined_class": result.combined_class,
                "pending_seismic_inspection": has_pending_flag(component),
                "recommendation": RECOMMENDATIONS[
                    result.combined_class if order == "birlesik" else result.risk_class
                ],
            }
        )
    key = "r_combined" if order == "birlesik" else "r"
    items.sort(key=lambda i: (-i[key], -i["r"], i["component_id"]))
    for rank, item in enumerate(items, start=1):
        item["rank"] = rank
    return items


def structure_summary(db: Session, structure: models.Structure, as_of: Optional[datetime] = None) -> dict:
    """Yapılar arası karşılaştırma için tek satırlık özet."""
    as_of = as_of or datetime.now()
    items = priorities(db, structure.components, as_of)
    counts = {name: 0 for name, _ in RISK_CLASSES}
    for item in items:
        counts[item["risk_class"]] += 1
    scores = [i["r"] for i in items]
    return {
        "structure_id": structure.id,
        "structure_name": structure.name,
        "location": structure.location,
        "scenario_intensity": structure.scenario_intensity,
        "component_count": len(items),
        "max_r": max(scores, default=0.0),
        "mean_r": sum(scores) / len(scores) if scores else 0.0,
        "max_r_combined": max((i["r_combined"] for i in items), default=0.0),
        "top_component": items[0]["component_name"] if items else None,
        "class_counts": counts,
        "urgent_count": counts["Kritik"] + counts["Yüksek"],
        "active_damage_count": sum(len(damage_inputs(c, as_of)) for c in structure.components),
        "pending_seismic_inspections": sum(i["pending_seismic_inspection"] for i in items),
    }
