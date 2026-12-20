"""Tüm deneyleri çalıştırır ve sonuçları experiments/output/ klasörüne yazar.

Kullanım:  python -m experiments.run_all

Çıktılar: sonuclar.md (tüm tablolar), tablo_*.csv, sekil_*.png.
Simülasyon deneyleri sabit tohumlarla çalışır ve tekrarlanabilir; performans ölçümleri
çalıştırılan bilgisayara göre değişir.
"""
from __future__ import annotations

import time
from datetime import datetime

from app.config import DEFAULT_PARAMS
from experiments import common, exp_algorithm, exp_application, exp_performance, exp_seismic, exp_simulation

HEADER = """# SmartHeritage – Deney Sonuçları

Üretim zamanı: {when}. Parametre sürümü: {version}.

Bu dosya `python -m experiments.run_all` komutuyla otomatik üretilir; elle düzenlenmez.

Tüm deneyler sentetik veriyle yapılmıştır. Sonuçlar algoritmanın ve yazılımın teknik
davranışını gösterir; gerçek yapılarda hasar tahmin doğruluğu veya restorasyon başarısı
hakkında kanıt değildir.
"""


def main() -> None:
    common.OUTPUT.mkdir(parents=True, exist_ok=True)
    sections = [HEADER.format(when=datetime.now().strftime("%d.%m.%Y %H:%M"), version=DEFAULT_PARAMS.version)]
    for module in (exp_algorithm, exp_application, exp_performance, exp_simulation, exp_seismic):
        started = time.perf_counter()
        sections.append(module.run())
        print(f"{module.__name__}: {time.perf_counter() - started:.1f} sn")
    path = common.OUTPUT / "sonuclar.md"
    path.write_text("\n\n".join(sections) + "\n", encoding="utf-8")
    print(f"Sonuçlar yazıldı: {path}")


if __name__ == "__main__":
    main()
