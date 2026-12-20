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
    ("Ağır hasar, çevre ve zaman düşük", [("malzeme_kaybi", 5)], 10, 0, "masif_tas", None),
    ("Göçmüş bileşen, çevre ve zaman sıfır", [("yapisal_catlak", 5)], 0, 0, "masif_tas", None),
    ("Renk değişimi şiddet 5 (düşük ağırlıklı tür)", [("renk_degisimi", 5)], 20, 20, "masif_tas", None),
    ("Hasarsız moloz taş, senaryo şiddeti IX", [], 0, 0, "moloz_tas", 9),
    ("Hasarsız masif taş, senaryo şiddeti VI", [], 0, 0, "masif_tas", 6),
]


def evaluate(damages, e, t, typology, intensity):
    inputs = [DamageInput(code, severity) for code, severity in damages]
    d = risk_engine.damage_score(inputs)
    r_chronic, _ = risk_engine.chronic_risk(d, e, t)
    s, _ = seismic.seismic_score(intensity, V[typology], d)
    _, r = risk_engine.total_risk(r_chronic, s)
    max_severity = max((sev for _, sev in damages), default=0)
    name, guard = risk_engine.classify(r, max_severity)
    return d, r_chronic, s, r, name, guard


def case_table() -> pd.DataFrame:
    rows = []
    for label, damages, e, t, typology, intensity in CASES:
        d, r_chronic, s, r, name, guard = evaluate(damages, e, t, typology, intensity)
        rows.append({"Durum": label, "D": d, "E": float(e), "T": float(t), "Kronik": r_chronic, "Sismik": s,
                     "Risk": r, "Sınıf": name, "Koruma kuralı": guard})
    return pd.DataFrame(rows)


def property_checks(n: int = N_RANDOM, seed: int = 0) -> pd.DataFrame:
    """Rastgele girdilerle algoritmanın sağlaması gereken özellikler."""
    rng = random.Random(seed)
    codes = list(DEFAULT_PARAMS.damage_weights)
    typologies = list(V)
    class_rank = ["Çok düşük", "Düşük", "Orta", "Yüksek", "Kritik"]
    passed = dict.fromkeys(
        ["Risk 0–100 aralığında", "Şiddet artınca risk azalmaz", "Yeni hasar eklenince D azalmaz",
         "D en büyük tekil hasardan küçük değil", "E artınca risk azalmaz", "T artınca risk azalmaz",
         "Deprem şiddeti artınca risk azalmaz", "Risk artınca sınıf düşmez"], 0)
    for _ in range(n):
        damages = [(rng.choice(codes), rng.randint(1, 4)) for _ in range(rng.randint(1, 3))]
        e, t = rng.uniform(0, 90), rng.uniform(0, 90)
        typology, intensity = rng.choice(typologies), rng.randint(5, 10)
        d, _, _, r, name, _ = evaluate(damages, e, t, typology, intensity)

        worse = [(damages[0][0], damages[0][1] + 1)] + damages[1:]
        more = damages + [(rng.choice(codes), rng.randint(1, 5))]
        d_more = evaluate(more, e, t, typology, intensity)[0]
        largest = max(risk_engine.damage_item_score(DamageInput(c, s)) for c, s in damages)
        r_worse, name_worse = evaluate(worse, e, t, typology, intensity)[3:5]

        passed["Risk 0–100 aralığında"] += 0 <= r <= 100
        passed["Şiddet artınca risk azalmaz"] += r_worse >= r - 1e-9
        passed["Yeni hasar eklenince D azalmaz"] += d_more >= d - 1e-9
        passed["D en büyük tekil hasardan küçük değil"] += d >= largest - 1e-9
        passed["E artınca risk azalmaz"] += evaluate(damages, e + 10, t, typology, intensity)[3] >= r - 1e-9
        passed["T artınca risk azalmaz"] += evaluate(damages, e, t + 10, typology, intensity)[3] >= r - 1e-9
        passed["Deprem şiddeti artınca risk azalmaz"] += evaluate(damages, e, t, typology, intensity + 1)[3] >= r - 1e-9
        passed["Risk artınca sınıf düşmez"] += class_rank.index(name_worse) >= class_rank.index(name)
    return pd.DataFrame([{"Özellik": k, "Denenen": n, "Sağlanan": v, "Başarı": f"%{100 * v / n:.1f}".replace(".", ",")}
                         for k, v in passed.items()])


def run() -> str:
    return "\n\n".join(
        [
            "## Deney 1 – Risk algoritmasının test edilmesi",
            "Elle doğrulanabilir durumlar (E ve T doğrudan verilmiştir):",
            common.save_table(case_table(), "tablo_deney1_durumlar", digits=1),
            f"Rastgele üretilen {N_RANDOM} girdiyle özellik kontrolleri:",
            common.save_table(property_checks(), "tablo_deney1_ozellikler"),
        ]
    )


if __name__ == "__main__":
    print(run())
