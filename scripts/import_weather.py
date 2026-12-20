"""Open-Meteo'dan GERÇEK saatlik sıcaklık ve nem verisi çekip bileşenlere ölçüm olarak ekler.

Kaynak: Open-Meteo Historical Weather API (ERA5 / ERA5-Land yeniden analiz verisi).
https://open-meteo.com/en/docs/historical-weather-api — ticari olmayan kullanımda anahtar
gerekmez; veriler yaklaşık 5 gün gecikmeyle güncellenir.

Önemli: Bu bir istasyon ölçümü değil, yaklaşık 11–25 km çözünürlüklü model verisidir. Kentin
genel havasını gösterir, duvar dibindeki mikro iklimi göstermez. Bu yüzden bir yapının bütün
bileşenleri aynı değerleri alır. Kayıtlar "gercek" veri kaynağıyla ve kaynak alanında
"Open-Meteo ERA5" yazılarak saklanır.

Kullanım (internet bağlantısı gerekir):
    python -m scripts.import_weather --structure 1
    python -m scripts.import_weather --structure 1 --start 2025-06-01 --end 2026-12-10
    python -m scripts.import_weather --structure 1 --replace-synthetic

Seçenekler:
    --structure ID         Yapının bütün bileşenlerine ekler (koordinat yapıdan alınır)
    --component ID         Yalnızca bir bileşene ekler
    --lat, --lon           Koordinatı elle verir (yapıda koordinat yoksa gerekir)
    --start, --end         Tarih aralığı (varsayılan: son 365 gün, bitiş 6 gün önce)
    --all-hours            Saatlik bütün değerleri alır (varsayılan: günde 4 ölçüm, 03/09/15/21)
    --replace-synthetic    Hedef bileşenlerin SENTETİK ölçümlerini siler
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta

from sqlalchemy import delete, select

from app import models
from app.database import SessionLocal, init_db
from app.services import assessment

API_URL = "https://archive-api.open-meteo.com/v1/archive"
SOURCE = "Open-Meteo ERA5 (model verisi)"
DEFAULT_HOURS = (3, 9, 15, 21)  # örnek verideki ve risk parametrelerindeki ölçüm sıklığı
TIMEZONE = "Europe/Istanbul"


def build_url(lat: float, lon: float, start: date, end: date) -> str:
    query = {
        "latitude": f"{lat:.4f}",
        "longitude": f"{lon:.4f}",
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "hourly": "temperature_2m,relative_humidity_2m",
        "timezone": TIMEZONE,
    }
    return f"{API_URL}?{urllib.parse.urlencode(query)}"


def fetch(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": "SmartHeritage/0.2 (ders projesi)"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:300]
        raise SystemExit(f"Open-Meteo isteği reddetti ({error.code}): {detail}") from None
    except urllib.error.URLError as error:
        raise SystemExit(f"Open-Meteo'ya bağlanılamadı: {error.reason}. İnternet bağlantınızı kontrol edin.") from None


def parse(payload: dict, hours: tuple[int, ...] | None = DEFAULT_HOURS) -> list[tuple[datetime, float | None, float | None]]:
    """API yanıtını (zaman, sıcaklık, nem) satırlarına çevirir; iki değeri de boş saatleri atlar."""
    hourly = payload.get("hourly") or {}
    times = hourly.get("time") or []
    temps = hourly.get("temperature_2m")
    hums = hourly.get("relative_humidity_2m")
    temps = [None] * len(times) if temps is None else temps
    hums = [None] * len(times) if hums is None else hums
    if not (len(times) == len(temps) == len(hums)):
        raise ValueError("Open-Meteo yanıtındaki diziler aynı uzunlukta değil.")
    rows = []
    for stamp, temp, hum in zip(times, temps, hums):
        moment = datetime.fromisoformat(stamp)
        if hours is not None and moment.hour not in hours:
            continue
        if temp is None and hum is None:
            continue
        if temp is not None and not -40 <= temp <= 60:
            temp = None
        if hum is not None:
            hum = min(100.0, max(0.0, float(hum)))
        rows.append((moment, temp, hum))
    return rows


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--structure", type=int)
    target.add_argument("--component", type=int)
    parser.add_argument("--lat", type=float)
    parser.add_argument("--lon", type=float)
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument("--all-hours", action="store_true")
    parser.add_argument("--replace-synthetic", action="store_true")
    args = parser.parse_args(argv)

    end = args.end or date.today() - timedelta(days=6)
    start = args.start or end - timedelta(days=364)
    if start > end:
        raise SystemExit("Başlangıç tarihi bitişten sonra olamaz.")

    init_db()
    with SessionLocal() as db:
        if args.structure is not None:
            structure = db.get(models.Structure, args.structure)
            if structure is None:
                raise SystemExit(f"{args.structure} numaralı yapı yok.")
            components = list(structure.components)
        else:
            component = db.get(models.Component, args.component)
            if component is None:
                raise SystemExit(f"{args.component} numaralı bileşen yok.")
            structure, components = component.structure, [component]
        if not components:
            raise SystemExit("Hedefte bileşen yok.")

        lat = args.lat if args.lat is not None else structure.latitude
        lon = args.lon if args.lon is not None else structure.longitude
        if lat is None or lon is None:
            raise SystemExit("Yapıda koordinat yok; --lat ve --lon verin.")

        url = build_url(lat, lon, start, end)
        print(f"İstek: {url}")
        rows = parse(fetch(url), None if args.all_hours else DEFAULT_HOURS)
        if not rows:
            raise SystemExit("Open-Meteo bu aralık için veri döndürmedi.")

        removed = 0
        for component in components:
            if args.replace_synthetic:
                removed += db.execute(
                    delete(models.Measurement).where(
                        models.Measurement.component_id == component.id,
                        models.Measurement.data_source == "sentetik",
                    )
                ).rowcount
            existing = set(
                db.scalars(
                    select(models.Measurement.measured_at).where(
                        models.Measurement.component_id == component.id,
                        models.Measurement.source == SOURCE,
                    )
                )
            )
            db.add_all(
                models.Measurement(
                    component_id=component.id,
                    measured_at=moment,
                    temperature_c=temp,
                    humidity_pct=hum,
                    source=SOURCE,
                    data_source="gercek",
                )
                for moment, temp, hum in rows
                if moment not in existing
            )
        db.flush()
        for component in components:
            assessment.snapshot(db, component)
        db.commit()

    synthetic_note = f" {removed} sentetik ölçüm silindi." if args.replace_synthetic else ""
    print(
        f"{start} – {end} arası {len(rows)} saatlik kayıt, {len(components)} bileşene eklendi "
        f"(önceden eklenmiş olanlar atlandı).{synthetic_note}"
    )
    if not args.replace_synthetic:
        print("Not: Bileşenlerde sentetik ölçümler de duruyor. Yalnızca gerçek veriyle çalışmak için --replace-synthetic kullanın.")


if __name__ == "__main__":
    main(sys.argv[1:])
