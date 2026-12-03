# G1 — Edge-IIoTset Tespit Modeli: Sonuç Raporu

**Tarih:** 22 Kasım 2026 · **Veri:** Edge-IIoTset, `ML-EdgeIIoT-dataset.csv` (157.800 satır, 814 tam tekrar çıkarıldı → 156.986) · **Model:** XGBoost, 15 sınıf (14 saldırı + Normal), 5 saldırı ailesi

Kod: `ml/edge/edge_mapping.py`, `ml/edge/features.py`, `ml/edge/train.py` · Çıktılar: `ml/models/edge/`

## 1. Deneyler ve sonuçlar

Tüm deneylerde test, her türün kayıt sırasına göre **son %20'sidir** (E3 hariç).

| Deney | Alan politikası | Ek özellik | 15 sınıf doğruluk | Macro F1 | 5 aile doğruluk | Normal/Saldırı |
|---|---|---|---|---|---|---|
| E1 | Sıkı | — | %46,7 | 0,465 | %63,2 | %89,4 |
| E2 | Yazarların seti | — | %85,3 | 0,825 | %87,3 | %96,8 |
| E3 | Sıkı (rastgele bölme) | — | %47,7 | 0,475 | %64,1 | %90,2 |
| E4 | Sıkı | Paket içeriği | %47,1 | 0,471 | %63,6 | %89,5 |
| **E5 (ana model)** | **Sıkı** | **İçerik + bağlantı durumu + pencere** | **%86,6** | **0,868** | **%87,0** | **%94,6** |

**Sıkı politika:** IP, port, zaman, ham içerik ve oturuma özgü sayaçlar (sağlama toplamı, ham sıra numarası, akış numarası) modele verilmez.

## 2. Temel bulgular

1. **Yazarların alan setindeki başarının bir kısmı sızıntıdan gelir.** E2'de en etkili alanlar arasında `udp.stream` (akış numarası) ve `icmp.seq_le` (ICMP sıra numarası) var. Bunlar saldırının davranışını değil, o kayıt oturumunu tanımlar. Örneğin DDoS_ICMP'yi sıkı model (E1) hiç tanıyamazken (%0), E2 %99,9 tanır.
2. **Tek bir paket çoğu zaman saldırının türünü söylemez.** SQL enjeksiyonu, XSS, dosya yükleme, parola saldırısı ve HTTP-DDoS aynı porta giden HTTP paketleridir. İçerik (URI, gövde) web saldırısı paketlerinin yalnızca %5–9'unda bulunur. Bu yüzden içerik özellikleri tek başına neredeyse hiç fark yaratmadı (E4 ≈ E1).
3. **Bağlantı durumunu takip etmek belirleyici oldu (E5).** Bir oturumun herhangi bir paketinde görülen saldırı kalıbı, aynı oturumun içeriksiz paketlerine taşınır. Kaynak ve hedef pencereleri de tarama ile sahte adresli DDoS'u ayırır. Sonuç: sızıntılı alanları kullanmadan **E2'den daha yüksek** başarı (Macro F1 0,868'e karşı 0,825).
4. **Bölme yöntemi bu veri setinde belirleyici değil** (E1 ≈ E3). Asıl etken alan seçimi.

## 3. E5 tür bazında yakalama oranı (recall)

| Aile | Tür | E1 | **E5** | E2 (sızıntılı) |
|---|---|---|---|---|
| DoS/DDoS | DDoS_UDP | 1,00 | **1,00** | 1,00 |
| | DDoS_ICMP | 0,00 | **1,00** | 1,00 |
| | DDoS_TCP | 0,58 | **1,00** | 1,00 |
| | DDoS_HTTP | 0,28 | **0,62** | 0,80 |
| Keşif | Port_Scanning | 0,93 | **1,00** | 0,91 |
| | Fingerprinting | 0,03 | **0,91** | 0,71 |
| | Vulnerability_scanner | 0,85 | **0,94** | 0,95 |
| MITM | MITM | 1,00 | **1,00** | 1,00 |
| Enjeksiyon | SQL_injection | 0,81 | **0,81** | 0,73 |
| | XSS | 0,15 | **0,84** | 0,74 |
| | Uploading | 0,14 | **0,98** | 0,68 |
| Kötü amaçlı yazılım | Ransomware | 0,38 | **0,90** | 0,75 |
| | Backdoor | 0,40 | **0,93** | 0,87 |
| | Password | 0,28 | **0,70** | 0,78 |
| — | **Normal** | 0,38 | **0,68** | 0,82 |

E5 aile bazında (precision / recall): DoS/DDoS 0,93/0,92 · Keşif 0,75/0,97 · MITM 0,92/1,00 · Enjeksiyon 0,88/0,89 · Kötü amaçlı yazılım 0,82/0,85 · Normal 0,96/0,68.

## 4. Açık sorunlar ve sınırlamalar

1. **Normal trafikte yüksek yanlış alarm oranı.** Normal paketlerin %32'si saldırı olarak sınıflanıyor (en çok Password, DDoS_HTTP ve SQL_injection). Normal trafiğin eğitim ve test kısımlarının profili benzer (MQTT oranı %4,9'a karşı %6,0), yani sebep bölme yöntemi değil; ayrıntılı analiz bekliyor. **Pratik önlem (G3):** Alarm paket başına değil olay başına üretilecek (aynı aile + aynı hedef + zaman penceresi, en az N paket).
2. **İki türde veri kalitesi sorunu.** DDoS_UDP ve MITM satırlarında sütunlar kaymış (zaman alanında "6.0", port alanında bilgisayar adı). Bu türlerin %100'lük başarısı kısmen bu bozukluğun ayırt ediciliğinden kaynaklanıyor olabilir; tezde belirtilmeli.
3. **Modbus verisi yok denecek kadar az.** Modbus alanları seçilmiş veri dosyalarında yalnızca 150 normal satırda dolu ve Modbus'a yönelik saldırı yok. "Endüstriyel protokol" argümanı bu veri setiyle sınırlıdır.
4. **Durum, her saldırı bloğunun başında sıfırlanır.** Veri setinde her tür ayrı bir kayıt oturumudur. Canlı sistemde normal ve saldırı trafiği karışık geleceği için pencere özelliklerinin (özellikle `dst_distinct_srcs`) dağılımı bir miktar farklı olabilir; G2'de simülatörle ölçülecek.
5. **Test ortamına özgülük.** İçerik kalıpları geneldir (UNION SELECT, `<script`, `../`), ancak saldırılar tek bir test ortamında (DVWA) üretilmiştir; başka ortamlara genelleme doğrulanmadı.


## 5. G1.5 — Yanlış alarm düzeltmeleri (sürüm 3.1)

**Teşhis:** Yanlış alarm veren normal paketlerin %98,8'i içeriksiz TCP kontrol paketi; bunların %98'i eğitimdeki bir saldırı paketiyle paket düzeyinde birebir aynı (etiket gürültüsü). "Balanced" ağırlık Normal'i 0,43'e düşürüyordu.

**Düzeltmeler:** %70/%10/%20 bölme (ayarlar yalnızca doğrulamada) · Normal ağırlığı düzeltildi · doğrulamada eşik seçimi (yanlış alarm ≤ %10) · bağlantı düzeyinde ölçüm · E6: normal paketle birebir aynı saldırı paketlerinin yeniden etiketlenmesi (DDoS_UDP'nin %100'ü normalle aynı çıktığı için bu sınıf hariç tutuldu → "ayırt edilemez sınıf").

| Model (test, paket) | Yanlış alarm | Saldırı tespiti | Macro F1 |
|---|---|---|---|
| E5 düzeltme öncesi | %32,1 | %99,6 | 0,868 |
| E5 ağırlık + eşik (t=0,4) | %19,2 | %95,6 | 0,858 |
| E6 + yeniden etiketleme (t=0,07) | %9,3 | %84,2 | 0,837 |

Bağlantı düzeyinde ölçüm paket düzeyinden belirgin bir fark göstermedi (çoğu bağlantı 1–2 paket). E5'in yanlış alarmı doğrulamada %8,1, testte %19,2 → zamana bağlı değişim.

## 6. Ayrık veride doğrulama ve model seçimi

**Not (2026-12-02):** Bu bölümün eski adı "bağımsız dış doğrulama" idi. `DNN-EdgeIIoT-dataset.csv`, eğitim dosyasıyla **aynı test ortamından** ve aynı saldırgan makineden gelir; eğitimde kullanılmayan satırlardır ama farklı bir ağ değildir. Bu yüzden "ayrık veride doğrulama" olarak adlandırıldı; sonuçlar değişmedi. Gerçek bir dış doğrulama (başka bir ortam veya veri seti) yapılmadı.

Doğrulama E5'i seçti; testte ise hedefi E6 tutturuyordu. Testi seçimde kullanmamak için iki model eğitimde hiç kullanılmamış `DNN-EdgeIIoT-dataset.csv` üzerinde karşılaştırıldı (`ml/edge/external_validation.py`). **Kural sonuçlardan önce belirlendi:** yanlış alarm ≤ %10 olanlar arasında Macro F1'i en yüksek model.

Eğitim dosyasıyla çakışan 157.795 satır puanlanmadı → **2.061.406 eğitimle çakışmayan satır** (1,59 milyon normal). Fingerprinting, MITM ve Ransomware'in tüm örnekleri eğitim dosyasında olduğundan ayrık veride doğrulamada yok.

| Model (ayrık veri) | Yanlış alarm | Saldırı tespiti | Aile doğruluğu | Macro F1 (12 tür) |
|---|---|---|---|---|
| **E5 (seçilen)** | **%8,5** | **%96,6** | **%90,2** | 0,718 |
| E6 | %18,1 | %86,0 | %82,2 | 0,741 |

**Karar:** Canlı sistemde **E5** kullanılacak (`ml/models/edge/aegis_edge_xgb.pkl`, eşik t=0,4). Doğrulamaya dayalı seçim ayrık veride doğrulandı; test kümesine bakılarak seçilseydi tercih edilecek E6 hedefi tutturamadı. E5'in ayrık veride en zayıf türü Password (%42); yanlış alarmlar en çok Backdoor ve XSS olarak sınıflanıyor.

## 7. Karışık trafik ve karışık dizilerle eğitim (sürüm 3.2, G2 bulgusu)

**Sorun (G2 simülatörü):** Eğitimde kullanılmayan DNN dosyasından (aynı test ortamı) kurulan karışık senaryoda (`ml/edge/scenario.py`, 39.877 paket, saldırı atakları normal trafiğin içinde) E5'in normal paketlerdeki yanlış alarmı **%36,1** çıktı (ayrık veride doğrulamada %8,5).

**Teşhis:**
- Aynı normal paketler, saldırılar çıkarılarak işlendiğinde yanlış alarm %17,5'e iniyor. Yani yanlış alarmların yarısı karışımdan kaynaklanıyor.
- Normal paketlerde "bu hedefe ≥2 kaynak bağlandı" sinyali saldırısız akışta %0,6, karışık akışta %32,7. Saldırı, hedefin pencere sayaçlarını yükseltiyor; aynı sunucuya giden masum paketler de bu sayaçları taşıyor.
- Model bunu eğitimde hiç görmemişti, çünkü her tür ayrı kayıttı ve tür değişince durum sıfırlanıyordu.
- Kanıta dayalı olay kuralı tek başına çözüm olmadı. İçerik veya pencere kanıtı şartı yanlış olayları ancak saatte 412'den 244'e indirdi. Yalnız içerik kanıtı şartı ise içeriği olmayan saldırıları (DDoS, tarama) kaybettirdi.

**Düzeltme (E7 `stateful_mixed`):**
- Zaman bölmesinin her bölümü için o bölümün **kendi** satırlarından karışık bir dizi kuruldu (`ml/edge/mixing.py`). Atak uzunluğu 30–400 paket, eşzamanlı normal trafik %0–100; ayarlar senaryodan bağımsız seçildi.
- Model, ayrı kayıtlar ile karışık eğitim dizisi üzerinde birlikte eğitildi.
- Eşik ve ana model seçimi **karışık doğrulamada** yapıldı. Kural sonuçlardan önce yazıldı: E5 ve E7 arasından karışık doğrulama Macro F1'i yüksek olan seçilir ve her iki modele de eşik karışık doğrulamada yeniden seçilir. Seçilen model E7, eşik t=0,25.
- Kontrol: Yeniden üretilen E5 doğrulama F1'i (0,8868) ve ayrık veride doğrulama sonuçları (%8,53) sürüm 3.1 ile birebir aynı.

| Ölçüm | E5 (3.1) | **E7 (3.2, seçilen)** |
|---|---|---|
| Karışık doğrulama Macro F1 | 0,499 ¹ | **0,789** |
| Karışık test: F1 / yanlış alarm / tespit | 0,498 / %38,2 / %90,2 ¹ | **0,786 / %10,1 / %91,8** |
| Ayrı kayıt testi: F1 / yanlış alarm / tespit | 0,858 / %19,2 / %95,6 | 0,829 / **%8,9** / %93,1 |
| Ayrık veride doğrulama (2,06 M satır): yanlış alarm / tespit / Macro F1 / aile | %8,5 / %96,6 / 0,718 / %90,2 | **%3,2 / %96,2 / 0,773 / %93,9** |
| G2 karışık senaryo: yanlış alarm / tespit / doğru aile | %36,1 / %98,1 / %63,2 | **%9,8** / %90,8 / **%78,0** |

¹ E5, karışık doğrulamada en düşük eşikte (t=0,01) bile %10 yanlış alarm hedefine ulaşamıyor.

Not (2026-11-25): Senaryo üreticisindeki bir hata düzeltildi (son 7 atak arada sakin trafik olmadan art arda geliyordu; bkz. `docs/G3_BACKEND_RAPORU.md`). Senaryo aynı tohumla yeniden üretildi. E7'nin yeni senaryodaki paket düzeyi sonucu: yanlış alarm %10,0, tespit %90,3, doğru aile %77,1. Fark küçük, aşağıdaki ölçütlerin durumu değişmiyor.

**Önceden belirlenen başarı ölçütleri:**
1. Senaryoda yanlış alarm %20'nin altında: **sağlandı** (%9,8).
2. Saldırı tespitinde en fazla ~5 puan düşüş: **sağlanmadı** (−7,3 puan). Düşüş en çok Password (%94 → %54) ve DDoS_HTTP (%95 → %75) türlerinde. Eski modelin yüksek tespiti, kısmen normal trafiğin üçte birine "saldırı" demesinden geliyordu.
3. Ayrık veride doğrulamada yanlış alarm ≤ %10: **sağlandı** (%3,2).

**Yan etkiler:**
- Ayrı kayıt testinde Macro F1 0,858'den 0,829'a indi.
- Senaryoda DDoS_UDP ve Port_Scanning'in doğru aile oranı belirgin şekilde yükseldi (%12 → %100 ve %26 → %93).
- Password hâlâ en zayıf tür (ayrık veride doğrulamada %40).

**Açık konu: olay kuralı (G3).** Paket düzeyindeki sorun büyük ölçüde çözüldü, ama "aynı aile + aynı hedef, 60 sn, N paket" kuralı hâlâ saatte yaklaşık 278 yanlış olay açıyor (N=3; eskisi 412). Bunların yaklaşık yarısı gerçek bir atak sırasında yanlış aileye atanmış olay, diğer yarısı sakin trafikte açılan olay. Olay gruplama ve olay açma kuralı G3'te ayrıca ele alınacak.

Sürüm 3.1'in model dosyası ve raporları: `legacy/edge_v3.1_ayri_kayit_egitimi/`.
