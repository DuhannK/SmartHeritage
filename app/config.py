"""Sürümlü risk parametreleri.

Buradaki tüm sayılar prototipin başlangıç parametreleridir; evrensel kabul görmüş
restorasyon standartları değildir. Her risk kaydı hangi parametre sürümüyle
hesaplandığını saklar, böylece duyarlılık deneyleri izlenebilir kalır.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping


def _frozen(d: dict) -> Mapping:
    return MappingProxyType(dict(d))


# Hasar türü kodu -> (görünen ad, ağırlık)
DAMAGE_TYPES: Mapping[str, tuple[str, float]] = _frozen(
    {
        "yapisal_catlak": ("Yapısal çatlak", 1.0),
        "malzeme_kaybi": ("Malzeme kaybı / bozulma", 0.9),
        "nem_rutubet": ("Nem ve rutubet", 0.7),
        "yuzey_asinmasi": ("Yüzey aşınması", 0.6),
        "biyolojik_olusum": ("Biyolojik oluşum", 0.5),
        "renk_degisimi": ("Renk değişimi", 0.3),
        "diger": ("Diğer", 0.5),
    }
)

# Yığma tipi -> (görünen ad, kırılganlık indeksi V)
# Değerler: Giovinazzi & Lagomarsino (2004), Tablo 5, en olası değerler.
MASONRY_TYPOLOGIES: Mapping[str, tuple[str, float]] = _frozen(
    {
        "moloz_tas": ("Moloz taş", 0.873),
        "basit_tas": ("Basit taş", 0.74),
        "masif_tas": ("Masif taş", 0.616),
    }
)

# Koruma kuralının uygulandığı yapısal hasar türleri
STRUCTURAL_DAMAGE_TYPES: tuple[str, ...] = ("yapisal_catlak", "malzeme_kaybi")

# Sınıf adı ve alt sınırı (dahil), büyükten küçüğe. Eşikler: Ortiz & Ortiz (2016).
RISK_CLASSES: tuple[tuple[str, float], ...] = (
    ("Kritik", 75.0),
    ("Yüksek", 50.0),
    ("Orta", 25.0),
    ("Düşük", 10.0),
    ("Çok düşük", 0.0),
)


@dataclass(frozen=True)
class RiskParams:
    """v2: deney bulgularına göre düzeltilmiş parametreler.

    v1'den farklar (gerekçe: proje dokümanı "03-deney-bulgulari-v1"):
    - Eğilim, 90 günlük artış yerine en fazla 3 yıllık geçmişten hesaplanan yıllık artış
      hızıdır; 90 gün sonra kendiliğinden sıfırlanan "testere dişi" davranışı kalkar.
    - Çevre puanı son 30 gün yerine son 365 güne bakar; mevsimi değil maruziyeti ölçer.
    - Kronik risk ağırlıkları, sınama setinden ayrı bir simülasyon setinde ayarlanmıştır
      (experiments/exp_simulation.py, ayar tohumları 100–119).
    - Deprem riski ana puana katılmaz; ayrı gösterilir ve istenirse birleştirilir.
    - Tek başına 100 puanlık hasar (şiddet 5 yapısal çatlak) her zaman "Kritik"tir;
      koruma kuralı yalnızca yapısal hasar türlerine uygulanır.
    """

    version: str = "v2"

    # Hasar puanı D
    damage_weights: Mapping[str, float] = field(
        default_factory=lambda: _frozen({k: v[1] for k, v in DAMAGE_TYPES.items()})
    )

    # Çevresel puan E (son 365 gün)
    env_window_days: int = 365
    w_humidity: float = 0.45
    w_freeze_thaw: float = 0.35
    w_thermal: float = 0.20
    humidity_threshold_pct: float = 75.0
    freeze_thaw_max_cycles: float = 60.0  # yılda 60 döngü = 100
    thermal_max_range_c: float = 20.0

    # Zamansal puan T
    trend_window_days: int = 1095        # yıllık hız en fazla son 3 yıldan hesaplanır
    trend_min_days: int = 90             # bundan kısa geçmişle eğilim hesaplanmaz
    trend_max_rate_per_year: float = 40.0  # yılda +40 hasar puanı = 100
    maintenance_max_months: float = 60.0
    w_trend: float = 0.6
    w_maintenance: float = 0.4

    # Kronik risk ağırlıkları (ayar setinde seçildi; bkz. exp_simulation.tune_weights)
    w_damage: float = 0.50
    w_env: float = 0.30
    w_time: float = 0.20

    # Sismik
    typology_vulnerability: Mapping[str, float] = field(
        default_factory=lambda: _frozen({k: v[1] for k, v in MASONRY_TYPOLOGIES.items()})
    )
    damage_vulnerability_gain: float = 0.10  # V = V_tip + gain * D/100 (varsayım)
    inspection_min_mu_d: float = 0.5  # bu değerin altında deprem sonrası işaret üretilmez

    # Sınıf kuralları
    collapse_item_score: float = 100.0  # tek hasar bu puana ulaşırsa sınıf "Kritik"
    severity_guard_enabled: bool = True
    severity_guard_level: int = 5
    severity_guard_min_class: str = "Yüksek"
    severity_guard_types: tuple[str, ...] = STRUCTURAL_DAMAGE_TYPES


V1_PARAMS = RiskParams(
    version="v1",
    env_window_days=30,
    freeze_thaw_max_cycles=15.0,
    collapse_item_score=1000.0,  # v1'de göçme kuralı yoktu
    severity_guard_types=tuple(DAMAGE_TYPES),
)

DEFAULT_PARAMS = RiskParams()
