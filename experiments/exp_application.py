"""Deney 2 ve 3: örnek veriyle bakım önceliği ve riskin zamana bağlı değişimi.

Diyarbakır Surları örnek verisi sabit bir tarihle bellek içi veritabanına yüklenir;
böylece sonuçlar her çalıştırmada aynıdır. Veriler sentetiktir.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401
from app.database import Base, make_engine
from app.services import assessment
from experiments import common
from scripts.seed_demo import seed

NOW = datetime(2026, 11, 16, 12, 0)
TRACKED = ["Keçi Burcu", "Mardin Kapı", "Dağ Kapı", "Nur Burcu"]
HISTORY_DAYS, STEP_DAYS = 540, 15


def demo_session():
    engine = make_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    structure = seed(db, NOW)
    db.commit()
    return db, structure


def priority_table(db, structure) -> pd.DataFrame:
    items = assessment.priorities(db, structure.components, NOW)
    by_damage = sorted(items, key=lambda i: (-i["d"], i["component_id"]))
    damage_rank = {item["component_id"]: rank for rank, item in enumerate(by_damage, start=1)}
    return pd.DataFrame(
        [{"Sıra": i["rank"], "Bileşen": i["component_name"], "Risk": i["r"], "Kronik": i["r_chronic"],
          "Sismik": i["s"], "Hasar (D)": i["d"], "Sınıf": i["risk_class"],
          "Yalnızca hasara göre sıra": damage_rank[i["component_id"]]} for i in items]
    )


def history(db, structure) -> pd.DataFrame:
    rows = []
    for component in structure.components:
        if component.name not in TRACKED:
            continue
        for back in range(HISTORY_DAYS, -1, -STEP_DAYS):
            moment = NOW - timedelta(days=back)
            result, _ = assessment.compute(db, component, moment)
            rows.append({"Bileşen": component.name, "Tarih": moment.date(), "D": result.d, "E": result.e,
                         "T": result.t, "Kronik": result.r_chronic, "Sismik": result.s, "Risk": result.r,
                         "Sınıf": result.risk_class})
    return pd.DataFrame(rows)


def history_figure(frame: pd.DataFrame):
    common.setup_plot()
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 3.8))
    for name, color in zip(TRACKED, common.SERIES):
        part = frame[frame["Bileşen"] == name]
        ax.plot(part["Tarih"], part["Risk"], color=color, linewidth=2)
        ax.annotate(name, (part["Tarih"].iloc[-1], part["Risk"].iloc[-1]), xytext=(6, 0),
                    textcoords="offset points", va="center", fontsize=9, color=common.INK)
    for level, label in [(25, "Orta"), (50, "Yüksek"), (75, "Kritik")]:
        ax.axhline(level, color=common.INK_2, linewidth=0.8, linestyle=":")
        ax.annotate(f"{label} eşiği", (frame["Tarih"].min(), level), xytext=(2, 3), textcoords="offset points",
                    fontsize=8, color=common.INK_2)
    ax.set_ylim(0, 100)
    ax.set_ylabel("Risk puanı")
    ax.grid(False)
    ax.margins(x=0.02)
    import matplotlib.dates as mdates

    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=3))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%m.%Y"))
    fig.subplots_adjust(right=0.82)
    return common.save_figure(fig, "sekil_deney3_risk_zaman")


def run() -> str:
    db, structure = demo_session()
    priorities = priority_table(db, structure)
    series = history(db, structure)
    series.to_csv(common.OUTPUT / "tablo_deney3_zaman_serisi.csv", index=False, encoding="utf-8-sig")
    history_figure(series)
    quarterly = series[series["Tarih"].isin(sorted(series["Tarih"].unique())[::6])]
    wide = quarterly.pivot(index="Tarih", columns="Bileşen", values="Risk")[TRACKED].reset_index()
    wide["Tarih"] = wide["Tarih"].map(lambda d: d.strftime("%d.%m.%Y"))
    changed = int((priorities["Sıra"] != priorities["Yalnızca hasara göre sıra"]).sum())
    db.close()
    return "\n\n".join(
        [
            "## Deney 2 – Bakım önceliğinin belirlenmesi",
            f"Diyarbakır Surları sentetik örnek verisi, {NOW:%d.%m.%Y} itibarıyla; senaryo deprem şiddeti VIII.",
            common.save_table(priorities, "tablo_deney2_oncelik", digits=1),
            f"{len(priorities)} bileşenin {changed} tanesinde önerilen sıra, yalnızca hasar puanına göre sıradan farklıdır.",
            "## Deney 3 – Zamana bağlı değişimin izlenmesi",
            f"Dört bileşenin son {HISTORY_DAYS} gündeki risk puanı ({STEP_DAYS} günde bir hesaplandı; tabloda 90 günde bir).",
            common.save_table(wide, "tablo_deney3_ozet", digits=1),
            "![Risk zaman serisi](sekil_deney3_risk_zaman.png)",
        ]
    )


if __name__ == "__main__":
    print(run())
