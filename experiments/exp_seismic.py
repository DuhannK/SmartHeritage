"""Deprem senaryoları S0–S4: deprem sonrası denetim sırasının isabeti.

Her senaryoda simülatördeki bileşenlere bir deprem uygulanır. Sistemin gördüğü: yığma
tipi ve son denetimdeki hasar. Gerçek hasar derecesi, bileşenin gizli gerçek hasarına (H)
bağlı beklenen değer çevresinde Binom(5, μD/5) dağılımından çekilir.

Önemli sınır: gerçek hasar da tahmin de aynı makrosismik bağıntıdan üretilir. Bu deney
bağıntının surlar için doğruluğunu sınamaz; yalnızca sistemin eksik ve gürültülü bilgiyle
(gözlenen hasar, gerçek hasar değil) tutarlı bir sıra üretip üretmediğini gösterir.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.config import DEFAULT_PARAMS as P
from app.services import seismic
from experiments import common
from simulator.degradation import SimConfig, chronic_score, features, observed_severity, simulate

N_SEEDS = 20
DRAWS = 50
EVENT_DAY = 450
TOP_K = 10
DAMAGED_GRADE = 2           # "hasar gördü": hasar derecesi en az 2 (orta)
H_PER_GRADE = 18.0          # her hasar derecesi gerçek hasarı bu kadar artırır
SCENARIOS = [("S0", None, "Deprem yok (kontrol)"), ("S1", 6, "Şiddet VI"), ("S2", 8, "Şiddet VIII"), ("S3", 10, "Şiddet X")]


def mu_d(intensity, typology, damage) -> np.ndarray:
    return np.array([
        seismic.mean_damage_grade(intensity, seismic.effective_vulnerability(P.typology_vulnerability[t], d))
        for t, d in zip(typology, damage)
    ])


def snapshot(seed: int) -> pd.DataFrame:
    """Deprem günündeki bileşenler: sistemin gördüğü D ve gizli gerçek H."""
    run = simulate(SimConfig(), seed)
    frame = features(run)
    day = frame[frame["day"] == EVENT_DAY].copy()
    day["R_kronik"] = chronic_score(day, P.w_damage, P.w_env, P.w_time)
    return day.reset_index(drop=True)


def precision(order: np.ndarray, damaged: np.ndarray) -> float:
    return float(damaged[order[:TOP_K]].mean())


def single_events() -> pd.DataFrame:
    rows = []
    for code, intensity, label in SCENARIOS:
        stats = {k: [] for k in ["queue", "chronic", "random", "base", "flagged", "false_alarm", "missed", "collapsed"]}
        for seed in range(N_SEEDS):
            day = snapshot(seed)
            n = len(day)
            rng = np.random.default_rng(1000 + seed)
            if intensity is None:
                stats["flagged"].append(0.0)
                continue
            predicted = mu_d(intensity, day["typology"], day["D"])
            true_mu = mu_d(intensity, day["typology"], day["H_true"])
            flagged = predicted >= P.inspection_min_mu_d
            for _ in range(DRAWS):
                grade = rng.binomial(5, np.clip(true_mu / 5, 0, 1))
                damaged = grade >= DAMAGED_GRADE
                stats["queue"].append(precision(common.top_k(predicted, n, rng), damaged))
                stats["chronic"].append(precision(common.top_k(day["R_kronik"], n, rng), damaged))
                stats["random"].append(precision(rng.permutation(n), damaged))
                stats["base"].append(damaged.mean())
                stats["false_alarm"].append((flagged & (grade == 0)).sum() / max(flagged.sum(), 1))
                stats["missed"].append((~flagged & damaged).sum() / max(damaged.sum(), 1))
                stats["collapsed"].append((grade == 5).mean())
            stats["flagged"].append(flagged.mean())
        mean = {k: (float(np.mean(v)) if v else float("nan")) for k, v in stats.items()}
        rows.append({
            "Senaryo": f"{code}: {label}",
            "Denetim işareti alan": f"%{round(100 * mean['flagged'])}",
            "Hasar gören (derece ≥ 2)": common.tr(mean["base"], 2),
            "Göçen": common.tr(mean["collapsed"], 2),
            f"İlk {TOP_K} isabeti: denetim sırası": common.tr(mean["queue"], 2),
            f"İlk {TOP_K} isabeti: kronik risk sırası": common.tr(mean["chronic"], 2),
            f"İlk {TOP_K} isabeti: rastgele sıra": common.tr(mean["random"], 2),
            "İşaretlenip hasarsız çıkan": common.tr(mean["false_alarm"], 2),
            "İşaretlenmeyip hasar gören": common.tr(mean["missed"], 2),
        })
    return pd.DataFrame(rows)


def sequential_events() -> pd.DataFrame:
    """S4: önce şiddet VIII, ardından şiddet VII. İkinci depremin denetim sırası, ilk depremden
    sonra denetimle güncellenmiş hasar kayıtlarıyla ve güncellenmemiş (eski) kayıtlarla kurulur."""
    updated, stale, random_order, base = [], [], [], []
    for seed in range(N_SEEDS):
        day = snapshot(seed)
        n = len(day)
        rng = np.random.default_rng(2000 + seed)
        for _ in range(DRAWS):
            first = rng.binomial(5, np.clip(mu_d(8, day["typology"], day["H_true"]) / 5, 0, 1))
            h_after = np.minimum(100.0, day["H_true"].to_numpy() + H_PER_GRADE * first)
            observed = np.array([20.0 * observed_severity(h, e) for h, e in zip(h_after, rng.normal(0, 6, n))])
            second = rng.binomial(5, np.clip(mu_d(7, day["typology"], h_after) / 5, 0, 1))
            damaged = second >= DAMAGED_GRADE
            updated.append(precision(common.top_k(mu_d(7, day["typology"], observed), n, rng), damaged))
            stale.append(precision(common.top_k(mu_d(7, day["typology"], day["D"]), n, rng), damaged))
            random_order.append(precision(rng.permutation(n), damaged))
            base.append(damaged.mean())
    return pd.DataFrame([{
        "Senaryo": "S4: Şiddet VIII, ardından VII",
        "İkinci depremde hasar gören (derece ≥ 2)": common.tr(np.mean(base), 2),
        f"İlk {TOP_K} isabeti: güncellenmiş kayıtlarla": common.tr(np.mean(updated), 2),
        f"İlk {TOP_K} isabeti: eski kayıtlarla": common.tr(np.mean(stale), 2),
        f"İlk {TOP_K} isabeti: rastgele sıra": common.tr(np.mean(random_order), 2),
    }])


def figure(table: pd.DataFrame):
    common.setup_plot()
    import matplotlib.pyplot as plt

    part = table[table["Senaryo"].str.startswith(("S1", "S2", "S3"))]
    columns = [c for c in table.columns if c.startswith(f"İlk {TOP_K} isabeti")]
    labels = ["Denetim sırası (beklenen hasar)", "Kronik risk sırası", "Rastgele sıra"]
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    width = 0.25
    for index, (column, label, color) in enumerate(zip(columns, labels, common.SERIES)):
        values = [float(v.replace(",", ".")) for v in part[column]]
        positions = np.arange(len(part)) + (index - 1) * (width + 0.02)
        bars = ax.bar(positions, values, width, color=color, label=label)
        for bar, value in zip(bars, values):
            ax.text(bar.get_x() + bar.get_width() / 2, value, common.tr(value, 2), ha="center", va="bottom", fontsize=9)
    ax.set_xticks(np.arange(len(part)), [s.split(": ")[1] for s in part["Senaryo"]])
    ax.set_ylim(0, 1.08)
    ax.set_ylabel(f"İlk {TOP_K} bileşende hasar görenlerin payı")
    common.comma_axis(ax)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=3)
    return common.save_figure(fig, "sekil_deprem_senaryolari")


def run() -> str:
    single = single_events()
    figure(single)
    return "\n\n".join(
        [
            "## Deprem senaryoları (S0–S4)",
            f"Kurulum: {N_SEEDS} simülasyon çalıştırması, deprem {EVENT_DAY}. günde; her biri için {DRAWS} rastgele hasar çekilişi. "
            f"\"Hasar gördü\" = hasar derecesi en az {DAMAGED_GRADE}. Denetim işareti eşiği: beklenen hasar derecesi ≥ "
            f"{common.tr(P.inspection_min_mu_d, 1)}. Gerçek hasar ve tahmin aynı bağıntıdan üretildiği için bu deney bağıntının "
            "doğruluğunu değil, sıralamanın eksik bilgiyle tutarlılığını gösterir.",
            common.save_table(single, "tablo_deprem_senaryolari"),
            "![Deprem senaryoları](sekil_deprem_senaryolari.png)",
            common.save_table(sequential_events(), "tablo_deprem_ardisik"),
        ]
    )


if __name__ == "__main__":
    print(run())
