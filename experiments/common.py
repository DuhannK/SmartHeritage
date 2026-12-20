"""Deney betiklerinin ortak araçları: çıktı klasörü, tablolar, ölçütler, grafik stili."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

OUTPUT = Path(__file__).resolve().parent / "output"

# Grafik renkleri (arayüzle aynı)
INK, INK_2, RULE = "#22262b", "#565c64", "#dde1e4"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]
RISK_COLORS = {"Çok düşük": "#8a9097", "Düşük": "#0ca30c", "Orta": "#fab219", "Yüksek": "#ec835a", "Kritik": "#d03b3b"}

T_CRITICAL_95 = {5: 2.776, 10: 2.262, 20: 2.093, 30: 2.045}  # serbestlik derecesi n-1 için


def setup_plot() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "text.color": INK,
            "axes.labelcolor": INK_2,
            "axes.edgecolor": RULE,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "axes.grid.axis": "y",
            "grid.color": RULE,
            "grid.linewidth": 0.8,
            "axes.axisbelow": True,
            "xtick.color": INK_2,
            "ytick.color": INK_2,
            "legend.frameon": False,
            "figure.dpi": 100,
            "savefig.dpi": 200,
            "savefig.bbox": "tight",
        }
    )


def comma_axis(ax, axis: str = "y", digits: int = 1) -> None:
    """Eksen sayılarını Türkçe ondalık virgülle yazar."""
    from matplotlib.ticker import FuncFormatter

    target = ax.yaxis if axis == "y" else ax.xaxis
    target.set_major_formatter(FuncFormatter(lambda value, _: f"{value:.{digits}f}".replace(".", ",")))


def save_figure(fig, name: str) -> Path:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    path = OUTPUT / f"{name}.png"
    fig.savefig(path)
    plt.close(fig)
    return path


def tr(value, digits: int = 2) -> str:
    """Sayıyı Türkçe ondalık virgülle yazar."""
    if isinstance(value, (bool, np.bool_)):
        return "Evet" if value else "Hayır"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        if np.isnan(value):
            return "–"
        return f"{value:.{digits}f}".replace(".", ",")
    return str(value)


def markdown_table(frame: pd.DataFrame, digits: int = 2) -> str:
    header = "| " + " | ".join(str(c) for c in frame.columns) + " |"
    rule = "|" + "|".join("---" for _ in frame.columns) + "|"
    body = ["| " + " | ".join(tr(v, digits) for v in row) + " |" for row in frame.itertuples(index=False)]
    return "\n".join([header, rule, *body])


def save_table(frame: pd.DataFrame, name: str, digits: int = 2) -> str:
    """Tabloyu CSV olarak kaydeder ve Markdown metnini döndürür."""
    OUTPUT.mkdir(parents=True, exist_ok=True)
    frame.to_csv(OUTPUT / f"{name}.csv", index=False, encoding="utf-8-sig")
    return markdown_table(frame, digits)


# ---------------------------------------------------------------- ölçütler


def auc(scores, labels) -> float:
    """ROC eğrisi altındaki alan (eşit puanlar yarım sayılır). Tek sınıf varsa NaN."""
    scores = pd.Series(np.asarray(scores, dtype=float))
    labels = np.asarray(labels, dtype=bool)
    positives, negatives = labels.sum(), (~labels).sum()
    if positives == 0 or negatives == 0:
        return float("nan")
    ranks = scores.rank(method="average").to_numpy()
    return float((ranks[labels].sum() - positives * (positives + 1) / 2) / (positives * negatives))


def spearman(a, b) -> float:
    a, b = pd.Series(np.asarray(a, dtype=float)), pd.Series(np.asarray(b, dtype=float))
    if a.nunique() < 2 or b.nunique() < 2:
        return float("nan")
    return float(a.rank().corr(b.rank()))


def top_k(scores, k: int, rng) -> np.ndarray:
    """En yüksek k puanın konumları; eşit puanlar rastgele sıralanır."""
    scores = np.asarray(scores, dtype=float)
    order = np.lexsort((rng.random(len(scores)), -scores))
    return order[:k]


def mean_std(values) -> tuple[float, float]:
    values = np.asarray(values, dtype=float)
    values = values[~np.isnan(values)]
    return float(values.mean()), float(values.std(ddof=1)) if len(values) > 1 else 0.0


def paired_ci(a, b) -> tuple[float, float, float]:
    """Eşleştirilmiş fark (a - b): ortalama ve %95 güven aralığı (t dağılımı)."""
    diff = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    diff = diff[~np.isnan(diff)]
    n = len(diff)
    t = T_CRITICAL_95.get(n, 1.96)
    half = t * diff.std(ddof=1) / np.sqrt(n)
    return float(diff.mean()), float(diff.mean() - half), float(diff.mean() + half)
