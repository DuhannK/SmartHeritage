from datetime import datetime, timedelta

import pytest

from app.config import DEFAULT_PARAMS, V1_PARAMS, RiskParams
from app.services import risk_engine as re
from app.services.risk_engine import DamageInput, Reading

AS_OF = datetime(2026, 1, 31, 12, 0)
# Formül testleri ağırlıklardan bağımsız olsun diye sabit ağırlıklı parametre seti
P = RiskParams(w_damage=0.5, w_env=0.3, w_time=0.2)


def hourly(day_offset, hour, temp=None, hum=None):
    ts = AS_OF.replace(hour=0) - timedelta(days=day_offset) + timedelta(hours=hour)
    return Reading(ts, temp, hum)


# ---------------------------------------------------------------- D


def test_single_damage_score():
    assert re.damage_item_score(DamageInput("yapisal_catlak", 4)) == pytest.approx(80.0)
    assert re.damage_item_score(DamageInput("renk_degisimi", 5)) == pytest.approx(30.0)


def test_damage_score_combines_two_damages():
    damages = [DamageInput("yapisal_catlak", 4), DamageInput("nem_rutubet", 3)]
    assert re.damage_score(damages) == pytest.approx(88.4)


def test_damage_score_empty_is_zero():
    assert re.damage_score([]) == 0.0


def test_damage_score_never_below_largest_and_never_above_100():
    damages = [DamageInput("yapisal_catlak", 5)] + [DamageInput("malzeme_kaybi", 5)] * 3
    d = re.damage_score(damages)
    assert d == pytest.approx(100.0)
    one = re.damage_score([DamageInput("yuzey_asinmasi", 3)])
    two = re.damage_score([DamageInput("yuzey_asinmasi", 3), DamageInput("renk_degisimi", 1)])
    assert two > one


@pytest.mark.parametrize("severity", [0, 6, -1])
def test_invalid_severity_rejected(severity):
    with pytest.raises(ValueError):
        re.damage_score([DamageInput("yapisal_catlak", severity)])


def test_unknown_damage_type_rejected():
    with pytest.raises(ValueError):
        re.damage_score([DamageInput("bilinmeyen", 3)])


# ---------------------------------------------------------------- E


def test_humidity_part_is_share_above_threshold():
    readings = [hourly(1, h, hum=80) for h in range(3)] + [hourly(1, 5, hum=60)]
    env = re.environmental_score(readings, AS_OF)
    assert env.parts["nem"] == pytest.approx(75.0)
    assert env.parts["donma"] is None and env.parts["termal"] is None
    assert env.value == pytest.approx(75.0)  # tek alt puan, ağırlık yeniden ölçeklenir
    assert re.FLAG_PARTIAL_ENV_DATA in env.flags


def test_freeze_thaw_cycles_counted():
    temps = [-2, 3, -1, 4, 5, -3, 1]
    readings = [hourly(2, h, temp=t) for h, t in enumerate(temps)]
    assert re.count_freeze_thaw_cycles(readings) == 3
    env = re.environmental_score(readings, AS_OF)
    assert env.parts["donma"] == pytest.approx(5.0)  # 3 / 60 (yıllık)
    assert re.environmental_score(readings, AS_OF, V1_PARAMS).parts["donma"] == pytest.approx(20.0)  # 3 / 15


def test_thermal_part_uses_mean_daily_range():
    readings = [hourly(1, 4, temp=5), hourly(1, 14, temp=15), hourly(2, 4, temp=10), hourly(2, 14, temp=30)]
    env = re.environmental_score(readings, AS_OF)
    assert env.parts["termal"] == pytest.approx(75.0)  # ortalama fark 15 / 20


def test_environmental_score_full_weights():
    readings = [
        hourly(1, 4, temp=5, hum=80),
        hourly(1, 14, temp=15, hum=60),
    ]
    env = re.environmental_score(readings, AS_OF)
    expected = 0.45 * 50 + 0.35 * 0 + 0.20 * 50
    assert env.value == pytest.approx(expected)
    assert env.flags == ()


def test_readings_outside_window_ignored():
    old = [hourly(400, 3, temp=10, hum=99)]
    env = re.environmental_score(old, AS_OF)
    assert env.value is None
    assert env.flags == (re.FLAG_NO_ENV_DATA,)
    # aynı ölçüm 365 günlük pencerenin içindeyse sayılır, v1'in 30 günlük penceresinde sayılmaz
    recent = [hourly(200, 3, temp=10, hum=99)]
    assert re.environmental_score(recent, AS_OF).value is not None
    assert re.environmental_score(recent, AS_OF, V1_PARAMS).value is None


# ---------------------------------------------------------------- T


def test_temporal_score_is_yearly_rate():
    # 365 günde +20 puan = yılda 20; 40 = 100 → eğilim 50
    t = re.temporal_score(d_now=60, d_base=40, elapsed_days=365, months_since_maintenance=36)
    assert t.parts == {"egilim": pytest.approx(50.0), "bakim": pytest.approx(60.0)}
    assert t.value == pytest.approx(0.6 * 50 + 0.4 * 60)
    # aynı artış yarım yılda olduysa hız iki katı
    assert re.temporal_score(60, 40, 182.5, 36).parts["egilim"] == pytest.approx(100.0)


def test_trend_does_not_reset_after_90_days():
    """v1'de eğilim 90 gün sonra sıfırlanıyordu; v2'de hız yavaşça azalır."""
    values = [re.temporal_score(60, 40, days, 0).parts["egilim"] for days in (120, 200, 300, 400)]
    assert all(v > 0 for v in values)
    assert values == sorted(values, reverse=True)


def test_temporal_score_decreasing_damage_gives_zero_trend():
    assert re.temporal_score(40, 60, 365, 0).value == 0.0


def test_temporal_score_needs_minimum_history():
    t = re.temporal_score(80, 20, 60, None)
    assert t.parts == {"egilim": 0.0, "bakim": 100.0}
    assert set(t.flags) == {re.FLAG_NO_TREND_DATA, re.FLAG_NO_MAINTENANCE}
    assert re.FLAG_NO_TREND_DATA in re.temporal_score(50, None, None, 3).flags


def test_temporal_score_caps_at_100():
    assert re.temporal_score(90, 10, 100, 240).value == pytest.approx(100.0)


def test_negative_maintenance_age_rejected():
    with pytest.raises(ValueError):
        re.temporal_score(10, 10, 200, -1)


# ---------------------------------------------------------------- birleştirme


def test_chronic_risk_weights():
    r, c = re.chronic_risk(80, 70, 60, P)
    assert r == pytest.approx(73.0)
    assert c == {"hasar": pytest.approx(40.0), "cevre": pytest.approx(21.0), "zaman": pytest.approx(12.0)}


def test_chronic_risk_without_env_rescales():
    r, c = re.chronic_risk(70, None, 0, P)
    assert r == pytest.approx(50.0)  # 0.5/0.7 × 70
    assert c["cevre"] == 0.0


def test_default_weights_sum_to_one():
    assert DEFAULT_PARAMS.w_damage + DEFAULT_PARAMS.w_env + DEFAULT_PARAMS.w_time == pytest.approx(1.0)


def test_combined_risk_is_euclidean_norm_and_clipped():
    assert re.combined_risk(30, 40) == pytest.approx(50.0)
    assert re.combined_risk(90, 80) == 100.0
    assert re.combined_risk(64, 0) == pytest.approx(64.0)


@pytest.mark.parametrize(
    "r, expected",
    [(0, "Çok düşük"), (9.99, "Çok düşük"), (10, "Düşük"), (25, "Orta"), (49.9, "Orta"), (50, "Yüksek"), (75, "Kritik"), (100, "Kritik")],
)
def test_class_thresholds(r, expected):
    assert re.classify(r) == (expected, [])


def test_severity_guard_only_for_structural_damage():
    assert re.classify(30, [DamageInput("malzeme_kaybi", 5)]) == ("Yüksek", [re.FLAG_SEVERITY_GUARD])
    assert re.classify(30, [DamageInput("renk_degisimi", 5)]) == ("Orta", [])
    assert re.classify(80, [DamageInput("malzeme_kaybi", 5)]) == ("Kritik", [])
    assert re.classify(30, [DamageInput("malzeme_kaybi", 4)]) == ("Orta", [])
    # v1'de kural her türe uygulanıyordu
    assert re.classify(30, [DamageInput("renk_degisimi", 5)], V1_PARAMS)[0] == "Yüksek"


def test_severity_guard_can_be_disabled():
    params = RiskParams(severity_guard_enabled=False)
    assert re.classify(30, [DamageInput("malzeme_kaybi", 5)], params) == ("Orta", [])


def test_collapse_rule_makes_class_critical():
    assert re.classify(50, [DamageInput("yapisal_catlak", 5)]) == ("Kritik", [re.FLAG_COLLAPSE])
    assert re.classify(90, [DamageInput("yapisal_catlak", 5)]) == ("Kritik", [])
    assert re.classify(50, [DamageInput("yapisal_catlak", 5)], V1_PARAMS)[0] == "Yüksek"


# ---------------------------------------------------------------- assess


def test_assess_end_to_end():
    damages = [DamageInput("yapisal_catlak", 4), DamageInput("nem_rutubet", 3)]
    readings = [hourly(1, 4, temp=5, hum=80), hourly(1, 14, temp=15, hum=60)]
    result = re.assess(
        damages=damages,
        readings=readings,
        as_of=AS_OF,
        d_base=68.4,
        elapsed_days=365,
        months_since_maintenance=36,
        base_vulnerability=0.616,
        scenario_intensity=8,
        params=P,
    )
    assert result.d == pytest.approx(88.4)
    assert result.e == pytest.approx(32.5)
    assert result.t == pytest.approx(0.6 * 50 + 0.4 * 60)
    assert result.r == pytest.approx(0.5 * 88.4 + 0.3 * 32.5 + 0.2 * 54)
    assert result.risk_class == "Yüksek"
    assert result.s > 0 and result.scenario_intensity == 8
    assert result.r_combined == pytest.approx(min(100, (result.r**2 + result.s**2) ** 0.5))
    assert result.combined_class in ("Yüksek", "Kritik")
    assert result.flags == ()
    assert result.params_version == "v2"


def test_earthquake_scenario_does_not_change_main_score():
    args = dict(damages=[DamageInput("nem_rutubet", 2)], readings=[], as_of=AS_OF, d_base=None,
                elapsed_days=None, months_since_maintenance=12, base_vulnerability=0.873)
    calm = re.assess(**args, scenario_intensity=None)
    quake = re.assess(**args, scenario_intensity=9)
    assert quake.r == calm.r and quake.risk_class == calm.risk_class
    assert quake.r_combined > calm.r_combined
    assert re.FLAG_SEISMIC_DOMINANT in quake.flags


def test_assess_with_no_data_flags_everything():
    result = re.assess([], [], AS_OF, None, None, None, 0.616, None, P)
    assert result.d == 0.0 and result.e is None and result.s == 0.0
    assert set(result.flags) == {
        re.FLAG_NO_ENV_DATA,
        re.FLAG_NO_MAINTENANCE,
        re.FLAG_NO_SEISMIC_SCENARIO,
    }  # hasar yoksa "eğilim verisi yetersiz" uyarısı verilmez
    # Bakım kaydı yok: T = 40, yeniden ölçeklenmiş katkı 0.2/0.7 × 40
    assert result.r == pytest.approx(0.2 / 0.7 * 40)


def test_collapsed_component_is_critical_regardless_of_environment():
    """Göçen bileşen: çevre ve zaman puanı düşük olsa da Kritik."""
    damages = [DamageInput("yapisal_catlak", 5)]
    result = re.assess(damages, [], AS_OF, d_base=100, elapsed_days=10, months_since_maintenance=1,
                       base_vulnerability=0.616, scenario_intensity=None)
    assert result.d == pytest.approx(100.0)
    assert result.risk_class == "Kritik"
    assert re.FLAG_COLLAPSE in result.flags
