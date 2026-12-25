# SmartHeritage – Deney Sonuçları

Üretim zamanı: 25.12.2026 17:59. Parametre sürümü: v2.

Bu dosya `python -m experiments.run_all` komutuyla otomatik üretilir; elle düzenlenmez.

Tüm deneyler sentetik veriyle yapılmıştır. Sonuçlar algoritmanın ve yazılımın teknik
davranışını gösterir; gerçek yapılarda hasar tahmin doğruluğu veya restorasyon başarısı
hakkında kanıt değildir.


## Deney 1 – Risk algoritmasının test edilmesi

Elle doğrulanabilir durumlar (E ve T doğrudan verilmiştir). Ana puan bakım önceliğini ve sınıfı belirler; deprem riski ayrı hesaplanır ve istenirse ana puanla birleştirilir.

| Durum | D | E | T | Ana puan | Sınıf | Kural | Deprem riski | Deprem dahil | Deprem dahil sınıf |
|---|---|---|---|---|---|---|---|---|---|
| Hasarsız, deprem senaryosu yok | 0,0 | 0,0 | 0,0 | 0,0 | Çok düşük | – | 0,0 | 0,0 | Çok düşük |
| Plan örneği: D=80, E=70, T=60 | 80,0 | 70,0 | 60,0 | 73,0 | Yüksek | – | 0,0 | 73,0 | Yüksek |
| Aynı bileşen, senaryo şiddeti VIII | 80,0 | 70,0 | 60,0 | 73,0 | Yüksek | – | 34,2 | 80,6 | Kritik |
| İki hasar birlikte (çatlak 4 + nem 3) | 88,4 | 50,0 | 50,0 | 69,2 | Yüksek | – | 0,0 | 69,2 | Yüksek |
| Ağır malzeme kaybı, çevre ve zaman düşük | 90,0 | 10,0 | 0,0 | 48,0 | Yüksek | Koruma kuralı | 0,0 | 48,0 | Yüksek |
| Göçmüş bileşen, çevre ve zaman sıfır | 100,0 | 0,0 | 0,0 | 50,0 | Kritik | Göçme kuralı | 0,0 | 50,0 | Kritik |
| Renk değişimi şiddet 5 (yapısal değil) | 30,0 | 20,0 | 20,0 | 25,0 | Orta | – | 0,0 | 25,0 | Orta |
| Hasarsız moloz taş, senaryo şiddeti IX | 0,0 | 0,0 | 0,0 | 0,0 | Çok düşük | – | 76,5 | 76,5 | Kritik |
| Hasarsız masif taş, senaryo şiddeti VI | 0,0 | 0,0 | 0,0 | 0,0 | Çok düşük | – | 5,6 | 5,6 | Çok düşük |

Rastgele üretilen 20000 girdiyle özellik kontrolleri:

| Özellik | Denenen | Sağlanan | Başarı |
|---|---|---|---|
| Puanlar 0–100 aralığında | 20000 | 20000 | %100,0 |
| Şiddet artınca ana puan azalmaz | 20000 | 20000 | %100,0 |
| Yeni hasar eklenince D azalmaz | 20000 | 20000 | %100,0 |
| D en büyük tekil hasardan küçük değil | 20000 | 20000 | %100,0 |
| E artınca ana puan azalmaz | 20000 | 20000 | %100,0 |
| T artınca ana puan azalmaz | 20000 | 20000 | %100,0 |
| Deprem şiddeti artınca deprem dahil puan azalmaz | 20000 | 20000 | %100,0 |
| Deprem senaryosu ana puanı değiştirmez | 20000 | 20000 | %100,0 |
| Puan artınca sınıf düşmez | 20000 | 20000 | %100,0 |

## Deney 2 – Bakım önceliğinin belirlenmesi

Diyarbakır Surları sentetik örnek verisi, 16.11.2026 itibarıyla. Sıralama ana puana göredir; deprem riski (senaryo şiddeti VIII) ayrı sütunda gösterilir.

| Sıra | Bileşen | Ana puan | Sınıf | Hasar (D) | Deprem riski (VIII) | Deprem dahil | v1 sırası | Yalnızca hasara göre sıra |
|---|---|---|---|---|---|---|---|---|
| 1 | Keçi Burcu | 83,3 | Kritik | 96,0 | 52,7 | 98,6 | 2 | 1 |
| 2 | İçkale Duvar Segmenti | 77,1 | Kritik | 87,1 | 68,6 | 100,0 | 1 | 2 |
| 3 | Mardin Kapı | 69,9 | Yüksek | 76,8 | 50,1 | 86,0 | 4 | 3 |
| 4 | Dicle Yönü Duvar Segmenti | 63,5 | Yüksek | 69,2 | 66,5 | 92,0 | 3 | 4 |
| 5 | Ulu Beden Burcu | 54,0 | Yüksek | 59,0 | 31,7 | 62,6 | 5 | 5 |
| 6 | Dağ Kapı | 41,7 | Orta | 43,7 | 30,0 | 51,3 | 7 | 6 |
| 7 | Yedi Kardeş Burcu | 30,2 | Orta | 24,0 | 27,8 | 41,0 | 8 | 7 |
| 8 | Yeni Kapı | 29,3 | Orta | 20,0 | 42,4 | 51,6 | 6 | 8 |
| 9 | Urfa Kapı | 22,7 | Düşük | 12,0 | 26,5 | 34,9 | 9 | 9 |
| 10 | Nur Burcu | 14,9 | Düşük | 0,0 | 25,2 | 29,3 | 10 | 10 |

10 bileşenin 0 tanesinde v2 sırası yalnızca hasar puanına göre sıradan, 7 tanesinde v1 sırasından farklıdır. v1'de deprem riski sıralamaya her zaman katıldığı için hasarı az ama kırılgan bileşenler öne çıkıyordu; v2'de bakım önceliği deprem senaryosundan bağımsızdır.

## Deney 3 – Zamana bağlı değişimin izlenmesi

Dört bileşenin son 540 gündeki risk puanı (15 günde bir hesaplandı; tabloda 90 günde bir).

| Tarih | Keçi Burcu | Mardin Kapı | Dağ Kapı | Nur Burcu |
|---|---|---|---|---|
| 25.05.2025 | 9,9 | 3,5 | 1,5 | 10,2 |
| 23.08.2025 | 32,3 | 16,3 | 17,5 | 12,3 |
| 21.11.2025 | 44,5 | 16,4 | 28,3 | 12,0 |
| 19.02.2026 | 53,3 | 59,0 | 37,5 | 22,9 |
| 20.05.2026 | 78,4 | 59,2 | 34,4 | 22,7 |
| 18.08.2026 | 77,6 | 57,4 | 42,2 | 22,7 |
| 16.11.2026 | 83,3 | 69,9 | 41,7 | 14,9 |

![Risk zaman serisi](sekil_deney3_risk_zaman.png)

## Deney 4 – Sistem performansı

Ortam: Python 3.13.1, Windows AMD64. Veritabanında 5 yapı, 33 bileşen ve yaklaşık 71.400 ölçüm vardır; risk hesabı her bileşen için son 365 günün ölçümlerini okur. Süreler ağ gecikmesi içermez ve bilgisayara göre değişir.

| İşlem | Tekrar | Ortalama (ms) | Ortanca (ms) | %95 (ms) | En uzun (ms) | Hata |
|---|---|---|---|---|---|---|
| Yapı listesi (GET) | 100 | 3,8 | 3,7 | 4,3 | 5,1 | 0 |
| Bileşen riski (GET) | 100 | 9,9 | 9,6 | 11,4 | 15,6 | 0 |
| Risk geçmişi, 13 nokta (GET) | 30 | 43,1 | 41,3 | 44,9 | 89,2 | 0 |
| Öncelik sıralaması, 10 bileşen (GET) | 30 | 52,1 | 49,1 | 50,6 | 99,3 | 0 |
| Yapı paneli (GET) | 30 | 51,0 | 49,0 | 50,8 | 99,7 | 0 |
| Ölçüm kaydı (POST) | 100 | 23,1 | 19,9 | 36,3 | 68,7 | 0 |
| Hasar kaydı (POST) | 100 | 35,8 | 35,9 | 44,7 | 63,5 | 0 |
| Toplu ölçüm, 1000 satır (POST) | 5 | 97,5 | 87,8 | 94,8 | 139,7 | 0 |
| Ne olur? deprem senaryosu, şiddet IX (GET) | 30 | 91,1 | 84,3 | 137,3 | 138,7 | 0 |
| Yapı karşılaştırma, tüm yapılar (GET) | 30 | 200,5 | 188,1 | 242,3 | 247,2 | 0 |
| Fotoğraf yükleme, 200 KB (POST) | 30 | 28,1 | 28,3 | 33,2 | 33,6 | 0 |

Toplam 585 geçerli istekte hata sayısı: 0.

## Deney 5 – Hatalı ve eksik verilerin kontrolü

| Hatalı girdi | Beklenen | Alınan | Sonuç |
|---|---|---|---|
| Boş yapı adı | 422 | 422 | Reddedildi |
| Zorunlu alan eksik (yapı adı) | 422 | 422 | Reddedildi |
| Deprem şiddeti aralık dışı (13) | 422 | 422 | Reddedildi |
| Enlem aralık dışı | 422 | 422 | Reddedildi |
| Bilinmeyen yığma tipi | 422 | 422 | Reddedildi |
| Hasar şiddeti 0 | 422 | 422 | Reddedildi |
| Hasar şiddeti 6 | 422 | 422 | Reddedildi |
| Hasar şiddeti metin | 422 | 422 | Reddedildi |
| Hasar şiddeti eksik | 422 | 422 | Reddedildi |
| Bilinmeyen hasar türü | 422 | 422 | Reddedildi |
| Gelecek tarihli hasar | 422 | 422 | Reddedildi |
| Geçersiz veri kaynağı | 422 | 422 | Reddedildi |
| Geçersiz tarih biçimi | 422 | 422 | Reddedildi |
| Boş ölçüm | 422 | 422 | Reddedildi |
| Nem %101 | 422 | 422 | Reddedildi |
| Nem negatif | 422 | 422 | Reddedildi |
| Sıcaklık 75 °C | 422 | 422 | Reddedildi |
| Sıcaklık metin | 422 | 422 | Reddedildi |
| Gelecek tarihli ölçüm | 422 | 422 | Reddedildi |
| Toplu ölçümde tek hatalı satır | 422 | 422 | Reddedildi |
| Boş toplu ölçüm | 422 | 422 | Reddedildi |
| Geçersiz bakım türü | 422 | 422 | Reddedildi |
| Deprem şiddeti 0 | 422 | 422 | Reddedildi |
| Deprem şiddeti eksik | 422 | 422 | Reddedildi |
| Olmayan bileşene hasar | 404 | 404 | Reddedildi |
| Olmayan bileşene ölçüm | 404 | 404 | Reddedildi |
| Olmayan yapıya bileşen | 404 | 404 | Reddedildi |
| Olmayan depreme bağlı hasar | 404 | 404 | Reddedildi |
| Geçersiz JSON gövdesi | 422 | 422 | Reddedildi |
| Ne olur? şiddeti 13 | 422 | 422 | Reddedildi |
| Ölçüm düzeltmede nem %150 | 422 | 422 | Reddedildi |
| Hasarın tek gözlemini silme | 409 | 409 | Reddedildi |
| Fotoğraf yerine metin dosyası | 415 | 415 | Reddedildi |
| JPEG diye gönderilen sahte dosya | 415 | 415 | Reddedildi |
| Boş fotoğraf dosyası | 422 | 422 | Reddedildi |
| Ters tarih aralığı (risk geçmişi) | 422 | 422 | Reddedildi |

36 hatalı girdinin 36 tanesi beklenen kodla reddedildi. Denemelerden sonra veritabanındaki kayıt sayıları değişmedi.

## Deney 6 – Temel yöntemle ve ilk sürümle karşılaştırma (simülasyon)

Kurulum: 20 bağımsız sınama çalıştırması (tohum 0–19), her birinde 60 bileşen ve 900 gün. Değerlendirme 30 günde bir yapılır. "Yakında bozulacak" = sonraki 180 gün içinde gerçek hasarın 80 düzeyini aşması. Süre boyunca bileşenlerin ortalama %40'i bozulur; değerlendirme anlarının %13'inde bileşen "yakında bozulacak" durumdadır. Bu deneyde deprem riski kapalıdır (yalnızca ana puan sınanır). v2'nin tanımları ve ağırlıkları ayrı ayar tohumlarında (100–119) incelenmiştir; bu tablolardaki tohumlar o incelemede kullanılmadı.

Değerler: 20 çalıştırmanın ortalaması ± standart sapması. Eşit puanlar rastgele sıralanır.

| Senaryo | Yöntem | AUC | Spearman | İlk 5 isabeti | Erken uyarı (gün) | Yakalanan oran |
|---|---|---|---|---|---|---|
| Çevre ve bakım etkili | v2 (önerilen) | 0,938 ± 0,016 | 0,638 ± 0,058 | 0,687 ± 0,083 | 175 ± 36 | 0,869 ± 0,071 |
| Çevre ve bakım etkili | v1 (ilk sürüm) | 0,898 ± 0,019 | 0,577 ± 0,047 | 0,573 ± 0,086 | 208 ± 39 | 0,907 ± 0,064 |
| Çevre ve bakım etkili | Yalnızca hasar | 0,927 ± 0,016 | 0,656 ± 0,058 | 0,664 ± 0,092 | 200 ± 47 | 0,910 ± 0,056 |
| Çevre ve bakım etkili | v2: hasar + çevre | 0,935 ± 0,019 | 0,634 ± 0,059 | 0,673 ± 0,077 | 161 ± 34 | 0,841 ± 0,050 |
| Çevre ve bakım etkili | v2: hasar + zaman | 0,937 ± 0,017 | 0,634 ± 0,059 | 0,692 ± 0,084 | 171 ± 37 | 0,868 ± 0,065 |
| Kontrol (etkisiz) | v2 (önerilen) | 0,932 ± 0,021 | 0,617 ± 0,045 | 0,664 ± 0,095 | 171 ± 46 | 0,896 ± 0,048 |
| Kontrol (etkisiz) | v1 (ilk sürüm) | 0,889 ± 0,022 | 0,547 ± 0,044 | 0,573 ± 0,081 | 197 ± 43 | 0,913 ± 0,055 |
| Kontrol (etkisiz) | Yalnızca hasar | 0,925 ± 0,014 | 0,643 ± 0,050 | 0,630 ± 0,073 | 201 ± 42 | 0,951 ± 0,034 |
| Kontrol (etkisiz) | v2: hasar + çevre | 0,924 ± 0,021 | 0,605 ± 0,049 | 0,629 ± 0,085 | 153 ± 29 | 0,855 ± 0,068 |
| Kontrol (etkisiz) | v2: hasar + zaman | 0,936 ± 0,019 | 0,622 ± 0,046 | 0,678 ± 0,091 | 171 ± 42 | 0,900 ± 0,039 |

v2 ile yalnızca hasar yöntemi ve v1 arasındaki eşleştirilmiş farklar:

| Senaryo | Karşılaştırma | Ölçüt | Fark | %95 güven aralığı | v2'nin daha iyi olduğu tohum | Fark sıfırdan ayrılıyor mu |
|---|---|---|---|---|---|---|
| Çevre ve bakım etkili | v2 − yalnızca hasar | AUC | 0,012 | 0,007 ile 0,016 | 16/20 | Evet |
| Çevre ve bakım etkili | v2 − yalnızca hasar | Spearman | -0,018 | -0,030 ile -0,005 | 5/20 | Evet |
| Çevre ve bakım etkili | v2 − yalnızca hasar | İlk 5 isabeti | 0,023 | 0,000 ile 0,046 | 10/20 | Evet |
| Çevre ve bakım etkili | v2 − yalnızca hasar | Erken uyarı (gün) | -25,0 | -39,0 ile -11,0 | 5/20 | Evet |
| Çevre ve bakım etkili | v2 − v1 | AUC | 0,040 | 0,034 ile 0,045 | 20/20 | Evet |
| Çevre ve bakım etkili | v2 − v1 | Spearman | 0,061 | 0,051 ile 0,071 | 20/20 | Evet |
| Çevre ve bakım etkili | v2 − v1 | İlk 5 isabeti | 0,114 | 0,092 ile 0,136 | 20/20 | Evet |
| Çevre ve bakım etkili | v2 − v1 | Erken uyarı (gün) | -33,4 | -42,3 ile -24,6 | 1/20 | Evet |
| Kontrol (etkisiz) | v2 − yalnızca hasar | AUC | 0,008 | 0,001 ile 0,014 | 14/20 | Evet |
| Kontrol (etkisiz) | v2 − yalnızca hasar | Spearman | -0,025 | -0,040 ile -0,011 | 3/20 | Evet |
| Kontrol (etkisiz) | v2 − yalnızca hasar | İlk 5 isabeti | 0,034 | 0,012 ile 0,057 | 15/20 | Evet |
| Kontrol (etkisiz) | v2 − yalnızca hasar | Erken uyarı (gün) | -29,4 | -47,2 ile -11,7 | 2/20 | Evet |
| Kontrol (etkisiz) | v2 − v1 | AUC | 0,044 | 0,037 ile 0,050 | 20/20 | Evet |
| Kontrol (etkisiz) | v2 − v1 | Spearman | 0,070 | 0,061 ile 0,079 | 20/20 | Evet |
| Kontrol (etkisiz) | v2 − v1 | İlk 5 isabeti | 0,091 | 0,071 ile 0,111 | 20/20 | Evet |
| Kontrol (etkisiz) | v2 − v1 | Erken uyarı (gün) | -25,9 | -35,5 ile -16,4 | 1/20 | Evet |

![Karşılaştırma](sekil_deney6_karsilastirma.png)

### Tanı: aynı hasar düzeyindeki bileşenler arasında alt puanların ayırt ediciliği

Aynı gün aynı hasar puanına sahip bileşenler içinde hesaplanan AUC (sınama seti). 0,5 bilgi taşımadığını, 0,5'in altı ters yönde çalıştığını gösterir.

| Alt puan | Çevre ve bakım etkili | Kontrol (etkisiz) |
|---|---|---|
| v1 çevre (son 30 gün) | 0,532 | 0,501 |
| v2 çevre (son 365 gün) | 0,551 | 0,497 |
| v1 eğilim (son 90 günde artış) | 0,346 | 0,360 |
| v2 eğilim (yıllık artış hızı) | 0,575 | 0,612 |
| Bakım gecikmesi | 0,543 | 0,516 |

## Ağırlık duyarlılığı (ayar seti)

v2 tanımlarıyla hasar, çevre ve zaman ağırlıkları 0,1 adımlarla değiştirilerek (toplam 1) ortalama AUC hesaplandı. Ağırlıklar bu tablodan sonra değiştirilmedi; AHP ile belirlenen 0,5 / 0,3 / 0,2 korundu.

| Senaryo | En iyi ağırlıklar (hasar/çevre/zaman) | En iyi AUC | Seçilen ağırlıkların AUC'si | Seçilenin sırası | En kötü AUC |
|---|---|---|---|---|---|
| Çevre ve bakım etkili | 0,7 / 0,2 / 0,1 | 0,926 | 0,923 | 9/66 | 0,542 |
| Kontrol (etkisiz) | 0,9 / 0,0 / 0,1 | 0,930 | 0,924 | 10/66 | 0,477 |

![Duyarlılık](sekil_duyarlilik.png)

## Sınıf dağılımı

Son değerlendirme günündeki bileşenlerin sınıflara dağılımı (sınama seti, 20 çalıştırma birlikte). v2'de bakım önceliği deprem senaryosundan bağımsızdır; deprem dahil sınıf ayrıca gösterilir.

| Durum | Çok düşük | Düşük | Orta | Yüksek | Kritik |
|---|---|---|---|---|---|
| v2 ana puan (bakım önceliği) | %0 | %1 | %56 | %41 | %2 |
| v2 deprem dahil, şiddet VI | %0 | %1 | %48 | %47 | %4 |
| v2 deprem dahil, şiddet VIII | %0 | %0 | %10 | %58 | %32 |
| v2 deprem dahil, şiddet IX | %0 | %0 | %0 | %32 | %68 |
| v1 (deprem her zaman dahil), şiddet VIII | %0 | %0 | %12 | %61 | %28 |

## Deprem senaryoları (S0–S4)

Kurulum: 20 simülasyon çalıştırması, deprem 450. günde; her biri için 50 rastgele hasar çekilişi. "Hasar gördü" = hasar derecesi en az 2. Denetim işareti eşiği: beklenen hasar derecesi ≥ 0,5. Gerçek hasar ve tahmin aynı bağıntıdan üretildiği için bu deney bağıntının doğruluğunu değil, sıralamanın eksik bilgiyle tutarlılığını gösterir.

| Senaryo | Denetim işareti alan | Hasar gören (derece ≥ 2) | Göçen | İlk 10 isabeti: denetim sırası | İlk 10 isabeti: ana puan sırası | İlk 10 isabeti: rastgele sıra | İşaretlenip hasarsız çıkan | İşaretlenmeyip hasar gören |
|---|---|---|---|---|---|---|---|---|
| S0: Deprem yok (kontrol) | %0 | – | – | – | – | – | – | – |
| S1: Şiddet VI | %69 | 0,16 | 0,00 | 0,35 | 0,23 | 0,16 | 0,41 | 0,08 |
| S2: Şiddet VIII | %100 | 0,71 | 0,04 | 0,94 | 0,79 | 0,71 | 0,08 | 0,00 |
| S3: Şiddet X | %100 | 0,99 | 0,38 | 1,00 | 0,99 | 0,99 | 0,00 | 0,00 |

![Deprem senaryoları](sekil_deprem_senaryolari.png)

| Senaryo | İkinci depremde hasar gören (derece ≥ 2) | İlk 10 isabeti: güncellenmiş kayıtlarla | İlk 10 isabeti: eski kayıtlarla | İlk 10 isabeti: rastgele sıra |
|---|---|---|---|---|
| S4: Şiddet VIII, ardından VII | 0,47 | 0,79 | 0,79 | 0,48 |
