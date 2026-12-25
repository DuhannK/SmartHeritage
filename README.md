# SmartHeritage

Dijital İkiz Tabanlı Akıllı Kültürel Miras İzleme ve Bakım Sistemi.

Tarihî yapıların bileşenlerini, hasarlarını, çevresel ölçümlerini ve bakım geçmişini
kaydeden; bu verilerden açıklanabilir bir risk puanı ve bakım önceliği üreten web
tabanlı bir karar destek prototipi.

> Bu yazılım bir karar destek aracıdır. Restorasyon talimatı vermez ve bir yapının
> mühendislik açısından güvenli olduğunu kanıtlamaz. Depodaki örnek veriler aksi
> belirtilmedikçe sentetiktir.

## Durum (sürüm 0.2, algoritma v2)

- [x] Risk motoru: hasar (D), çevre (E, son 365 gün), zaman (T, yıllık artış hızı + bakım gecikmesi),
      ana puan, ayrı deprem senaryosu riski, sınıf kuralları, açıklama
- [x] Veritabanı ve API (FastAPI + SQLite), kayıt düzeltme ve silme
- [x] Yapı ve hasar fotoğrafları
- [x] Arayüz: yapı karşılaştırma, yapı paneli, "ne olur?" deprem kaydırıcısı, bileşen sayfası,
      yazdırılabilir rapor
- [x] Gerçek hava verisi içe aktarma (Open-Meteo)
- [x] Simülatör ve deneyler (v1 ile v2 karşılaştırması dahil)

## v1'den v2'ye

Deneyler ilk sürümün (v1) "yalnızca hasara bak" yönteminden daha kötü sıraladığını gösterdi.
Nedenleri ve v2'deki düzeltmeler:

| Sorun (v1) | Düzeltme (v2) |
|---|---|
| Eğilim 90 gün sonra kendiliğinden sıfırlanıyor, risk sebepsiz düşüyordu | Eğilim = en fazla 3 yıllık geçmişten yıllık artış hızı |
| Çevre puanı son 30 güne bakıyor, mevsimi ölçüyordu | Çevre puanı son 365 güne bakar |
| Deprem riski her bileşene eklenip sınıfları yığıyordu | Bakım önceliği deprem senaryosundan bağımsız; deprem ayrıca ve "ne olur?" ile gösterilir |
| Göçmüş bileşen "Kritik" olmayabiliyordu | Şiddet 5 yapısal çatlak her zaman "Kritik" |
| Koruma kuralı renk değişimine de uygulanıyordu | Yalnızca yapısal çatlak ve malzeme kaybı |
| Açıklama deprem riski baskınken başka etkeni gösteriyordu | Açıklama deprem senaryosunu ayrı ve doğru anlatır |

Ağırlıklar (0,50 / 0,30 / 0,20) değişmedi. v2 tanımları ayrı ayar tohumlarında incelendi,
karşılaştırma bağımsız sınama tohumlarında yapıldı (bkz. `experiments/exp_simulation.py`).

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

Beş yapı, toplam 33 bileşen için yaklaşık 18 aylık ölçüm, hasar ve bakım kaydı ile her
yapıya bir senaryo depremi yükler:

| Yapı | Bileşen | Öne çıkan sentetik sorun | Senaryo / kayıtlı deprem |
|---|---|---|---|
| Diyarbakır Surları | 10 (kapılar, burçlar, duvar segmentleri) | Yapısal çatlak, malzeme kaybı | VIII / VII |
| Diyarbakır Ulu Camii | 5 (minare, cepheler, revaklar, şadırvan) | Nem, biyolojik oluşum | VIII / VII |
| Dicle (On Gözlü) Köprüsü | 6 (gözler, ayaklar, tabliye, kitabe cephesi) | Nehir nemi, ayaklarda malzeme kaybı | VIII / VII |
| Hasan Paşa Hanı | 6 (taç kapı, revaklar, odalar, dükkânlar, dam) | Dam örtüsünden sızan nem | VIII / VII |
| Kasımiye Medresesi (Mardin) | 6 (eyvan, kubbeler, revaklar, taç kapı, havuz) | Kalker taşta yüzey aşınması, havuz nemi | VII / VI |

Yapı adları, dönemleri, malzemeleri ve koordinatları yayımlanmış kaynaklardan alınmıştır.
Bileşen ayrımı, hasarlar, ölçümler, bakım kayıtları, yığma tipi atamaları ve depremler
sentetiktir ve veritabanında "sentetik" olarak işaretlenir.

**Görseller:** Her yapıya bir temsilî çizim, şiddeti 3'e ulaşmış hasarlara hasar türünü
gösteren temsilî bir görsel eklenir (toplam 37). Görseller `scripts/demo_images/` klasöründedir
ve `python -m scripts.make_demo_images` ile yeniden üretilebilir (cairocffi ve sistemde
libcairo gerekir; görseller depoda hazır olduğu için normal kullanımda gerekmez). Hepsinin
altında "gerçek fotoğraf değildir" yazar. Gerçek fotoğraflar arayüzden yüklenebilir.
`--reset` fotoğraf klasöründeki eski dosyaları da siler.

**v1'den yükseltirken:** Veritabanı tabloları değişti. Eski veritabanıyla sunucu açılmaz ve
ne yapılacağını söyler: `python -m scripts.seed_demo --reset`

## Gerçek hava verisi

```
python -m scripts.import_weather --structure 1                      (son 365 gün)
python -m scripts.import_weather --structure 1 --replace-synthetic  (sentetik ölçümleri siler)
```

Open-Meteo Historical Weather API'den (ERA5 yeniden analiz verisi) yapının koordinatı için
saatlik sıcaklık ve nem çeker; günde 4 ölçüm (03, 09, 15, 21) olarak "gerçek" etiketiyle
kaydeder. İnternet bağlantısı gerekir, anahtar gerekmez. Bu veri istasyon ölçümü değil, yaklaşık
11–25 km çözünürlüklü model verisidir; bir yapının bütün bileşenleri aynı değerleri alır.

## Fotoğraflar

Yapı ve hasar fotoğrafları arayüzden yüklenir (JPEG, PNG, WebP; en fazla 10 MB). Dosyalar
`data/uploads/` klasöründe tutulur (farklı klasör için `SMARTHERITAGE_PHOTOS`); bu klasör
depoya eklenmez.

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
app/services/risk_engine.py   D, E, T, ana puan, sınıf kuralları (veritabanından bağımsız)
app/services/seismic.py       Makrosismik hasar modeli, denetim sırası
app/services/explain.py       Risk açıklama metni
app/services/ahp.py           Ağırlık gerekçesi için AHP hesabı
app/services/assessment.py    Veritabanı kayıtlarını risk motoruna bağlar
app/database.py, models.py    SQLite bağlantısı ve tablolar
app/schemas.py                Giriş doğrulama ve çıkış şemaları
app/routers/                  API uçları (yapılar, kayıtlar, deprem, risk, fotoğraflar)
app/main.py                   FastAPI uygulaması
static/                       Arayüz (HTML, CSS, JS) ve Plotly.js (static/vendor)
scripts/seed_demo.py          Sentetik örnek veri (5 yapı, 33 bileşen)
scripts/make_demo_images.py   Temsilî yapı ve hasar görsellerini üretir
scripts/demo_images/          Üretilmiş temsilî görseller (PNG)
scripts/import_weather.py     Open-Meteo'dan gerçek hava verisi
simulator/climate.py          Sentetik iklim üreteci
simulator/degradation.py      Bozulma simülatörü (gizli gerçek hasar, denetimler)
experiments/                  Deney betikleri ve çıktıları
tests/                        Birim ve API testleri
```

## Dayandığı ana makale

Cinquepalmi, F., & Tiburcio, V. A. (2023). Sustainable Restoration of Cultural Heritage
in the digital era. *VITRUVIO*, 8(2), 76–87. https://doi.org/10.4995/vitruvio-ijats.2023.20545
