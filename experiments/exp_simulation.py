"""Deney 6: v1, v2 ve "yalnızca hasar" yöntemlerinin karşılaştırması, ağırlık
duyarlılığı ve sınıf dağılımı. Tümü bozulma simülatörü üzerinde çalışır.

Yöntem: v2'nin tanımları ve ağırlıkları yalnızca AYAR tohumlarında (100–119) incelendi;
karşılaştırma tabloları bunlardan bağımsız SINAMA tohumlarında (0–19) üretilir.

Sonuçlar sentetik veriye dayanır; algoritmanın teknik davranışını gösterir, gerçek
yapılarda hasar tahmin doğruluğu hakkında kanıt değildir.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.config import DEFAULT_PARAMS, RISK_CLASSES, V1_PARAMS
from app.services import risk_engine, seismic
from app.services.risk_engine import DamageInput
from experiments import common
from simulator.degradation import SIM_DAMAGE_TYPE, SimConfig, assessment_days, chronic_score, features, simulate

TEST_SEEDS = range(0, 20)
TUNING_SEEDS = range(100, 120)
N_SEEDS = len(TEST_SEEDS)
TOP_K = 5
SCENARIOS = {
    "Çevre ve bakım etkili": SimConfig(),
    "Kontrol (etkisiz)": SimConfig(env_sensitivity=0.0, maintenance_sensitivity=0.0),
}
P = DEFAULT_PARAMS
V1 = (V1_PARAMS.w_damage, V1_PARAMS.w_env, V1_PARAMS.w_time, "v1")
V2 = (P.w_damage, P.w_env, P.w_time, "v2")
METHODS = {
    "v2 (önerilen)": V2,
    "v1 (ilk sürüm)": V1,
    "Yalnızca hasar": (1.0, 0.0, 0.0, "v2"),
    "v2: hasar + çevre": (P.w_damage / (P.w_damage + P.w_env), P.w_env / (P.w_damage + P.w_env), 0.0, "v2"),
    "v2: hasar + zaman": (P.w_damage / (P.w_damage + P.w_time), 0.0, P.w_time / (P.w_damage + P.w_time), "v2"),
}
PROPOSED, PREVIOUS, BASELINE = "v2 (önerilen)", "v1 (ilk sürüm)", "Yalnızca hasar"


def build_frames(seeds=TEST_SEEDS) -> dict:
    """Her senaryo için {çalıştırmalar, özellik tablosu}."""
    data = {}
    for name, config in SCENARIOS.items():
        runs = [simulate(config, seed) for seed in seeds]
        data[name] = {"runs": runs, "frame": pd.concat([features(r) for r in runs], ignore_index=True)}
    return data


def ranking_metrics(frame: pd.DataFrame, weights: tuple, tie_seed: int = 0) -> pd.DataFrame:
    """Her tohum için: gün bazında hesaplanıp ortalaması alınan AUC, Spearman ve ilk-k isabeti."""
    frame = frame.assign(score=chronic_score(frame, *weights))
    rng = np.random.default_rng(tie_seed)
    rows = []
    for seed, by_seed in frame.groupby("seed"):
        aucs, rhos, hits = [], [], []
        for _, day in by_seed.groupby("day"):
            labels = day["fails_soon"].to_numpy()
            aucs.append(common.auc(day["score"], labels))
            finite_ttf = day["ttf"].replace(np.inf, 10_000)
            rhos.append(common.spearman(day["score"], -finite_ttf))
            if labels.any():
                picked = common.top_k(day["score"], TOP_K, rng)
                hits.append(labels[picked].mean())
        rows.append(
            {"seed": seed, "auc": np.nanmean(aucs), "spearman": np.nanmean(rhos), "precision": np.mean(hits)}
        )
    return pd.DataFrame(rows)


def lead_times(runs: list, frame: pd.DataFrame, weights: tuple, tie_seed: int = 0) -> pd.DataFrame:
    """İlk-k politikası: her değerlendirmede en riskli k bileşen incelenir.

    Erken uyarı süresi = bozulma günü − bileşenin ilk kez ilk k'ya girdiği gün.
    Bozulmadan önce hiç ilk k'ya girmeyen bileşen "kaçırılmış" sayılır (süre 0).
    """
    frame = frame.assign(score=chronic_score(frame, *weights))
    rng = np.random.default_rng(tie_seed)
    rows = []
    for run in runs:
        by_seed = frame[frame["seed"] == run.seed]
        first_alert = {}
        for day, group in by_seed.groupby("day"):
            components = group["component"].to_numpy()
            for position in common.top_k(group["score"], TOP_K, rng):
                first_alert.setdefault(int(components[position]), int(day))
        first_day = assessment_days(run.config)[0]
        failing = [i for i, f in enumerate(run.fail_day) if f > first_day]
        leads = [max(0, int(run.fail_day[i]) - first_alert[i]) if i in first_alert else 0 for i in failing]
        caught = [i in first_alert for i in failing]
        rows.append({"seed": run.seed, "lead_days": np.mean(leads), "caught_share": np.mean(caught)})
    return pd.DataFrame(rows)


def comparison(data: dict) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Yöntem karşılaştırma tablosu, eşleştirilmiş fark tablosu ve tohum bazlı ham sonuçlar."""
    summary, per_seed = [], {}
    for scenario, content in data.items():
        for method, weights in METHODS.items():
            ranking = ranking_metrics(content["frame"], weights)
            leads = lead_times(content["runs"], content["frame"], weights)
            merged = ranking.merge(leads, on="seed")
            per_seed[(scenario, method)] = merged
            row = {"Senaryo": scenario, "Yöntem": method}
            for column, label in [("auc", "AUC"), ("spearman", "Spearman"), ("precision", f"İlk {TOP_K} isabeti"),
                                  ("lead_days", "Erken uyarı (gün)"), ("caught_share", "Yakalanan oran")]:
                mean, std = common.mean_std(merged[column])
                row[label] = f"{common.tr(mean, 3 if column != 'lead_days' else 0)} ± {common.tr(std, 3 if column != 'lead_days' else 0)}"
            summary.append(row)

    differences = []
    for scenario in data:
        for other, label_other in [(BASELINE, "yalnızca hasar"), (PREVIOUS, "v1")]:
            a, b = per_seed[(scenario, PROPOSED)], per_seed[(scenario, other)]
            for column, label, digits in [("auc", "AUC", 3), ("spearman", "Spearman", 3),
                                          ("precision", f"İlk {TOP_K} isabeti", 3), ("lead_days", "Erken uyarı (gün)", 1)]:
                mean, low, high = common.paired_ci(a[column], b[column])
                differences.append(
                    {
                        "Senaryo": scenario,
                        "Karşılaştırma": f"v2 − {label_other}",
                        "Ölçüt": label,
                        "Fark": common.tr(mean, digits),
                        "%95 güven aralığı": f"{common.tr(low, digits)} ile {common.tr(high, digits)}",
                        "v2'nin daha iyi olduğu tohum": f"{int((a[column] > b[column]).sum())}/{len(a)}",
                        "Fark sıfırdan ayrılıyor mu": bool(low > 0 or high < 0),
                    }
                )
    return pd.DataFrame(summary), pd.DataFrame(differences), per_seed


def comparison_figure(per_seed: dict):
    common.setup_plot()
    import matplotlib.pyplot as plt

    scenarios = list(SCENARIOS)
    shown = [(PREVIOUS, common.SERIES[1]), (BASELINE, common.SERIES[3]), (PROPOSED, common.SERIES[0])]
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 3.8))
    for ax, (column, title, limits) in zip(axes, [("auc", "AUC (yakında bozulacak bileşeni ayırt etme)", (0.0, 1.08)),
                                                   ("precision", f"İlk {TOP_K} bileşende isabet", (0.0, 1.08))]):
        width = 0.26
        for offset, (method, color) in enumerate(shown):
            stats = [common.mean_std(per_seed[(s, method)][column]) for s in scenarios]
            positions = np.arange(len(scenarios)) + (offset - 1) * (width + 0.02)
            bars = ax.bar(positions, [m for m, _ in stats], width, yerr=[sd for _, sd in stats], color=color,
                          error_kw={"ecolor": common.INK_2, "elinewidth": 1, "capsize": 3},
                          label=method if column == "auc" else None)
            for bar, (mean, sd) in zip(bars, stats):
                ax.text(bar.get_x() + bar.get_width() / 2, mean + sd + 0.01, common.tr(mean, 2),
                        ha="center", va="bottom", fontsize=8.5, color=common.INK)
        ax.set_xticks(np.arange(len(scenarios)), scenarios)
        ax.set_title(title, fontsize=10, loc="left", color=common.INK)
        ax.set_ylim(*limits)
        common.comma_axis(ax)
    axes[0].axhline(0.5, color=common.INK_2, linewidth=0.8, linestyle=":")
    axes[0].annotate("0,5 = rastgele sıralama", (-0.45, 0.5), xytext=(0, 3), textcoords="offset points",
                     fontsize=8, color=common.INK_2)
    fig.legend(loc="lower center", ncol=3, bbox_to_anchor=(0.5, -0.07))
    return common.save_figure(fig, "sekil_deney6_karsilastirma")


# ---------------------------------------------------------------- tanı: aynı hasar düzeyi içinde


def within_level_auc(data: dict) -> pd.DataFrame:
    """Aynı gün ve aynı hasar puanına (D) sahip bileşenler arasında alt puanların ayırt ediciliği.

    0,5 = bilgi yok; 0,5'in altı = puan yükseldikçe bozulma olasılığı azalıyor (ters yönlü).
    v1'in zayıf sonucunun nedenini bulmak için eklenmiştir; v2'nin tanımları bu çözümlemeye
    dayanır.
    """
    columns = {
        "v1 çevre (son 30 gün)": "E_v1",
        "v2 çevre (son 365 gün)": "E",
        "v1 eğilim (son 90 günde artış)": "T_egilim_v1",
        "v2 eğilim (yıllık artış hızı)": "T_egilim",
        "Bakım gecikmesi": "T_bakim",
    }
    rows = []
    for label, column in columns.items():
        row = {"Alt puan": label}
        for scenario, content in data.items():
            values = [
                common.auc(group[column], group["fails_soon"])
                for _, group in content["frame"].groupby(["seed", "day", "D"])
                if len(group) >= 4
            ]
            row[scenario] = float(np.nanmean(values))
        rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- duyarlılık


def sensitivity(data: dict) -> pd.DataFrame:
    """Ağırlık ızgarası (0,1 adım) üzerinde v2 tanımlarıyla ortalama AUC (ayar setinde)."""
    rows = []
    steps = np.round(np.arange(0, 1.01, 0.1), 1)
    for scenario, content in data.items():
        for w_d in steps:
            for w_e in steps:
                w_t = round(1 - w_d - w_e, 1) + 0.0
                if w_t < 0:
                    continue
                w_t = abs(w_t)
                mean, _ = common.mean_std(ranking_metrics(content["frame"], (w_d, w_e, w_t, "v2"))["auc"])
                rows.append({"Senaryo": scenario, "w_hasar": w_d, "w_cevre": w_e, "w_zaman": w_t, "AUC": mean})
    return pd.DataFrame(rows)


def sensitivity_summary(grid: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for scenario, part in grid.groupby("Senaryo", sort=False):
        part = part.sort_values("AUC", ascending=False).reset_index(drop=True)
        best = part.iloc[0]
        default = part[(part.w_hasar == 0.5) & (part.w_cevre == 0.3)].iloc[0]
        rows.append(
            {
                "Senaryo": scenario,
                "En iyi ağırlıklar (hasar/çevre/zaman)": f"{common.tr(best.w_hasar, 1)} / {common.tr(best.w_cevre, 1)} / {common.tr(best.w_zaman, 1)}",
                "En iyi AUC": common.tr(best.AUC, 3),
                "Seçilen ağırlıkların AUC'si": common.tr(default.AUC, 3),
                "Seçilenin sırası": f"{int(default.name) + 1}/{len(part)}",
                "En kötü AUC": common.tr(part.AUC.min(), 3),
            }
        )
    return pd.DataFrame(rows)


def sensitivity_figure(grid: pd.DataFrame):
    common.setup_plot()
    import matplotlib.pyplot as plt

    scenarios = list(SCENARIOS)
    low, high = grid["AUC"].min(), grid["AUC"].max()
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 4), sharey=True)
    for ax, scenario in zip(axes, scenarios):
        part = grid[grid["Senaryo"] == scenario]
        matrix = part.pivot(index="w_cevre", columns="w_hasar", values="AUC")
        image = ax.imshow(matrix.to_numpy(), origin="lower", cmap="Blues", vmin=low, vmax=high, aspect="auto",
                          extent=(-0.05, 1.05, -0.05, 1.05))
        ax.scatter([0.5], [0.3], s=90, facecolors="none", edgecolors=common.SERIES[1], linewidths=2)
        ax.annotate("Seçilen\n0,5 / 0,3 / 0,2", (0.5, 0.3), xytext=(0.62, 0.62), fontsize=9, color=common.INK,
                    arrowprops={"arrowstyle": "-", "color": common.INK_2, "linewidth": 0.8})
        ax.set_title(scenario, fontsize=10, loc="left", color=common.INK)
        ax.set_xlabel("Hasar ağırlığı")
        common.comma_axis(ax, "x")
        common.comma_axis(ax, "y")
        ax.grid(False)
    axes[0].set_ylabel("Çevre ağırlığı (kalan zaman ağırlığıdır)")
    bar = fig.colorbar(image, ax=axes, label="Ortalama AUC", shrink=0.9)
    common.comma_axis(bar.ax, "y", 2)
    return common.save_figure(fig, "sekil_duyarlilik")


# ---------------------------------------------------------------- sınıf dağılımı


def _classes(item, intensity, version: str) -> tuple[str, str]:
    """Bir satırın (ana sınıf, deprem dahil sınıf) çifti."""
    params = V1_PARAMS if version == "v1" else P
    damages = [DamageInput(SIM_DAMAGE_TYPE, item.max_severity)] if item.max_severity else []
    e, t = (item.E_v1, item.T_v1) if version == "v1" else (item.E, item.T)
    r, _ = risk_engine.chronic_risk(item.D, e, t, params)
    s, _ = seismic.seismic_score(intensity, params.typology_vulnerability[item.typology], item.D, params)
    main, _ = risk_engine.classify(r, damages, params)
    combined, _ = risk_engine.classify(risk_engine.combined_risk(r, s), damages, params)
    return main, combined


def class_distribution(data: dict) -> pd.DataFrame:
    """Son değerlendirme gününde sınıfların payı: v1 (deprem her zaman dahil) ve v2."""
    frame = data["Çevre ve bakım etkili"]["frame"]
    last = frame[frame["day"] == frame["day"].max()]
    class_names = [name for name, _ in reversed(RISK_CLASSES)]
    rows = []
    cases = [("v2 ana puan (bakım önceliği)", None, "v2", 0)]
    cases += [(f"v2 deprem dahil, şiddet {roman}", i, "v2", 1) for roman, i in [("VI", 6), ("VIII", 8), ("IX", 9)]]
    cases += [("v1 (deprem her zaman dahil), şiddet VIII", 8, "v1", 1)]
    for label, intensity, version, which in cases:
        counts = dict.fromkeys(class_names, 0)
        for item in last.itertuples():
            counts[_classes(item, intensity, version)[which]] += 1
        total = sum(counts.values())
        rows.append({"Durum": label, **{n: f"%{round(100 * c / total)}" for n, c in counts.items()}})
    return pd.DataFrame(rows)


def run() -> str:
    data = build_frames(TEST_SEEDS)
    summary, differences, per_seed = comparison(data)
    comparison_figure(per_seed)
    tuning = build_frames(TUNING_SEEDS)
    grid = sensitivity(tuning)
    grid.to_csv(common.OUTPUT / "tablo_duyarlilik_izgara.csv", index=False, encoding="utf-8-sig")
    sensitivity_figure(grid)

    config = SCENARIOS["Çevre ve bakım etkili"]
    frame = data["Çevre ve bakım etkili"]["frame"]
    fail_share = np.mean([(r.fail_day >= 0).mean() for r in data["Çevre ve bakım etkili"]["runs"]])
    return "\n\n".join(
        [
            "## Deney 6 – Temel yöntemle ve ilk sürümle karşılaştırma (simülasyon)",
            f"Kurulum: {N_SEEDS} bağımsız sınama çalıştırması (tohum 0–19), her birinde {config.n_components} bileşen ve "
            f"{config.n_days} gün. Değerlendirme {config.assess_every} günde bir yapılır. \"Yakında bozulacak\" = sonraki "
            f"{config.label_horizon} gün içinde gerçek hasarın {config.failure_level:.0f} düzeyini aşması. Süre boyunca "
            f"bileşenlerin ortalama %{round(100 * fail_share)}'i bozulur; değerlendirme anlarının "
            f"%{round(100 * frame['fails_soon'].mean())}'inde bileşen \"yakında bozulacak\" durumdadır. Bu deneyde deprem "
            "riski kapalıdır (yalnızca ana puan sınanır). v2'nin tanımları ve ağırlıkları ayrı ayar tohumlarında "
            "(100–119) incelenmiştir; bu tablolardaki tohumlar o incelemede kullanılmadı.",
            "Değerler: 20 çalıştırmanın ortalaması ± standart sapması. Eşit puanlar rastgele sıralanır.",
            common.save_table(summary, "tablo_deney6_karsilastirma"),
            "v2 ile yalnızca hasar yöntemi ve v1 arasındaki eşleştirilmiş farklar:",
            common.save_table(differences, "tablo_deney6_fark"),
            "![Karşılaştırma](sekil_deney6_karsilastirma.png)",
            "### Tanı: aynı hasar düzeyindeki bileşenler arasında alt puanların ayırt ediciliği",
            "Aynı gün aynı hasar puanına sahip bileşenler içinde hesaplanan AUC (sınama seti). 0,5 bilgi taşımadığını, "
            "0,5'in altı ters yönde çalıştığını gösterir.",
            common.save_table(within_level_auc(data), "tablo_deney6_tani", digits=3),
            "## Ağırlık duyarlılığı (ayar seti)",
            "v2 tanımlarıyla hasar, çevre ve zaman ağırlıkları 0,1 adımlarla değiştirilerek (toplam 1) ortalama AUC "
            "hesaplandı. Ağırlıklar bu tablodan sonra değiştirilmedi; AHP ile belirlenen 0,5 / 0,3 / 0,2 korundu.",
            common.save_table(sensitivity_summary(grid), "tablo_duyarlilik_ozet"),
            "![Duyarlılık](sekil_duyarlilik.png)",
            "## Sınıf dağılımı",
            "Son değerlendirme günündeki bileşenlerin sınıflara dağılımı (sınama seti, 20 çalıştırma birlikte). "
            "v2'de bakım önceliği deprem senaryosundan bağımsızdır; deprem dahil sınıf ayrıca gösterilir.",
            common.save_table(class_distribution(data), "tablo_sinif_dagilimi"),
        ]
    )


if __name__ == "__main__":
    print(run())
