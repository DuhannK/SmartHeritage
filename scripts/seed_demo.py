"""Diyarbakır Surları için SENTETİK örnek veri yükler.

Kullanım:
    python -m scripts.seed_demo            (veritabanı boşsa yükler)
    python -m scripts.seed_demo --reset    (tüm veriyi silip yeniden yükler)

Bileşen adları gerçektir; hasarlar, ölçümler, bakım kayıtları, yığma tipi atamaları ve
deprem senaryosu tamamen sentetiktir ve veritabanında "sentetik" olarak işaretlenir.
Gerçek saha ölçümü değildir.
"""
from __future__ import annotations

import random
import sys
from datetime import datetime, timedelta

from sqlalchemy import select

from app import models
from app.config import DEFAULT_PARAMS
from app.database import Base, SessionLocal, engine, init_db
from app.services import assessment, risk_engine
from app.services.seismic import ComponentSeismicInput, inspection_queue
from simulator import climate

HISTORY_DAYS = 540
SEED = 2026
NOTE = "Sentetik örnek veri; gerçek saha ölçümü değildir."

# ad, tür, yığma tipi, ek nem, hasarlar [(tür, [(gün önce, şiddet), ...])], bakımlar [(gün önce, tür)]
COMPONENTS = [
    ("Dağ Kapı", "kapı", "masif_tas", 0,
     [("yuzey_asinmasi", [(520, 2), (300, 2), (90, 3)]), ("renk_degisimi", [(400, 2), (60, 2)])],
     [(700, "restorasyon"), (200, "bakim")]),
    ("Urfa Kapı", "kapı", "masif_tas", 0,
     [("renk_degisimi", [(480, 1), (120, 2)])],
     [(150, "bakim")]),
    ("Mardin Kapı", "kapı", "basit_tas", 4,
     [("yapisal_catlak", [(500, 1), (330, 2), (150, 2), (40, 3)]), ("nem_rutubet", [(330, 2), (40, 3)])],
     [(900, "bakim")]),
    ("Yeni Kapı", "kapı", "basit_tas", 6,
     [("biyolojik_olusum", [(450, 1), (200, 2), (30, 2)])],
     [(320, "bakim")]),
    ("Yedi Kardeş Burcu", "burç", "masif_tas", 0,
     [("yuzey_asinmasi", [(510, 1), (100, 2)])],
     [(260, "bakim")]),
    ("Ulu Beden Burcu", "burç", "masif_tas", 2,
     [("malzeme_kaybi", [(470, 1), (250, 2), (70, 2)]), ("yuzey_asinmasi", [(470, 2), (70, 3)])],
     [(1100, "restorasyon")]),
    ("Keçi Burcu", "burç", "basit_tas", 8,
     [("yapisal_catlak", [(530, 2), (360, 2), (180, 3), (75, 3), (20, 4)]),
      ("malzeme_kaybi", [(360, 1), (180, 2), (20, 3)]),
      ("nem_rutubet", [(180, 3), (20, 4)])],
     []),
    ("Nur Burcu", "burç", "masif_tas", 0,
     [],
     [(45, "bakim")]),
    ("İçkale Duvar Segmenti", "duvar", "moloz_tas", 5,
     [("malzeme_kaybi", [(490, 2), (280, 3), (110, 3)]), ("biyolojik_olusum", [(280, 2), (110, 3)])],
     [(1500, "bakim")]),
    ("Dicle Yönü Duvar Segmenti", "duvar", "moloz_tas", 14,
     [("nem_rutubet", [(505, 2), (310, 3), (130, 3), (25, 4)]), ("biyolojik_olusum", [(310, 2), (25, 3)])],
     [(420, "bakim")]),
]


def has_data(db) -> bool:
    return db.scalar(select(models.Structure.id).limit(1)) is not None


def seed(db, now: datetime) -> models.Structure:
    rng = random.Random(SEED)
    structure = models.Structure(
        name="Diyarbakır Surları",
        location="Sur, Diyarbakır",
        latitude=37.911,
        longitude=40.238,
        period="Roma, Bizans, Artuklu, Osmanlı dönemleri",
        description=f"Bazalt taşından yapılmış kent surları. {NOTE}",
        materials="Bazalt taş, kireç harcı",
        scenario_intensity=8,
    )
    db.add(structure)

    for name, kind, typology, humidity_offset, damages, maintenance in COMPONENTS:
        component = models.Component(
            name=name,
            component_type=kind,
            masonry_typology=typology,
            description=f"Yığma tipi ataması sentetiktir. {NOTE}",
        )
        structure.components.append(component)

        for type_code, observations in damages:
            damage = models.Damage(type_code=type_code, description=NOTE, data_source="sentetik")
            for days_ago, severity in observations:
                damage.observations.append(
                    models.DamageObservation(
                        observed_at=now - timedelta(days=days_ago), severity=severity, phase="tani"
                    )
                )
            component.damages.append(damage)

        for days_ago, kind_of_work in maintenance:
            component.maintenance_records.append(
                models.MaintenanceRecord(
                    performed_at=now - timedelta(days=days_ago),
                    kind=kind_of_work,
                    description=NOTE,
                    materials_used="Kireç harcı" if kind_of_work == "restorasyon" else None,
                    phase="mudahale" if kind_of_work == "restorasyon" else "bakim",
                    data_source="sentetik",
                )
            )

        start = (now - timedelta(days=HISTORY_DAYS)).replace(minute=0, second=0, microsecond=0)
        for day in range(HISTORY_DAYS + 1):
            for hour in climate.READING_HOURS:
                moment = (start + timedelta(days=day)).replace(hour=hour)
                if moment > now:
                    continue
                component.measurements.append(
                    models.Measurement(
                        measured_at=moment,
                        temperature_c=climate.temperature(moment, rng),
                        humidity_pct=climate.humidity(moment, rng, humidity_offset),
                        source="simulator",
                        data_source="sentetik",
                    )
                )
    db.flush()

    # Sentetik senaryo depremi: 12 gün önce, şiddet VII
    occurred = now - timedelta(days=12)
    event = models.SeismicEvent(
        occurred_at=occurred, intensity=7, description=f"Senaryo depremi. {NOTE}", data_source="sentetik"
    )
    structure.seismic_events.append(event)
    inputs = [
        ComponentSeismicInput(
            c.id,
            DEFAULT_PARAMS.typology_vulnerability[c.masonry_typology],
            risk_engine.damage_score(assessment.damage_inputs(c, occurred)),
        )
        for c in structure.components
    ]
    by_id = {c.id: c for c in structure.components}
    for position, item in enumerate(inspection_queue(inputs, event.intensity)):
        flag = models.SeismicFlag(
            component_id=item.component_id,
            expected_mu_d=item.mu_d,
            status="bekliyor" if item.needs_inspection else "gerekmiyor",
        )
        if item.needs_inspection and position < 3:  # ilk üç bileşen denetlenmiş olsun
            flag.status = "denetlendi"
            flag.resolved_at = occurred + timedelta(days=2 + position)
            flag.note = NOTE
        event.flags.append(flag)
    db.flush()

    # Denetimde bulunan sentetik deprem hasarı
    wall = next(c for c in structure.components if c.name == "İçkale Duvar Segmenti")
    quake_damage = models.Damage(
        type_code="yapisal_catlak",
        description=f"Deprem sonrası denetimde tespit edildi. {NOTE}",
        seismic_event_id=event.id,
        data_source="sentetik",
    )
    quake_damage.observations.append(
        models.DamageObservation(observed_at=occurred + timedelta(days=2), severity=3, phase="tani")
    )
    wall.damages.append(quake_damage)

    for component in by_id.values():
        assessment.snapshot(db, component, now)
    return structure


def main() -> None:
    reset = "--reset" in sys.argv
    init_db()
    if reset:
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if has_data(db):
            print("Veritabanında kayıt var. Silip yeniden yüklemek için: python -m scripts.seed_demo --reset")
            return
        structure = seed(db, datetime.now())
        db.commit()
        measurements = sum(len(c.measurements) for c in structure.components)
        print(f"Yüklendi: 1 yapı, {len(structure.components)} bileşen, {measurements} ölçüm (tümü sentetik).")


if __name__ == "__main__":
    main()
