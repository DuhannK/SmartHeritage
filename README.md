# SmartHeritage

Dijital İkiz Tabanlı Akıllı Kültürel Miras İzleme ve Bakım Sistemi.

Tarihî yapıların bileşenlerini, hasarlarını, çevresel ölçümlerini ve bakım geçmişini
kaydeden; bu verilerden açıklanabilir bir risk puanı ve bakım önceliği üreten web
tabanlı bir karar destek prototipi.

> Bu yazılım bir karar destek aracıdır. Restorasyon talimatı vermez ve bir yapının
> mühendislik açısından güvenli olduğunu kanıtlamaz. Depodaki örnek veriler aksi
> belirtilmedikçe sentetiktir.

## Durum

- [x] Risk motoru (D, E, T, sismik S, toplam R, sınıflandırma, açıklama)
- [x] Veritabanı ve API (FastAPI + SQLite)
- [x] Arayüz ve izleme paneli
- [x] Simülatör ve deneyler

## Kurulum

```
python -m venv .venv
.venv\Scripts\activate        (Windows)
pip install -r requirements.txt
```

## Çalıştırma

```
uvicorn app.main:app --reload
```

Arayüz: http://127.0.0.1:8000  
Etkileşimli API belgeleri: http://127.0.0.1:8000/docs

## Örnek veri

```
python -m scripts.seed_demo            (veritabanı boşsa yükler)
python -m scripts.seed_demo --reset    (tüm veriyi silip yeniden yükler)
```

Diyarbakır Surları için 10 bileşen, yaklaşık 18 aylık ölçüm, hasar ve bakım kaydı ile bir
senaryo depremi yükler. Bileşen adları gerçektir; diğer tüm veriler sentetiktir ve
veritabanında böyle işaretlenir.

Veritabanı ilk çalıştırmada `data/smartheritage.db` olarak oluşturulur. Farklı bir dosya
için `SMARTHERITAGE_DB` ortam değişkeni kullanılabilir (ör. `sqlite:///data/deneme.db`).

## Deneyler

```
python -m experiments.run_all
```

Tüm deneyleri çalıştırır (yaklaşık 1–2 dakika) ve `experiments/output/` klasörüne
`sonuclar.md`, tablo (CSV) ve şekil (PNG) dosyalarını yazar. Simülasyon deneyleri sabit
tohumlarla tekrarlanabilir; performans ölçümleri bilgisayara göre değişir.

## Testler

```
pytest
```

## Yapı

```
app/config.py                 Sürümlü risk parametreleri
app/services/risk_engine.py   D, E, T, R hesapları (veritabanından bağımsız)
app/services/seismic.py       Makrosismik hasar modeli, denetim sırası
app/services/explain.py       Risk açıklama metni
app/services/ahp.py           Ağırlık gerekçesi için AHP hesabı
app/services/assessment.py    Veritabanı kayıtlarını risk motoruna bağlar
app/database.py, models.py    SQLite bağlantısı ve tablolar
app/schemas.py                Giriş doğrulama ve çıkış şemaları
app/routers/                  API uçları (yapılar, kayıtlar, deprem, risk)
app/main.py                   FastAPI uygulaması
static/                       Arayüz (HTML, CSS, JS) ve Plotly.js (static/vendor)
scripts/seed_demo.py          Sentetik örnek veri
simulator/climate.py          Sentetik iklim üreteci
simulator/degradation.py      Bozulma simülatörü (gizli gerçek hasar, denetimler)
experiments/                  Deney betikleri ve çıktıları
tests/                        Birim ve API testleri
```

## Dayandığı ana makale

Cinquepalmi, F., & Tiburcio, V. A. (2023). Sustainable Restoration of Cultural Heritage
in the digital era. *VITRUVIO*, 8(2), 76–87. https://doi.org/10.4995/vitruvio-ijats.2023.20545
