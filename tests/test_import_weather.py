"""Open-Meteo içe aktarma betiğinin ağ gerektirmeyen kısımları."""
from datetime import date, datetime
from urllib.parse import parse_qs, urlparse

import pytest

from scripts import import_weather as iw

SAMPLE = {
    "hourly": {
        "time": ["2026-01-10T02:00", "2026-01-10T03:00", "2026-01-10T09:00", "2026-01-10T15:00", "2026-01-10T21:00"],
        "temperature_2m": [-1.0, -2.5, 3.1, 8.0, None],
        "relative_humidity_2m": [90, 92, 105, 60, None],
    }
}


def test_parse_keeps_four_daily_readings_and_cleans_values():
    rows = iw.parse(SAMPLE)
    assert [r[0].hour for r in rows] == [3, 9, 15]  # 02:00 atlanır, 21:00'da iki değer de boş
    assert rows[0] == (datetime(2026, 1, 10, 3), -2.5, 92)
    assert rows[1][2] == 100.0  # %105 -> 100


def test_parse_all_hours():
    assert len(iw.parse(SAMPLE, None)) == 4


def test_parse_rejects_mismatched_arrays():
    with pytest.raises(ValueError):
        iw.parse({"hourly": {"time": ["2026-01-10T03:00"], "temperature_2m": [], "relative_humidity_2m": [1]}})


def test_build_url():
    query = parse_qs(urlparse(iw.build_url(37.911, 40.238, date(2025, 1, 1), date(2025, 12, 31))).query)
    assert query["latitude"] == ["37.9110"] and query["start_date"] == ["2025-01-01"]
    assert query["hourly"] == ["temperature_2m,relative_humidity_2m"]
    assert query["timezone"] == ["Europe/Istanbul"]


def test_main_adds_real_measurements_and_replaces_synthetic(tmp_path, monkeypatch):
    from sqlalchemy import select
    from sqlalchemy.orm import sessionmaker

    from app import models
    from app.database import Base, make_engine

    engine = make_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with Session() as db:
        s = models.Structure(name="Surlar", latitude=37.9, longitude=40.2)
        c = models.Component(name="Burç")
        c.measurements.append(models.Measurement(measured_at=datetime(2026, 1, 9, 3), temperature_c=5, data_source="sentetik"))
        s.components.append(c)
        db.add(s)
        db.commit()
    monkeypatch.setattr(iw, "SessionLocal", Session)
    monkeypatch.setattr(iw, "init_db", lambda: None)
    monkeypatch.setattr(iw, "fetch", lambda url: SAMPLE)

    iw.main(["--structure", "1", "--start", "2026-01-10", "--end", "2026-01-10", "--replace-synthetic"])
    iw.main(["--structure", "1", "--start", "2026-01-10", "--end", "2026-01-10"])  # ikinci kez: tekrar eklemez
    with Session() as db:
        rows = db.scalars(select(models.Measurement)).all()
        assert len(rows) == 3
        assert {r.data_source for r in rows} == {"gercek"} and {r.source for r in rows} == {iw.SOURCE}
        assert db.scalars(select(models.RiskAssessment)).first() is not None
