"""Beş tarihî yapı için SENTETİK örnek veri yükler.

Yapılar: Diyarbakır Surları, Diyarbakır Ulu Camii, Dicle (On Gözlü) Köprüsü, Hasan Paşa Hanı
(Diyarbakır) ve Kasımiye Medresesi (Mardin). Her yapıya temsilî bir çizim, ağır hasarlara
(şiddet 3 ve üzeri) temsilî hasar görselleri eklenir (`scripts/demo_images/`); bunlar gerçek
fotoğraf değildir ve "sentetik" olarak işaretlenir.

Kullanım:
    python -m scripts.seed_demo            (veritabanı boşsa yükler)
    python -m scripts.seed_demo --reset    (tüm veriyi silip yeniden yükler)

Yapı ve bileşen adları gerçektir; hasarlar, ölçümler, bakım kayıtları, yığma tipi
atamaları ve deprem senaryosu tamamen sentetiktir ve veritabanında "sentetik" olarak
işaretlenir. Gerçek saha ölçümü değildir.
"""
from __future__ import annotations

import random
import shutil
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from app import models
from app.config import DEFAULT_PARAMS
from app.database import Base, SessionLocal, engine, init_db
from app.services import assessment, risk_engine
from app.services.seismic import ComponentSeismicInput, inspection_queue
from simulator import climate

IMAGE_DIR = Path(__file__).resolve().parent / "demo_images"
PHOTO_MIN_SEVERITY = 3  # bu şiddete ulaşmış hasarlara temsilî hasar görseli eklenir
HISTORY_DAYS = 540
SEED = 2026
NOTE = "Sentetik örnek veri; gerçek saha ölçümü değildir."

# ad, tür, yığma tipi, ek nem, hasarlar [(tür, [(gün önce, şiddet), ...])], bakımlar [(gün önce, tür)]
WALL_COMPONENTS = [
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


MOSQUE_COMPONENTS = [
    ("Minare", "minare", "basit_tas", 0,
     [("yapisal_catlak", [(400, 1), (200, 2), (30, 2)]), ("yuzey_asinmasi", [(400, 2)])],
     [(800, "restorasyon")]),
    ("Harim cephesi", "cephe", "masif_tas", 0,
     [("renk_degisimi", [(300, 1), (60, 2)])],
     [(100, "bakim")]),
    ("Avlu revakları", "revak", "basit_tas", 6,
     [("nem_rutubet", [(450, 2), (240, 3), (50, 3)]), ("biyolojik_olusum", [(240, 1), (50, 2)])],
     [(600, "bakim")]),
    ("Doğu avlu cephesi", "cephe", "masif_tas", 2,
     [("yuzey_asinmasi", [(350, 1)])],
     [(200, "bakim")]),
    ("Şadırvan", "diğer", "basit_tas", 12,
     [("nem_rutubet", [(500, 2), (300, 3), (90, 4)]), ("malzeme_kaybi", [(300, 2), (90, 3)])],
     []),
]

BRIDGE_COMPONENTS = [
    ("Birinci göz (kuzey)", "kemer", "masif_tas", 14,
     [("nem_rutubet", [(500, 2), (260, 3), (60, 3)]), ("biyolojik_olusum", [(400, 2), (120, 3)])],
     [(700, "bakim")]),
    ("Orta göz (beşinci)", "kemer", "masif_tas", 18,
     [("yapisal_catlak", [(520, 1), (300, 2), (100, 3), (25, 3)]), ("nem_rutubet", [(300, 2)])],
     [(1300, "restorasyon")]),
    ("Orta ayak ve sel yaranı", "ayak", "masif_tas", 22,
     [("malzeme_kaybi", [(480, 2), (240, 3), (45, 4)]), ("biyolojik_olusum", [(300, 2)])],
     []),
    ("Güney ayakları", "ayak", "moloz_tas", 20,
     [("malzeme_kaybi", [(450, 1), (200, 2)]), ("nem_rutubet", [(450, 2), (150, 3)])],
     [(900, "bakim")]),
    ("Tabliye ve korkuluk", "tabliye", "basit_tas", 4,
     [("yuzey_asinmasi", [(500, 2), (220, 3), (30, 3)]), ("renk_degisimi", [(300, 1)])],
     [(240, "bakim")]),
    ("Kitabe ve güney cephe", "cephe", "masif_tas", 8,
     [("renk_degisimi", [(420, 1), (90, 2)]), ("yuzey_asinmasi", [(420, 1)])],
     [(180, "bakim")]),
]

HAN_COMPONENTS = [
    ("Kuzey taç kapı", "kapı", "masif_tas", 0,
     [("renk_degisimi", [(400, 2), (120, 2)]), ("yuzey_asinmasi", [(400, 1), (150, 2)])],
     [(300, "restorasyon")]),
    ("Avlu revakları (alt kat)", "revak", "basit_tas", 6,
     [("nem_rutubet", [(460, 2), (210, 3)]), ("biyolojik_olusum", [(210, 1)])],
     [(500, "bakim")]),
    ("Üst kat odaları", "oda", "basit_tas", 2,
     [("yapisal_catlak", [(380, 1), (160, 2)])],
     [(650, "bakim")]),
    ("Dükkân kemerleri", "kemer", "masif_tas", 0,
     [("yuzey_asinmasi", [(350, 2)]), ("renk_degisimi", [(350, 2)])],
     [(90, "bakim")]),
    ("Dam örtüsü", "çatı", "basit_tas", 10,
     [("nem_rutubet", [(500, 2), (300, 3), (70, 4)]), ("malzeme_kaybi", [(300, 2), (70, 2)])],
     []),
    ("Batı cephesi", "cephe", "masif_tas", 0,
     [("renk_degisimi", [(320, 1)])],
     [(400, "bakim")]),
]

MEDRESE_COMPONENTS = [
    ("Ana eyvan (selsebilli)", "eyvan", "masif_tas", 6,
     [("yuzey_asinmasi", [(500, 2), (260, 3), (40, 3)]), ("nem_rutubet", [(260, 2), (40, 3)])],
     [(800, "restorasyon")]),
    ("Doğu kubbesi", "kubbe", "basit_tas", 0,
     [("yapisal_catlak", [(450, 1), (230, 2), (60, 3)])],
     [(1100, "bakim")]),
    ("Türbe kubbesi (dilimli)", "kubbe", "basit_tas", 0,
     [("renk_degisimi", [(380, 1), (100, 2)])],
     [(400, "bakim")]),
    ("Avlu revakları", "revak", "basit_tas", 4,
     [("yuzey_asinmasi", [(420, 2), (200, 2)]), ("biyolojik_olusum", [(200, 1)])],
     [(350, "bakim")]),
    ("Taç kapı", "kapı", "masif_tas", 0,
     [("yuzey_asinmasi", [(480, 2), (220, 3), (80, 4)]), ("renk_degisimi", [(300, 2)])],
     []),
    ("Havuz ve su kanalları", "diğer", "basit_tas", 16,
     [("nem_rutubet", [(500, 3), (250, 3), (50, 4)]), ("biyolojik_olusum", [(400, 2), (100, 3)]),
      ("malzeme_kaybi", [(150, 2)])],
     [(900, "bakim")]),
]

# Yapı bilgileri yayımlanmış kaynaklardan (kaynakça: README "Örnek veri"); kalan her şey sentetik.
STRUCTURES = [
    {
        "fields": {
            "name": "Diyarbakır Surları",
            "location": "Sur, Diyarbakır",
            "latitude": 37.911,
            "longitude": 40.238,
            "period": "Roma, Bizans, Artuklu, Osmanlı dönemleri",
            "description": f"Bazalt taşından yapılmış kent surları. {NOTE}",
            "materials": "Bazalt taş, kireç harcı",
            "scenario_intensity": 8,
        },
        "components": WALL_COMPONENTS,
        "event_intensity": 7,
        "event_damaged": ["İçkale Duvar Segmenti"],
        "image": "yapi_surlar.png",
    },
    {
        "fields": {
            "name": "Diyarbakır Ulu Camii",
            "location": "Sur, Diyarbakır",
            "latitude": 37.910,
            "longitude": 40.236,
            "period": "Selçuklu dönemi (11. yüzyıl) ve sonraki onarımlar",
            "description": f"Avlulu, minareli tarihî cami. {NOTE}",
            "materials": "Bazalt taş, kireç harcı",
            "scenario_intensity": 8,
        },
        "components": MOSQUE_COMPONENTS,
        "event_intensity": 7,
        "event_damaged": ["Minare"],
        "image": "yapi_ulu_camii.png",
    },
    {
        "fields": {
            "name": "Dicle (On Gözlü) Köprüsü",
            "location": "Dicle Nehri, Sur, Diyarbakır",
            "latitude": 37.887,
            "longitude": 40.229,
            "period": "Mervani dönemi, 1065 (kitabeye göre)",
            "description": f"On gözlü, yaklaşık 178 m uzunluğunda kemerli taş köprü. Ayaklar nehir suyuna ve sel "
                           f"taşkınlarına açıktır. {NOTE}",
            "materials": "Kesme bazalt taş, kireç harçlı moloz dolgu",
            "scenario_intensity": 8,
        },
        "components": BRIDGE_COMPONENTS,
        "event_intensity": 7,
        "event_damaged": ["Güney ayakları"],
        "image": "yapi_dicle_koprusu.png",
    },
    {
        "fields": {
            "name": "Hasan Paşa Hanı",
            "location": "Sur, Diyarbakır (Ulu Camii karşısı)",
            "latitude": 37.9127,
            "longitude": 40.2372,
            "period": "Osmanlı dönemi, 1572–1575",
            "description": f"Avlulu, iki katlı şehir içi hanı; bugün çarşı ve kafe olarak kullanılıyor. {NOTE}",
            "materials": "Bazalt ve açık renkli kesme taş (alacalı sıralar), kireç harcı",
            "scenario_intensity": 8,
        },
        "components": HAN_COMPONENTS,
        "event_intensity": 7,
        "event_damaged": ["Üst kat odaları"],
        "image": "yapi_hasan_pasa_hani.png",
    },
    {
        "fields": {
            "name": "Kasımiye Medresesi",
            "location": "Artuklu, Mardin",
            "latitude": 37.306,
            "longitude": 40.722,
            "period": "Artuklu döneminde başlandı, Akkoyunlu döneminde (15. yüzyıl) tamamlandı",
            "description": f"İki katlı, revaklı avlulu medrese; büyük eyvan, önünde havuz ve dilimli kubbeli türbe. "
                           f"Kalker taşı yüzey aşınmasına duyarlıdır. {NOTE}",
            "materials": "Mardin kalker taşı, kireç harcı",
            "scenario_intensity": 7,
        },
        "components": MEDRESE_COMPONENTS,
        "event_intensity": 6,
        "event_damaged": [],
        "image": "yapi_kasimiye_medresesi.png",
    },
]


def has_data(db) -> bool:
    return db.scalar(select(models.Structure.id).limit(1)) is not None


def _add_component(structure, spec, now: datetime, rng: random.Random) -> None:
    name, kind, typology, humidity_offset, damages, maintenance = spec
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
                models.DamageObservation(observed_at=now - timedelta(days=days_ago), severity=severity, phase="tani")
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


def _add_scenario_event(db, structure, now: datetime, damaged: list[str], intensity: float = 7) -> None:
    """Sentetik senaryo depremi (12 gün önce), denetim sırası ve denetimde bulunan hasar."""
    occurred = now - timedelta(days=12)
    event = models.SeismicEvent(
        occurred_at=occurred, intensity=intensity, description=f"Senaryo depremi. {NOTE}", data_source="sentetik"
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

    for component in structure.components:
        if component.name not in damaged:
            continue
        quake_damage = models.Damage(
            type_code="yapisal_catlak",
            description=f"Deprem sonrası denetimde tespit edildi. {NOTE}",
            seismic_event_id=event.id,
            data_source="sentetik",
        )
        quake_damage.observations.append(
            models.DamageObservation(observed_at=occurred + timedelta(days=2), severity=3, phase="tani")
        )
        component.damages.append(quake_damage)


def _copy_image(name: str, folder: Path) -> tuple[str, int]:
    """Temsilî görseli fotoğraf klasörüne benzersiz adla kopyalar."""
    target = f"{uuid.uuid4().hex}.png"
    shutil.copyfile(IMAGE_DIR / name, folder / target)
    return target, (folder / target).stat().st_size


def _add_images(db, structure, spec: dict, now: datetime) -> int:
    """Yapıya temsilî çizim, şiddeti PHOTO_MIN_SEVERITY'ye ulaşan hasarlara temsilî hasar görseli ekler."""
    from app.routers.photos import photo_dir

    folder = photo_dir()
    added = 0

    def photo(name: str, caption: str, taken_at: datetime, **owner) -> None:
        nonlocal added
        file_name, size = _copy_image(name, folder)
        db.add(models.Photo(file_name=file_name, original_name=name, content_type="image/png", size_bytes=size,
                            caption=caption, taken_at=taken_at, data_source="sentetik", **owner))
        added += 1

    photo(spec["image"], f"{structure.name}: temsilî çizim (gerçek fotoğraf değildir)", now - timedelta(days=30),
          structure_id=structure.id)
    for component in structure.components:
        for damage in component.damages:
            worst = max(damage.observations, key=lambda o: o.severity)
            if worst.severity >= PHOTO_MIN_SEVERITY and (IMAGE_DIR / f"hasar_{damage.type_code}.png").exists():
                photo(f"hasar_{damage.type_code}.png",
                      f"{component.name}: temsilî hasar görseli (gerçek fotoğraf değildir)",
                      worst.observed_at, damage_id=damage.id)
    return added


def seed(db, now: datetime, with_photos: bool = True) -> list[models.Structure]:
    """Örnek yapıları yükler; ilk sıradaki Diyarbakır Surları'dır.

    with_photos=False: görseller kopyalanmaz (deneyler ve testler için).
    """
    rng = random.Random(SEED)
    structures = []
    for spec in STRUCTURES:
        structure = models.Structure(**spec["fields"])
        db.add(structure)
        for component_spec in spec["components"]:
            _add_component(structure, component_spec, now, rng)
        db.flush()
        _add_scenario_event(db, structure, now, spec["event_damaged"], spec["event_intensity"])
        structures.append(structure)
    db.flush()
    if with_photos:
        for structure, spec in zip(structures, STRUCTURES):
            _add_images(db, structure, spec, now)
        db.flush()
    for structure in structures:
        for component in structure.components:
            assessment.snapshot(db, component, now)
    return structures


def _clear_photo_folder() -> int:
    """--reset ile veritabanı silinince sahipsiz kalan fotoğraf dosyalarını siler."""
    from app.routers.photos import FORMATS, photo_dir

    extensions = {ext for ext, _ in FORMATS.values()} | {".png"}
    removed = 0
    for path in photo_dir().iterdir():
        if path.is_file() and path.suffix.lower() in extensions:
            path.unlink()
            removed += 1
    return removed


def main() -> None:
    if "--reset" in sys.argv:
        from app import models as _models  # noqa: F401  (tabloların kaydı için)

        Base.metadata.drop_all(engine)
        removed = _clear_photo_folder()
        if removed:
            print(f"Eski fotoğraf klasöründen {removed} dosya silindi.")
    init_db()
    with SessionLocal() as db:
        if has_data(db):
            print("Veritabanında kayıt var. Silip yeniden yüklemek için: python -m scripts.seed_demo --reset")
            return
        structures = seed(db, datetime.now())
        db.commit()
        components = [c for s in structures for c in s.components]
        measurements = sum(len(c.measurements) for c in components)
        photos = db.query(models.Photo).count()
        print(f"Yüklendi: {len(structures)} yapı, {len(components)} bileşen, {measurements} ölçüm, "
              f"{photos} temsilî görsel (tümü sentetik).")


if __name__ == "__main__":
    main()
