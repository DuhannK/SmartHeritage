"""Deney 1: risk algoritmasının elle doğrulanabilir örneklerle ve özellik kontrolleriyle sınanması."""
from __future__ import annotations

import random

import pandas as pd

from app.config import DEFAULT_PARAMS, MASONRY_TYPOLOGIES
from app.services import risk_engine, seismic
from app.services.risk_engine import DamageInput
from experiments import common

N_RANDOM = 20_000
V = {code: value for code, (_, value) in MASONRY_TYPOLOGIES.items()}

# açıklama, hasarlar [(tür, şiddet)], E, T, yığma tipi, senaryo şiddeti
CASES = [
    ("Hasarsız, deprem senaryosu yok", [], 0, 0, "masif_tas", None),
    ("Plan örneği: D=80, E=70, T=60", [("yapisal_catlak", 4)], 70, 60, "masif_tas", None),
    ("Aynı bileşen, senaryo şiddeti VIII", [("yapisal_catlak", 4)], 70, 60, "masif_tas", 8),
    ("İki hasar birlikte (çatlak 4 + nem 3)", [("yapisal_catlak", 4), ("nem_rutubet", 3)], 50, 50, "masif_tas", None),
    ("Ağır malzeme kaybı, çevre ve zaman düşük", [("malzeme_kaybi", 5)], 10, 0, "masif_tas", None),
    ("Göçmüş bileşen, çevre ve zaman sıfır", [("yapisal_catlak", 5)], 0, 0, "masif_tas", None),
    ("Renk değişimi şiddet 5 (yapısal değil)", [("renk_degisimi", 5)], 20, 20, "masif_tas", None),
    ("Hasarsız moloz taş, senaryo şiddeti IX", [], 0, 0, "moloz_tas", 9),
    ("Hasarsız masif taş, senaryo şiddeti VI", [], 0, 0, "masif_tas", 6),
]


def evaluate(damages, e, t, typology, intensity, params=DEFAULT_PARAMS):
    inputs = [DamageInput(code, severity) for code, severity in damages]
    d = risk_engine.damage_score(inputs, params)
    r, _ = risk_engine.chronic_risk(d, e, t, params)
    name, rules = risk_engine.classify(r, inputs, params)
    s, _ = seismic.seismic_score(intensity, V[typology], d, params)
    r_combined = risk_engine.combined_risk(r, s)
    combined, _ = risk_engine.classify(r_combined, inputs, params)
    return d, r, name, rules, s, r_combined, combined


RULE_NAMES = {risk_engine.FLAG_COLLAPSE: "Göçme kuralı", risk_engine.FLAG_SEVERITY_GUARD: "Koruma kuralı"}


def case_table() -> pd.DataFrame:
    rows = []
    for label, damages, e, t, typology, intensity in CASES:
        d, r, name, rules, s, r_combined, combined = evaluate(damages, e, t, typology, intensity)
        rows.append({"Durum": label, "D": d, "E": float(e), "T": float(t), "Ana puan": r, "Sınıf": name,
                     "Kural": ", ".join(RULE_NAMES[x] for x in rules) or "–",
                     "Deprem riski": s, "Deprem dahil": r_combined, "Deprem dahil sınıf": combined})
    return pd.DataFrame(rows)


def property_checks(n: int = N_RANDOM, seed: int = 0) -> pd.DataFrame:
    """Rastgele girdilerle algoritmanın sağlaması gereken özellikler."""
    rng = random.Random(seed)
    codes = list(DEFAULT_PARAMS.damage_weights)
    typologies = list(V)
    class_rank = ["Çok düşük", "Düşük", "Orta", "Yüksek", "Kritik"]
    passed = dict.fromkeys(
        ["Puanlar 0–100 aralığında", "Şiddet artınca ana puan azalmaz", "Yeni hasar eklenince D azalmaz",
         "D en büyük tekil hasardan küçük değil", "E artınca ana puan azalmaz", "T artınca ana puan azalmaz",
         "Deprem şiddeti artınca deprem dahil puan azalmaz", "Deprem senaryosu ana puanı değiştirmez",
         "Puan artınca sınıf düşmez"], 0)
    for _ in range(n):
        damages = [(rng.choice(codes), rng.randint(1, 4)) for _ in range(rng.randint(1, 3))]
        e, t = rng.uniform(0, 90), rng.uniform(0, 90)
        typology, intensity = rng.choice(typologies), rng.randint(5, 10)
        d, r, name, _, s, rc, _ = evaluate(damages, e, t, typology, intensity)

        worse = [(damages[0][0], damages[0][1] + 1)] + damages[1:]
        more = damages + [(rng.choice(codes), rng.randint(1, 5))]
        largest = max(risk_engine.damage_item_score(DamageInput(c, s_)) for c, s_ in damages)
        _, r_worse, name_worse, *_ = evaluate(worse, e, t, typology, intensity)

        passed["Puanlar 0–100 aralığında"] += all(0 <= x <= 100 for x in (d, r, s, rc))
        passed["Şiddet artınca ana puan azalmaz"] += r_worse >= r - 1e-9
        passed["Yeni hasar eklenince D azalmaz"] += evaluate(more, e, t, typology, intensity)[0] >= d - 1e-9
        passed["D en büyük tekil hasardan küçük değil"] += d >= largest - 1e-9
        passed["E artınca ana puan azalmaz"] += evaluate(damages, e + 10, t, typology, intensity)[1] >= r - 1e-9
        passed["T artınca ana puan azalmaz"] += evaluate(damages, e, t + 10, typology, intensity)[1] >= r - 1e-9
        passed["Deprem şiddeti artınca deprem dahil puan azalmaz"] += evaluate(damages, e, t, typology, intensity + 1)[5] >= rc - 1e-9
        passed["Deprem senaryosu ana puanı değiştirmez"] += evaluate(damages, e, t, typology, None)[1] == r
        passed["Puan artınca sınıf düşmez"] += class_rank.index(name_worse) >= class_rank.index(name)
    return pd.DataFrame([{"Özellik": k, "Denenen": n, "Sağlanan": v, "Başarı": f"%{100 * v / n:.1f}".replace(".", ",")}
                         for k, v in passed.items()])


def run() -> str:
    return "\n\n".join(
        [
            "## Deney 1 – Risk algoritmasının test edilmesi",
            "Elle doğrulanabilir durumlar (E ve T doğrudan verilmiştir). Ana puan bakım önceliğini ve sınıfı "
            "belirler; deprem riski ayrı hesaplanır ve istenirse ana puanla birleştirilir.",
            common.save_table(case_table(), "tablo_deney1_durumlar", digits=1),
            f"Rastgele üretilen {N_RANDOM} girdiyle özellik kontrolleri:",
            common.save_table(property_checks(), "tablo_deney1_ozellikler"),
        ]
    )


if __name__ == "__main__":
    print(run())
