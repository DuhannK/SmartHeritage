"""v2 ile eklenen uçlar: fotoğraflar, düzeltme ve silme, ne olur? senaryosu, karşılaştırma."""
from datetime import datetime, timedelta

import pytest

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 500
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 200


def ago(days=0, hours=0):
    return (datetime.now() - timedelta(days=days, hours=hours)).isoformat()


@pytest.fixture(autouse=True)
def photo_folder(tmp_path, monkeypatch):
    folder = tmp_path / "uploads"
    monkeypatch.setenv("SMARTHERITAGE_PHOTOS", str(folder))
    return folder


@pytest.fixture
def structure(client):
    return client.post("/api/structures", json={"name": "Surlar", "scenario_intensity": 8}).json()


@pytest.fixture
def component(client, structure):
    return client.post(f"/api/structures/{structure['id']}/components", json={"name": "Burç"}).json()


@pytest.fixture
def damage(client, component):
    body = {"type_code": "yapisal_catlak", "severity": 2, "observed_at": ago(days=200)}
    return client.post(f"/api/components/{component['id']}/damages", json=body).json()


def upload(client, path, name="foto.jpg", data=JPEG, kind="image/jpeg", **form):
    return client.post(path, files={"file": (name, data, kind)}, data=form)


# ---------------------------------------------------------------- fotoğraflar


def test_structure_photo_upload_list_download_delete(client, structure, photo_folder):
    sid = structure["id"]
    created = upload(client, f"/api/structures/{sid}/photos", caption="Güney cephe", taken_at=ago(days=3))
    assert created.status_code == 201
    photo = created.json()
    assert photo["caption"] == "Güney cephe" and photo["data_source"] == "gercek"
    assert len(list(photo_folder.iterdir())) == 1

    assert [p["id"] for p in client.get(f"/api/structures/{sid}/photos").json()] == [photo["id"]]
    file = client.get(photo["url"])
    assert file.status_code == 200 and file.content == JPEG and file.headers["content-type"] == "image/jpeg"

    assert client.put(f"/api/photos/{photo['id']}", json={"caption": "Yeni açıklama"}).json()["caption"] == "Yeni açıklama"
    assert client.delete(f"/api/photos/{photo['id']}").status_code == 204
    assert list(photo_folder.iterdir()) == []
    assert client.get(photo["url"]).status_code == 404


def test_damage_photo_and_cascade_removes_files(client, structure, component, damage, photo_folder):
    assert upload(client, f"/api/damages/{damage['id']}/photos", name="a.png", data=PNG, kind="image/png").status_code == 201
    assert upload(client, f"/api/structures/{structure['id']}/photos").status_code == 201
    assert len(client.get(f"/api/damages/{damage['id']}/photos").json()) == 1
    assert len(list(photo_folder.iterdir())) == 2
    client.delete(f"/api/structures/{structure['id']}")
    assert list(photo_folder.iterdir()) == []


@pytest.mark.parametrize(
    "name, data, kind, code",
    [
        ("not.txt", b"merhaba", "text/plain", 415),
        ("foto.jpg", b"GIF89a....", "image/jpeg", 415),
        ("foto.webp", b"RIFF0000WAVE", "image/webp", 415),
        ("bos.jpg", b"", "image/jpeg", 422),
    ],
)
def test_invalid_photos_rejected(client, structure, photo_folder, name, data, kind, code):
    assert upload(client, f"/api/structures/{structure['id']}/photos", name, data, kind).status_code == code
    assert not photo_folder.exists() or list(photo_folder.iterdir()) == []


def test_photo_form_validation_and_missing_owner(client, structure):
    sid = structure["id"]
    assert upload(client, f"/api/structures/{sid}/photos", taken_at="2999-01-01T00:00:00").status_code == 422
    assert upload(client, f"/api/structures/{sid}/photos", taken_at="dün").status_code == 422
    assert upload(client, f"/api/structures/{sid}/photos", data_source="uydurma").status_code == 422
    assert upload(client, "/api/damages/999/photos").status_code == 404
    assert upload(client, "/api/structures/999/photos").status_code == 404


def test_too_large_photo_rejected(client, structure):
    big = JPEG + b"\x00" * (10 * 1024 * 1024)
    assert upload(client, f"/api/structures/{structure['id']}/photos", data=big).status_code == 413


# ---------------------------------------------------------------- düzeltme ve silme


def test_observation_edit_and_delete(client, component, damage):
    cid, did = component["id"], damage["id"]
    second = client.post(f"/api/damages/{did}/observations", json={"severity": 4, "observed_at": ago(days=5)}).json()
    newest = second["observations"][-1]
    assert client.get(f"/api/components/{cid}/risk").json()["d"] == pytest.approx(80.0)

    edited = client.put(f"/api/observations/{newest['id']}", json={"severity": 3, "note": "yeniden ölçüldü"}).json()
    assert edited["observations"][-1]["severity"] == 3
    assert client.get(f"/api/components/{cid}/risk").json()["d"] == pytest.approx(60.0)
    assert client.put(f"/api/observations/{newest['id']}", json={"severity": 6}).status_code == 422
    assert client.put(f"/api/observations/{newest['id']}", json={"severity": None}).status_code == 422

    assert client.delete(f"/api/observations/{newest['id']}").status_code == 204
    only = client.get(f"/api/components/{cid}/damages").json()[0]["observations"]
    assert len(only) == 1
    assert client.delete(f"/api/observations/{only[0]['id']}").status_code == 409


def test_damage_type_change_and_delete(client, component, damage):
    cid = component["id"]
    changed = client.put(f"/api/damages/{damage['id']}", json={"type_code": "renk_degisimi"}).json()
    assert changed["type_code"] == "renk_degisimi"
    assert client.get(f"/api/components/{cid}/risk").json()["d"] == pytest.approx(12.0)
    assert client.put(f"/api/damages/{damage['id']}", json={"type_code": "bilinmeyen"}).status_code == 422
    assert client.delete(f"/api/damages/{damage['id']}").status_code == 204
    assert client.get(f"/api/components/{cid}/risk").json()["d"] == 0
    assert client.delete(f"/api/damages/{damage['id']}").status_code == 404


def test_measurement_edit_and_delete(client, component):
    cid = component["id"]
    m = client.post(f"/api/components/{cid}/measurements", json={"temperature_c": 10, "humidity_pct": 90, "measured_at": ago(days=2)}).json()
    assert client.put(f"/api/measurements/{m['id']}", json={"humidity_pct": 40}).json()["humidity_pct"] == 40
    assert client.put(f"/api/measurements/{m['id']}", json={"humidity_pct": 150}).status_code == 422
    assert client.put(f"/api/measurements/{m['id']}", json={"measured_at": "2999-01-01T00:00:00"}).status_code == 422
    # iki değer birden boşaltılamaz
    assert client.put(f"/api/measurements/{m['id']}", json={"temperature_c": None, "humidity_pct": None}).status_code == 422
    assert client.delete(f"/api/measurements/{m['id']}").status_code == 204
    assert client.get(f"/api/components/{cid}/measurements").json() == []


def test_maintenance_edit_and_delete(client, component):
    cid = component["id"]
    record = client.post(f"/api/components/{cid}/maintenance", json={"kind": "denetim", "performed_at": ago(days=10)}).json()
    assert client.get(f"/api/components/{cid}/risk").json()["t_parts"]["bakim"] == 100  # denetim bakım sayılmaz
    assert client.put(f"/api/maintenance/{record['id']}", json={"kind": "bakim"}).json()["kind"] == "bakim"
    assert client.get(f"/api/components/{cid}/risk").json()["t_parts"]["bakim"] < 1
    assert client.put(f"/api/maintenance/{record['id']}", json={"kind": "boyama"}).status_code == 422
    assert client.delete(f"/api/maintenance/{record['id']}").status_code == 204
    assert client.get(f"/api/components/{cid}/risk").json()["t_parts"]["bakim"] == 100


def test_seismic_event_edit_and_delete_keeps_damages(client, structure, component):
    sid, cid = structure["id"], component["id"]
    event = client.post(f"/api/structures/{sid}/seismic-events", json={"intensity": 8}).json()["event"]
    body = {"type_code": "yapisal_catlak", "severity": 3, "seismic_event_id": event["id"]}
    client.post(f"/api/components/{cid}/damages", json=body)
    assert client.put(f"/api/seismic-events/{event['id']}", json={"magnitude": 6.1}).json()["magnitude"] == 6.1
    assert client.put(f"/api/seismic-events/{event['id']}", json={"occurred_at": None}).status_code == 422
    assert client.delete(f"/api/seismic-events/{event['id']}").status_code == 204
    damages = client.get(f"/api/components/{cid}/damages").json()
    assert len(damages) == 1 and damages[0]["seismic_event_id"] is None
    assert client.get(f"/api/structures/{sid}/dashboard").json()["pending_seismic_inspections"] == 0


# ---------------------------------------------------------------- deprem senaryosu ve karşılaştırma


def make(client, sid, name, typology, severity=None, type_code="yapisal_catlak"):
    cid = client.post(f"/api/structures/{sid}/components", json={"name": name, "masonry_typology": typology}).json()["id"]
    if severity:
        client.post(f"/api/components/{cid}/damages", json={"type_code": type_code, "severity": severity, "observed_at": ago(days=200)})
    return cid


def test_earthquake_scenario_is_separate_from_main_ranking(client, structure):
    sid = structure["id"]
    damaged = make(client, sid, "Hasarlı masif", "masif_tas", 3)
    fragile = make(client, sid, "Sağlam moloz", "moloz_tas")

    main = client.get(f"/api/structures/{sid}/priorities").json()
    assert [p["component_id"] for p in main] == [damaged, fragile]  # bakım önceliği: hasarlı önde

    what_if = client.get(f"/api/structures/{sid}/priorities", params={"scenario_intensity": 10}).json()
    assert {p["component_id"]: p["r"] for p in what_if} == {p["component_id"]: p["r"] for p in main}
    by_id = {p["component_id"]: p for p in what_if}
    assert by_id[fragile]["r_combined"] > by_id[fragile]["r"]
    assert what_if == sorted(what_if, key=lambda p: -p["r_combined"])

    explicit = client.get(f"/api/structures/{sid}/priorities", params={"scenario_intensity": 10, "order": "kronik"}).json()
    assert [p["component_id"] for p in explicit] == [damaged, fragile]

    dash = client.get(f"/api/structures/{sid}/dashboard", params={"scenario_intensity": 10}).json()
    assert dash["order"] == "birlesik" and dash["scenario_intensity"] == 10
    assert client.get(f"/api/structures/{sid}/priorities", params={"scenario_intensity": 13}).status_code == 422
    risk = client.get(f"/api/components/{fragile}/risk", params={"scenario_intensity": 9}).json()
    assert risk["scenario_intensity"] == 9 and "deprem senaryosu" in risk["explanation"]


def test_collapse_is_critical_through_api(client, structure):
    cid = make(client, structure["id"], "Göçen duvar", "moloz_tas", 5)
    client.post(f"/api/components/{cid}/maintenance", json={"kind": "bakim", "performed_at": ago(days=1)})
    rows = [{"measured_at": ago(days=1, hours=h), "temperature_c": 15 + h / 10, "humidity_pct": 40} for h in (2, 8)]
    client.post(f"/api/components/{cid}/measurements/bulk", json=rows)
    risk = client.get(f"/api/components/{cid}/risk").json()
    assert risk["r"] < 75  # puan tek başına Kritik değil...
    assert risk["risk_class"] == "Kritik" and "agir_yapisal_hasar" in risk["flags"]  # ...kural Kritik yapar


def test_comparison_orders_structures_by_urgency(client, structure):
    calm = client.post("/api/structures", json={"name": "Sakin yapı"}).json()
    make(client, calm["id"], "Temiz bileşen", "masif_tas")
    make(client, structure["id"], "Göçen duvar", "moloz_tas", 5)
    make(client, structure["id"], "Az hasarlı", "masif_tas", 1, "renk_degisimi")
    rows = client.get("/api/comparison").json()
    assert [r["structure_name"] for r in rows] == ["Surlar", "Sakin yapı"]
    top = rows[0]
    assert top["component_count"] == 2 and top["urgent_count"] == 1 and top["class_counts"]["Kritik"] == 1
    assert top["top_component"] == "Göçen duvar" and top["active_damage_count"] == 2
    assert rows[1]["max_r"] < top["max_r"]


def test_csv_export_has_v2_columns(client, structure):
    make(client, structure["id"], "Burç", "masif_tas", 2)
    text = client.get(f"/api/structures/{structure['id']}/export", params={"format": "csv"}).content.decode("utf-8-sig")
    assert text.splitlines()[0] == "rank,component_name,risk_class,r,d,e,t,s,r_combined,combined_class,pending_seismic_inspection,recommendation"


def test_old_database_gives_clear_message(tmp_path):
    from sqlalchemy import text

    from app.database import SchemaMismatch, check_schema, make_engine

    engine = make_engine(f"sqlite:///{tmp_path / 'eski.db'}")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE risk_assessments (id INTEGER PRIMARY KEY, r_chronic FLOAT)"))
    with pytest.raises(SchemaMismatch, match="seed_demo --reset"):
        check_schema(engine)
