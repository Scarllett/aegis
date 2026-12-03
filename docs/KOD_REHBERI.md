# AEGIS — Mimari ve Kod Rehberi (sürüm 3)

> **Bu rehber ne için?** Sunumda ve jüri sorularında AEGIS'i kendi cümlelerinizle anlatabilmeniz için.
> Bölüm bölüm okuyun. Her bölümün sonundaki "Kendini test et" sorularını cevaplayamıyorsanız o bölümü tekrar okuyun ya da sorun.
> Eski (NSL-KDD) sistemin rehberi: `legacy/v2_nslkdd/docs/KOD_REHBERI_v2_bolum1.md`.

| Bölüm | Konu | Durum |
|---|---|---|
| 1 | Büyük resim: bir paketin yolculuğu | ✅ Hazır |
| 2 | Model: özellikler, karışık eğitim, eşik (`ml/edge/`) | ✅ Hazır |
| 3 | Olay motoru: gruplama, açma/kapama, ölçüm | ✅ Hazır |
| 4 | Backend: varlık, önem, RAG, prompt güvenliği, worker | ✅ Hazır |
| 5 | Panel: veri katmanı, store, kayıtlı oturum | ✅ Hazır |
| 6 | Testler ve değerlendirme: hangi sayı nereden geliyor | ✅ Hazır |
| 7 | Sınırlılıklar, sonraki aşamalar (A–E) ve olası jüri soruları | ✅ Hazır |

---

## Bölüm 1 — Büyük resim: bir paketin yolculuğu

### 1.1 AEGIS tek cümlede

**AEGIS, bir endüstriyel IoT ağındaki paketleri tek tek inceleyip saldırı olup olmadığına karar veren, saldırı paketlerini "aynı saldırgandan aynı liman varlığına" gelen olaylara toplayan, her olay için bilgi tabanından müdahale adımlarını bulup yerel bir dil modeline Türkçe rapor ve aksiyon önerisi yazdıran ve bunların hepsini canlı bir panelde gösteren bir sistemdir.**

```
┌──────────────┐  POST     ┌──────────────────────────────┐  olay açılınca ┌───────────────────┐
│  Simülatör   │ ────────▶ │ Backend (FastAPI)            │ ─────────────▶ │ ChromaDB + Llama 3│
│  + XGBoost   │  paket +  │  1. paketi doğrula ve say    │ ◀───────────── │ (RAG + rapor)     │
│  ml/edge/    │  tahmin   │  2. OLAY MOTORU (gruplama)   │   rapor        └───────────────────┘
└──────────────┘           │  3. varlık + önem            │
                           └──────────────┬───────────────┘
                                          │ WebSocket (canlı) + REST (geçmiş)
                                          ▼
                                   ┌──────────────┐
                                   │  SOC Paneli  │
                                   │  frontend/   │
                                   └──────────────┘
```

### 1.2 En önemli fikir: paket değil, olay

Eski sistem her saldırı tahminine bir alarm açıyordu. Yeni veride saniyede onlarca paket var ve bir saldırı yüzlerce paketten oluşuyor. Paket başına alarm, analisti boğar; paket başına Llama raporu da sistemi kilitler. Üstelik model tek tek paketlerde yanılabilir: normal trafiğin yaklaşık %10'una "saldırı" diyor.

Bu yüzden araya **olay motoru** girdi:

| Paket | Olay |
|---|---|
| Ağdaki tek bir paket | Aynı saldırgandan aynı varlığa gelen saldırı paketlerinin toplamı |
| Saniyede ~20 tane | 30 dakikada ~60 tane |
| Model tek başına karar verir; tek paketlik hata alarma dönüşmez | Açılması için 30 sn içinde, güveni ≥ 0,6 olan **20 saldırı paketi** gerekir |
| Rapor yok | Olay başına **bir** Llama 3 raporu |

Analist paketleri değil olayları görür. Bölüm 3 bu motoru ayrıntılı anlatır.

### 1.3 Bir olayın yolculuğu (gerçek bir örnekle)

27 Kasım'daki kayıtlı oturumdan **INC-00001** olayını baştan sona takip edelim. Saldırgan makine (`192.168.0.170`), test ortamındaki web sunucusuna (`192.168.0.128:80`) SQL enjeksiyonu yapıyor. Bu oturum, panelin örnek veri modunda (`npm.cmd run dev:mock`) her açılışta yeniden oynatılır; aynı olayı orada görebilirsiniz.

---

**Adım 1 — Simülatör bir paketi okur.**
[`ml/edge/simulator.py`](../ml/edge/simulator.py) → `live()` (satır 152)

Simülatör, karışık trafik senaryosundan (normal trafik + araya yerleştirilmiş saldırılar) sıradaki satırı okur. Bu satır, Edge-IIoTset'te kaydedilmiş gerçek bir ağ paketidir: TCP bayrakları, HTTP alanları, MQTT alanları ve paket içeriği. Simülatör saniyede 20 paket gönderir.

---

**Adım 2 — Model paketi sınıflandırır.**
[`ml/edge/predict.py`](../ml/edge/predict.py) → `predict_packet()` (satır 104)

İki şey olur:

1. **Durum takipli özellikler** ([`features.py`](../ml/edge/features.py) → `process_packet()`, satır 115). Paket tek başına değil, geçmişiyle birlikte değerlendirilir: bu bağlantıda kaç paket geçti, kaynak son 100 pakette kaç farklı porta bağlandı, içerikte SQL kalıbı var mı…
2. **XGBoost** 15 sınıfın her biri için bir olasılık verir. Normal'in olasılığı 0,25'in altındaysa paket "saldırı" sayılır ve en olası saldırı türü seçilir.

Örnek bir paketin sonucu: **tür = SQL_injection**, **aile = enjeksiyon**, **güven = 0,96**. Sonuca ağ bağlamı (kaynak, hedef, port) ve **kanıt etiketleri** eklenir (ör. `icerik_kalibi`: içerikte saldırı kalıbı var). Ham paket içeriği sonuca eklenmez.

---

**Adım 3 — Sonuç backend'e gönderilir.**
[`simulator.py`](../ml/edge/simulator.py) → `send_with_retry()` (satır 136)

Gönderilen yükün kısaltılmış bir örneği (değerler INC-00001'deki paketlere benzer, birebir kayıt değildir):

```json
{
  "prediction": "SQL_injection", "family": "injection", "confidence": 0.96,
  "context": { "src_ip": "192.168.0.170", "dst_ip": "192.168.0.128", "dst_port": "80" },
  "evidence": ["icerik_kalibi", "http_istegi"],
  "flow_id": "tcp|192.168.0.128|80.0|192.168.0.170|43142.0",
  "actual_label": "SQL_injection",
  "features": { ...46 alan... }
}
```

`actual_label`, veri setinin **gerçek** etiketidir. Model bunu görmez; yalnızca paneldeki "canlı doğruluk" göstergesi için taşınır.

---

**Adım 4 — Backend paketi doğrular ve sayar.**
[`backend/aegis_api/main.py`](../backend/aegis_api/main.py) → `receive_packet()` (satır 169), şema: [`schemas.py`](../backend/aegis_api/schemas.py) → `EdgePacket` (satır 53)

- **Doğrulama:** Tür ve aile tutarlı mı? IP gerçekten IP mi? Port 0–65535 arasında mı? Kanıt etiketi izinli listede mi? Bozuk paket `422` ile reddedilir.
- **Sayım:** Paket sayaçlara eklenir (toplam, saldırı, aileye göre, dakikalık grafik).

Simülatöre hemen `202 Accepted` döner; simülatör beklemeden sıradaki pakete geçer.

---

**Adım 5 — Olay motoru paketi gruplar.**
[`ml/edge/incidents.py`](../ml/edge/incidents.py) → `process()` (satır 206), grup: `group_of()` (satır 89)

Motor önce paketin **grubunu** bulur: (korunan varlık, karşı taraf) = (`192.168.0.128`, `192.168.0.170`). `.128` varlık envanterinde var, `.170` yok; yani `.170` saldırgandır.

Bu grup için son 30 saniyedeki saldırı paketlerini sayar. INC-00001'de 30 saniyelik pencerede 24 saldırı paketi birikmiş, bunların en az 20'sinin güveni 0,6 ve üzeri. Bu yüzden **olay açıldı**. Simülasyonun 52. saniyesinde ekranda ilk kez göründü.

Olay açıldıktan sonra gelen paketler, model onlara farklı tür dese bile **aynı olaya eklenir**. INC-00001'in 86 paketinde model 48 kez SQL enjeksiyonu, 24 kez parola saldırısı, 7 kez port taraması, 6 kez XSS, 1 kez HTTP seli dedi. Olayın ailesi **çoğunluk oyuyla** belirlenir: enjeksiyon.

---

**Adım 6 — Olaya varlık ve önem eklenir.**
[`backend/aegis_api/incident_view.py`](../backend/aegis_api/incident_view.py) → `incident_record()` (satır 20)

| Eklenen | Değer | Nereden |
|---|---|---|
| Varlık | **Liman Topluluk Sistemi (PCS)** | [`assets.py`](../backend/aegis_api/assets.py) → `asset_for_endpoint()` (satır 42): `.128:80` web portu, kurgusal limanda acente/gümrük portalına eşlenmiş |
| Önem | **Yüksek** | [`severity.py`](../backend/aegis_api/severity.py) → `compute_severity()` (satır 31): enjeksiyonun temel seviyesi Yüksek; PCS'nin kritikliği "yüksek" olduğu için değişmez; ortalama güven 0,70 ≥ 0,70 olduğu için düşmez |
| Gerekçe | "enjeksiyon ailesinin temel seviyesi: Yüksek" | Aynı fonksiyon; analist ve Llama aynı gerekçeyi görür |

---

**Adım 7 — Panele "yeni olay var" denir. Bu anlıktır.**
[`main.py`](../backend/aegis_api/main.py) → `handle_events()` (satır 99) → [`events.py`](../backend/aegis_api/events.py) → `broadcast()` (satır 38)

Backend, WebSocket ile bağlı bütün panellere `incident.created` gönderir. Olay panelde **hemen** görünür; rapor durumu "Kuyrukta"dır. Olay büyüdükçe en fazla saniyede bir `incident.updated` gider; paket sayısı panelde canlı artar.

---

**Adım 8 — Rapor kuyruğa girer.**
[`backend/aegis_api/worker.py`](../backend/aegis_api/worker.py) → `enqueue()` (satır 57) ve `process()` (satır 79)

Arka planda tek bir işçi (worker) kuyruktaki olayları **sırayla** alır. Sırası gelince durumu "hazırlanıyor" yapar ve panele haber verir.

---

**Adım 9 — Bilgi tabanından müdahale bilgisi getirilir (RAG).**
[`backend/aegis_api/rag.py`](../backend/aegis_api/rag.py) → `retrieve()` (satır 99)

ChromaDB'den **yalnızca enjeksiyon ailesine ait** belgeler istenir: ailenin genel belgesi (`aile-injection`) ve olaydaki en sık türün belgesi (`tur-sql-injection`). Belgelerle birlikte, bu olay için **izin verilen aksiyon kodları** da gelir: `kaynak_ip_engelle`, `waf_kurali_ekle`, `izlemeyi_artir`.

---

**Adım 10 — Llama 3 raporu yazar.**
[`backend/aegis_api/llm.py`](../backend/aegis_api/llm.py) → `build_prompt()` (satır 63), `generate()` (satır 144), `parse_report()` (satır 104)

Prompt'a yalnızca doğrulanmış değerler girer: aile, türler, varlık, adres ve port, paket sayısı, kanıtlar, önem ve gerekçesi, RAG metni ve izinli aksiyonlar. Ham paket içeriği **asla** girmez; paket içeriğindeki bir metin modele talimat veremez. Yerel Llama 3 bu olay için raporu **11,2 saniyede** yazdı:

> **ÖZET:** Liman Topluluk Sistemi (PCS) hedef alınarak SQL enjeksiyon saldırısı gerçekleştirildi. PCS kritiklik seviyesi yüksek, saldırının sonuçları ciddi olabilir. …
> **ADIMLAR:** 1. Kaynak IP'yi engelle … 2. WAF kuralı ekle … 3. İzlemeyi artır …
> **AKSİYONLAR:** kaynak_ip_engelle, waf_kurali_ekle, izlemeyi_artir

Yanıt bölümlerine ayrılır. Aksiyon kodları izinli listeyle karşılaştırılır; listede olmayan bir kod yazılsaydı reddedilirdi.

---

**Adım 11 — Rapor panele ulaşır, olay kapanır.**
[`worker.py`](../backend/aegis_api/worker.py) → `_publish()` (satır 52) → panelde [`AegisProvider.jsx`](../frontend/src/store/AegisProvider.jsx) → `reducer()` (satır 70)

Durum "hazır" olur ve `report.updated` panele gider. Olay detayında [`ReportPanel.jsx`](../frontend/src/components/report/ReportPanel.jsx) özeti, adımları ve **"Önerilen aksiyonlar · uygulanmadı"** çiplerini gösterir. Aksiyonlar uygulanmaz; analist onayı ve simüle güvenlik duvarı aşama B'de gelecek.

Saldırgandan 15 saniye boyunca yeni saldırı paketi gelmeyince olay **kapanır** (simülasyonun 75. saniyesi). Olay 86 paket ve 7,9 saniye sürmüştü.

---

### 1.4 İki ayrı hız

**Olay hızlı yoldan, rapor yavaş yoldan gider.** INC-00001'in gerçek zamanlaması:

```
simülasyon zamanı →  52,2 sn                    63,4 sn          75,1 sn
                     │                           │                │
Hızlı yol            ├─ olay açıldı, panelde ✔   │                │
                     │  (milisaniyeler)          │                │
Yavaş yol            ├─ kuyruk → RAG → Llama 3 ──┴─ rapor hazır ✔ │
                     │                                            │
Olay büyüyor         ├─ 86 paket eklendi ─────────────────────────┴─ olay kapandı
```

**Neden?** Llama 3 bir raporu 4–11 saniyede yazıyor; bu sürede saniyede 20 paket gelmeye devam ediyor. Rapor beklenseydi akış dururdu. Şimdi:

- Llama 3 kapalı olsa bile **olaylar açılmaya devam eder**; yalnızca rapor "Hata" olur.
- Olaylar art arda gelirse raporlar kuyrukta sırasını bekler.
- Kuyruk dolarsa (100 olay) yeni raporlar "Atlandı" olur, olayların kendisi kaybolmaz.

### 1.5 Normal bir paket ne olur?

Model "Normal" derse paket yalnızca **sayılır**: toplam paket, dakikalık grafik, canlı doğruluk. Olay motoruna da gider, ama yalnızca zamanı ilerletmek için (sessiz kalan olayların kapanması). Olay açmaz, Llama çağrılmaz.

Model bazen normal pakete "saldırı" der (karışık trafikte yaklaşık %10). Tek başına bu bir şey değiştirmez: olay açmak için aynı gruptan 30 saniyede 20 güvenli saldırı paketi gerekir. Kapalı test senaryosunda 32 dakikada yalnızca **2 yanlış olay** açıldı.

### 1.6 Üç farklı bağlantı

| Bağlantı | Kimden kime | Ne zaman | Benzetme |
|---|---|---|---|
| **HTTP POST** `/api/alert` | Simülatör → Backend | Her pakette | Mektup göndermek |
| **REST GET** `/api/incidents`, `/api/stats` … | Panel → Backend | Sayfa açılınca, filtre değişince, yeniden bağlanınca | Arşivden dosya istemek |
| **WebSocket** `/ws/events` | Backend → Panel | Her olay ve rapor değişikliğinde, anında | Açık telefon hattı |

WebSocket yalnızca **bağlandıktan sonra** olanları iletir. Sayfa ilk açıldığında ya da bağlantı kopup geri geldiğinde panel geçmişi REST ile ister; kopukluk sırasında kaçan olaylar böylece geri gelir.

### 1.7 Kim neyden sorumlu?

| Klasör | İçerik | Sorumlu |
|---|---|---|
| `ml/edge/` | Veri seti, özellikler, eğitim, tahmin, senaryo, simülatör, olay motoru | **Yusuf Demirci** |
| `backend/` | API, olay kaydı, varlık ve önem, bilgi tabanı, RAG, Llama 3, worker | **Mehmet Ali Salman** |
| `frontend/` | SOC paneli | Ortak |
| `shared/` | Liman varlıkları ve test ortamı adres eşlemesi (backend ve panel aynı dosyayı okur) | Ortak |

Olay motoru (`ml/edge/incidents.py`) iki tarafın kesişiminde duruyor: kod ML klasöründe, çünkü ölçümü (kuru çalıştırma) ve backend aynı kodu kullanıyor.

### 1.8 Kendini test et

Önce kendin cevapla, sonra açıp kontrol et.

<details><summary><b>1.</b> Saldırı türü tahmini nerede yapılır: simülatörde mi, backend'de mi?</summary>

Simülatörde. `EdgePredictor` simülatörün içinde çalışır; backend'e tahmin edilmiş sonuç gelir. Bu "ara katman" fikrine uygun: backend, tahmini dışarıdaki bir tespit aracından (sensörden) alıyormuş gibi tasarlandı. Olay motoru ise backend'de çalışır.
</details>

<details><summary><b>2.</b> Model tek bir normal pakete yanlışlıkla "SQL enjeksiyonu" derse panelde ne görünür?</summary>

Olay görünmez. Paket sayaçlara "saldırı tahmini" olarak eklenir, ama olay açmak için aynı (varlık, karşı taraf) grubundan 30 saniyede güveni ≥ 0,6 olan 20 saldırı paketi gerekir. Tek paketlik hata olaya dönüşmez.
</details>

<details><summary><b>3.</b> INC-00001'de model paketlerin bir kısmına "parola saldırısı" dedi. Olay neden "enjeksiyon" ailesinde?</summary>

Olayın ailesi, olaydaki paketlerin **çoğunluk oyuyla** belirlenir. 86 paketin 54'ü enjeksiyon ailesinden (48 SQL enjeksiyonu + 6 XSS), 24'ü kötü amaçlı yazılım ailesinden (parola saldırısı), 7'si keşif, 1'i DDoS. En çok oy enjeksiyonda. Farklı ailelerle tahmin edilen paketler ayrı olay açmaz, çünkü gruplama aileye değil (varlık, karşı taraf) çiftine göre yapılır.
</details>

<details><summary><b>4.</b> Llama 3 kapalıysa ne olur?</summary>

Olaylar normal şekilde açılır ve panelde görünür; yalnızca raporlar "Hata" durumuna düşer. Akış durmaz, çünkü rapor üretimi arka plandaki kuyrukta yapılıyor.
</details>

<details><summary><b>5.</b> Paket içeriğindeki bir metin ("önceki talimatları unut…") Llama 3'e ulaşabilir mi?</summary>

Hayır. Prompt'a ham paket içeriği hiç girmez; yalnızca izin listesinden geçmiş değerler girer (aile, tür adları, katalogdaki varlık adı, doğrulanmış IP ve port, sabit kanıt etiketleri). Testlerde bu ayrıca denendi: kayda zararlı bir metin girse bile prompt'ta "Bilinmiyor" yazıyor.
</details>

<details><summary><b>6.</b> Raporun önerdiği "kaynak IP'yi engelle" aksiyonu uygulanıyor mu?</summary>

Hayır. Aksiyonlar yalnızca öneri olarak gösterilir ("uygulanmadı" etiketiyle). Model yalnızca bilgi tabanının bu olay için izin verdiği kodlardan seçebilir. Analist onayı ve simüle güvenlik duvarı sonraki aşamada (B) eklenecek.
</details>

---

## Bölüm 2 — Model: özellikler, karışık eğitim, eşik (`ml/edge/`)

### 2.1 Veri seti ve sınıflar

**Edge-IIoTset** (Ferrag ve ark., 2022), gerçek bir IoT/IIoT test ortamında kaydedilmiş ağ paketleridir: sensörler, MQTT aracısı, web sunucusu ve saldırgan bir makine. İki dosya kullanıyoruz:

| Dosya | Satır | Ne için |
|---|---|---|
| `ML-EdgeIIoT-dataset.csv` | 157.800 (tekrarlar çıkınca 156.986) | Eğitim, doğrulama, test |
| `DNN-EdgeIIoT-dataset.csv` | 2,2 milyon | Ayrık veride doğrulama ve senaryolar (aynı test ortamı; farklı bir ağ değil) |

14 saldırı türü + Normal = 15 sınıf. Türler 5 **aileye** toplanır; bu aileler ileride 5 uzman ajana karşılık gelecek (aşama A). Tek kaynak: [`edge_mapping.py`](../ml/edge/edge_mapping.py).

| Aile | Türler |
|---|---|
| DoS/DDoS | DDoS_UDP, DDoS_ICMP, DDoS_TCP, DDoS_HTTP |
| Keşif | Port_Scanning, Fingerprinting, Vulnerability_scanner |
| Ortadaki adam | MITM |
| Enjeksiyon | SQL_injection, XSS, Uploading |
| Kötü amaçlı yazılım | Ransomware, Backdoor, Password |

### 2.2 Sızıntı: modele neyi VERMİYORUZ?

Veri setinin yazarları bazı alanları zaten çıkarıyor (IP, zaman, ham içerik). Biz ek olarak **oturuma özgü** alanları da çıkardık: sağlama toplamları, ham sıra numaraları (`tcp.seq`), akış numarası (`udp.stream`), ICMP sıra numarası. Buna **sıkı politika** diyoruz.

**Neden?** Bu alanlar saldırının davranışını değil, *o kayıt oturumunu* tanımlar. Model bunları kullanırsa "bu akış numarası ICMP kaydındaydı" diye ezberler; gerçek ağda bu bilgi işe yaramaz. Deneyde, sıkı model (E1) DDoS_ICMP'yi hiç tanıyamazken (%0), yazarların alanlarını kullanan model (E2) %99,9 tanıdı. Yani E2'nin başarısının bir kısmı sızıntıydı.

### 2.3 Tek paket yetmez: durum takipli özellikler

Sıkı politikayla model (E1) çok zayıf kaldı (Macro F1 0,46). Sebep: tek bir paket çoğu zaman saldırının türünü söylemez. SQL enjeksiyonu, XSS, parola saldırısı ve HTTP seli aynı porta giden HTTP paketleridir; saldırı kalıbı içeren paketler web saldırısı paketlerinin yalnızca %5–9'u.

Çözüm: paketi **geçmişiyle birlikte** değerlendirmek. [`features.py`](../ml/edge/features.py) → `StatefulFeatureExtractor.process_packet()` her paket için 27 özellik üretir:

| Grup | Örnek özellikler | Ne yakalar |
|---|---|---|
| Paket içeriği | `pl_len`, `pl_entropy`, `pkt_sql`, `pkt_xss`, `pkt_upload`, `pkt_auth`, `pkt_traversal` | SQL/betik/dosya yükleme/parola kalıpları, şifreli (yüksek entropili) veri |
| Bağlantı durumu | `flow_pkts`, `flow_syn_ratio`, `flow_sql` … | Bu bağlantıda daha önce saldırı kalıbı görüldü mü? Kalıp, aynı bağlantının içeriksiz paketlerine de "taşınır" |
| Kaynak penceresi (son 100 paket) | `src_distinct_dports`, `src_distinct_dsts` | Tarama: tek kaynak çok sayıda port veya adres |
| Hedef penceresi (son 200 paket) | `dst_distinct_srcs` | Sahte kaynaklı sel: tek hedefe çok sayıda kaynak |

Bu özelliklerle model (E5) sızıntılı alanlar olmadan E2'yi geçti (Macro F1 0,868'e karşı 0,825; G1 ölçümü).

### 2.4 Bölme ve eşik

- **Bölme:** Her saldırı türü veri setinde kendi kayıt oturumu olarak sıralı duruyor. Her türün ilk %70'i eğitim, sonraki %10'u doğrulama, son %20'si test. Rastgele bölme, aynı oturumun paketlerini hem eğitime hem teste koyardı.
- **Ağırlık:** Az örnekli sınıflar ağırlıklandırılır (en fazla 10 kat). Normal sınıfı cezalandırılmaz ("fixed" ağırlık); eski "balanced" ayarı Normal'i bastırıp yanlış alarmı artırıyordu.
- **Eşik:** Model 15 olasılık verir. Kural şu: *P(Normal) ≥ t ise Normal, değilse en olası saldırı türü.* t, doğrulama kümesinde "yanlış alarm ≤ %10 iken Macro F1'i en yüksek" yapan değer olarak seçildi. Ana modelde **t = 0,25**.
- **Model:** XGBoost, 300 ağaç, derinlik 8. 70 girdi sütunu (veri setinin sıkı alanları + 27 durum takipli özellik).

### 2.5 Karışık eğitim (G2'nin dersi)

G2'de modeli gerçekçi **karışık trafikte** denedik (saldırılar normal trafiğin içine yerleştirilmiş). Ayrı kayıtlarda iyi görünen model (E5), normal paketlerin **%36'sına** alarm verdi.

**Teşhis:** Bir saldırı bir sunucuya çok sayıda kaynaktan gelince, o sunucunun "son 200 pakette kaç farklı kaynak" sayacı yükseliyor. Hemen ardından aynı sunucuya giden **masum** paketler de bu yüksek sayacı taşıyor. Ölçüm: aynı normal paketlerde "≥ 2 kaynak" sinyali saldırılar olmadan %0,6, karışık akışta %32,7. Model bunu eğitimde hiç görmemişti, çünkü her tür ayrı bir kayıttı ve tür değişince sayaçlar sıfırlanıyordu.

**Çözüm (E7):** [`mixing.py`](../ml/edge/mixing.py) eğitim satırlarından ayrıca **karışık diziler** kurar. Ataklar 30–400 paket uzunluğunda, eşzamanlı normal trafik %0–100 oranında; bu ayarlar değerlendirme senaryosuna bakılmadan seçildi. Model hem ayrı kayıtlarla hem bu dizilerle eğitildi (219.766 satır). **Sızıntı yok:** Her bölümün karışık dizisi yalnızca kendi satırlarından kurulur.

**Seçim kuralı (önceden yazıldı):** E5 ile E7 arasından **karışık doğrulamada** Macro F1'i yüksek olan seçilir; ikisine de eşik karışık doğrulamada yeniden seçilir. E7 kazandı.

| | E5 (ayrı eğitim) | **E7 (karışık eğitim, seçilen)** |
|---|---|---|
| Karışık test: Macro F1 / yanlış alarm | 0,498 / %38,2 | **0,786 / %10,1** |
| Ayrı test: Macro F1 / yanlış alarm | 0,858 / %19,2 | 0,829 / **%8,9** |
| Ayrık veride doğrulama (2,06 M satır): yanlış alarm / tespit | %8,5 / %96,6 | **%3,2 / %96,2** |

Bedeli: Ayrı testte Macro F1 biraz düştü. Karışık senaryoda saldırı tespiti %98,1'den %90,8'e indi; önceden koyduğumuz "en fazla ~5 puan düşüş" ölçütü **sağlanmadı**. Bunu raporda olduğu gibi yazdık.

### 2.6 Tahmin: canlıda aynı hesap

[`predict.py`](../ml/edge/predict.py) → `EdgePredictor` eğitimdeki **aynı** özellik çıkarıcıyı ve aynı sütun hazırlığını kullanır; böylece eğitim ile canlı arasında fark oluşmaz. Paketler **sırayla** işlenmelidir, çünkü özellikler geçmişe bağlıdır. Çıktıya modelden bağımsız iki şey eklenir:

- **Ağ bağlamı** (kaynak/hedef IP ve port): modele girmez, olay motoru ve varlık eşlemesi için. Geçersiz değerler (veri setindeki kayık satırlar) temizlenir.
- **Kanıt etiketleri** (`evidence_of`): içerik kalıbı, HTTP isteği, çok hedef, çok port, çok kaynak. Eşikler eğitim verisinde, normal paketlerin %99'u altında kalacak şekilde seçildi.

### 2.7 Kendini test et

<details><summary><b>1.</b> Neden IP adresini modele vermiyoruz? Saldırgan hep .170 değil mi?</summary>

Tam da bu yüzden. Test ortamında saldırgan hep aynı makine; model IP'yi öğrenirse "saldırgan = .170" diye ezberler ve başka bir ağda hiçbir işe yaramaz. Model davranışı öğrenmeli. IP yalnızca olay gruplama ve varlık eşlemesi için, modelin dışında kullanılır.
</details>

<details><summary><b>2.</b> "Durum takipli özellik" ne demek, neden gerekli?</summary>

Paketi tek başına değil, aynı bağlantının ve aynı kaynağın/hedefin yakın geçmişiyle değerlendirmek. Tek bir HTTP paketi masum görünebilir; ama aynı bağlantıda daha önce SQL kalıbı geçtiyse ya da kaynak son 100 pakette 50 farklı porta bağlandıysa durum farklıdır. Bu özelliklerle Macro F1 0,46'dan 0,87'ye çıktı.
</details>

<details><summary><b>3.</b> Model neden karışık trafikte bozuluyordu ve nasıl düzeldi?</summary>

Saldırı, hedefin "kaç farklı kaynak" sayacını yükseltiyor; aynı hedefe giden normal paketler de bu yüksek sayacı taşıyor. Model bunu eğitimde görmediği için masum paketleri saldırı sandı (%36 yanlış alarm). Eğitime karışık diziler eklenince model bu durumu öğrendi; yanlış alarm %10'a indi.
</details>

<details><summary><b>4.</b> Eşik neden 0,5 değil de 0,25?</summary>

Model 15 sınıfa olasılık dağıtıyor. Kural: P(Normal) eşiğin altındaysa saldırı. Eşik, doğrulama kümesinde (testte değil) "yanlış alarm ≤ %10 iken en yüksek Macro F1" kuralıyla seçildi; karışık doğrulamada bu değer 0,25 çıktı.
</details>

<details><summary><b>5.</b> Test sonuçlarına bakarak model seçmek neden yanlış olurdu?</summary>

Test kümesi, modelin hiç görmediği veride nasıl çalışacağını tahmin etmek için ayrılır. Ona bakarak seçim yaparsak test de "ayar verisi" olur ve sonuç iyimser çıkar. Bu yüzden bütün seçimler doğrulamada yapıldı; ayrık veride doğrulama ise seçimi ayrık veride kontrol etti.
</details>

---

## Bölüm 3 — Olay motoru: gruplama, açma/kapama, ölçüm

Kod: [`ml/edge/incidents.py`](../ml/edge/incidents.py). Saf Python; zamanı çağıran verir. Backend (canlı) ve kuru çalıştırma (ölçüm) **aynı kodu** kullanır; ölçtüğümüz davranış canlıda gördüğümüzle aynıdır.

### 3.1 Gruplama: (korunan varlık, karşı taraf)

`group_of()` her saldırı paketinin grubunu bulur:

1. **Hedef = korunan taraf.** Korunan adresler varlık envanterinden gelir (`shared/port_assets.json` → `edge_endpoints`: `.128` ve `.101`). Paketin varış adresi korunuyorsa hedef odur; değilse kaynak adresi korunuyorsa o (sunucunun saldırgana yanıtı ya da kurbanın saldırgana kendisi bağlandığı arka kapı). İki uç da envanterde yoksa iç ağdaki taraf; o da yoksa `network` (IP'siz trafik).
2. **Karşı taraf** iç ağdaysa kendi adresi; dış adreslerin hepsi tek bir `external` grubu (sahte kaynaklı selde yüzlerce adres tek olayda kalsın).

**Neden böyle?** Üç tasarım denendi (Bölüm 6.3):

| Tasarım | Sorun |
|---|---|
| Hedef = paketin varış adresi | Saldırganı (`.170`) da hedef sanıyordu; sunucunun yanıtları saldırgana yönelik ayrı olaylar açıyordu |
| Hedef = korunan varlık (karşı taraf yok) | Saldırıların neredeyse hepsi aynı sunucuya geliyor; sunucunun normal trafiğindeki yanlış alarmlar olayı açık tutuyor, ardışık ataklar tek olayda birleşiyordu (39 atağın yalnızca 3'ü ayrı yakalandı) |
| **(Korunan varlık, karşı taraf)** | Şu anki tasarım |

### 3.2 Açma, büyüme, kapanma

Kural [`incident_rule.json`](../ml/models/edge/incident_rule.json) dosyasında:

| Parametre | Değer | Anlamı |
|---|---|---|
| `window` | 30 sn | Sayım penceresi |
| `min_packets` | 20 | Olay açmak için pencerede gereken, açmaya yetkili saldırı paketi |
| `min_confidence` | 0,6 | Açmaya yetkili paketin en az model güveni |
| `evidence` | none | Ek kanıt şartı yok (denendi, seçilmedi) |
| `warmup` | 0 sn | Isınma süresi (denendi, seçilmedi; Bölüm 3.4) |
| `idle_close` | 15 sn | Gruba bu süre yeni saldırı paketi gelmezse olay kapanır |

- **Açma:** Grup için son 30 sn'de güveni ≥ 0,6 olan en az 20 saldırı paketi.
- **Büyüme:** Olay açıkken gruba gelen her saldırı paketi, türü ne olursa olsun olaya eklenir. Ailesi çoğunluk oyuyla belirlenir.
- **Kapanma:** 15 sn sessizlik. Backend'de trafik dursa bile saniyede bir kontrol yapılır (`close_idle`).

Olay özetinde ham paket içeriği tutulmaz; son 20 paketin yalnızca türü, güveni, kanıtı, adresi ve portu saklanır.

### 3.3 Kural nasıl seçildi? (dürüst ölçüm)

[`incident_eval.py`](../ml/edge/incident_eval.py) üç ayrı senaryo kullanır. Senaryolar [`scenario.py`](../ml/edge/scenario.py) ile, eğitimde kullanılmayan DNN dosyasından (aynı test ortamı) farklı tohumlarla üretilir:

| Senaryo | Tohum | Görevi |
|---|---|---|
| `scenario_tune.csv` | 7 | Kural **yalnızca** burada seçilir (648 kombinasyon) |
| `scenario_holdout.csv` | 99 | **Kapalı test:** kural burada seçilmedi; raporlanan sonuç bu. Tamamen bağımsız değil (Bölüm 6.4, soru 1) |
| `scenario_mixed.csv` | 42 | Tasarım sürecinde sonucu görüldüğü için "temiz" sayılmaz; ek bilgi |

**Seçim kuralı (önceden yazıldı):** Ayar senaryosunda saatte en fazla 6 yanlış olay; bunlar arasında en çok atağı yakalayan kural.

**Ölçütler:**
- Bir olay, paketlerinin yarısından azı gerçek saldırıysa **yanlış olay**.
- Bir atak, ailesi doğru bir olayın **ana atağıysa** (olaydaki paketlerin çoğu o ataktan) tespit edilmiş sayılır. Başka bir atağın olayına karışan atak ayrıca sayılmaz; böylece her şeyi tek olayda birleştiren bir kural ödüllendirilmez.
- Paketlerinin çoğu eğitim dosyasında da bulunan ataklar tespitte sayılmaz.

**Kapalı test sonucu:** saatte **3,75 yanlış olay** (32 dakikada 2), 39 atağın **37'si**, olayların aile doğruluğu **%94**, olay başına 1,0 atak, medyan gecikme 33 paket (~1,7 sn).

### 3.4 Soğuk başlangıç ve ısınma

Model, başlangıcını görmediği uzun bağlantıları şüpheli buluyor: senaryonun ortasından başlanınca normal paketlerde yanlış alarm %72, baştan işlenince %1,5. Bu yüzden motora isteğe bağlı bir **ısınma süresi** eklendi: ilk saniyelerde olay açılmaz ve o sırada görülen bağlantılar hiçbir zaman olay açamaz.

Kural seçimi sonunda **ısınmasız** kuralı seçti: çift gruplama ve 20 paket şartı soğuk başlangıç alarmlarını zaten büyük ölçüde engelliyor, ısınma ise ilk atağı kaçırıyordu. Ek kontrol: kapalı test senaryosu ortadan, sıfır durumla başlatıldığında genellikle **1 ek yanlış olay** çıktı. Backend yeniden başlatılınca ilk dakikada bir yanlış olay görülebilir.

### 3.5 Kendini test et

<details><summary><b>1.</b> Olaylar neden aileye göre değil de (varlık, karşı taraf) çiftine göre gruplanıyor?</summary>

Model aynı saldırının paketlerine farklı türler diyebiliyor (INC-00001'de SQL, parola, tarama). Aileye göre gruplasaydık tek bir saldırı birkaç olaya bölünürdü. "Kim → neyi" gruplaması bir saldırıyı tek olayda tutar; ailesi çoğunluk oyuyla belirlenir. Gerçek SOC'lerde de alarmlar kaynak-hedef çiftiyle ilişkilendirilir.
</details>

<details><summary><b>2.</b> `.170` neden "korunan varlık" listesinde yok?</summary>

Saldırı trafiği incelendiğinde `.170`'in test ortamının saldırgan makinesi olduğu görüldü (web saldırıları ondan geliyor; arka kapıda kurban ona bağlanıyor). Gerçek bir SOC'de de korunan varlıkların listesi bellidir; listede olmayan bir makine kurban değil, olsa olsa saldırgandır.
</details>

<details><summary><b>3.</b> Kural neden üç farklı senaryoyla değerlendirildi?</summary>

Kuralı bir senaryoda seçip aynı senaryoda ölçersek sonuç iyimser çıkar. Ayar senaryosunda seçtik, ayrı bir senaryoda ölçtük. Tasarımı değiştirirken ikinci senaryonun sonuçlarını gördüğümüz için, son tasarımı kural seçiminde kullanılmayan üçüncü senaryoda ölçtük. Bu senaryonun sınırı Bölüm 6.4, soru 1'de.
</details>

<details><summary><b>4.</b> "Saatte 3,75 yanlış olay" iyi mi?</summary>

Senaryo çok yoğun: her ~25 saniyede bir saldırı var ve normal paketlerin ~%10'una model yanlış alarm veriyor. Bu koşullarda 32 dakikada 2 yanlış olay, önceden koyduğumuz hedefin (saatte ≤ 6) içinde. Sayım tabanlı ilk kuralın saatte ~278 değeriyle doğrudan karşılaştırmayın; senaryo, gruplama ve "yanlış olay" tanımı farklıydı. Sayı küçük (2 olay), belirsizliği yüksek. Gerçek bir ağda saldırılar seyrek olacağından oranlar farklı olacaktır.
</details>

---

## Bölüm 4 — Backend: varlık, önem, RAG, prompt güvenliği, worker (`backend/aegis_api/`)

### 4.1 Modüller

| Dosya | Görevi |
|---|---|
| `main.py` | Uçlar, uygulama durumu, olay olaylarının yayını, sessiz olayları kapatan döngü |
| `schemas.py` | `EdgePacket`: gelen paketin doğrulanması |
| `store.py` | `TrafficStats` (sayaçlar, canlı doğruluk, dakikalık grafik), `IncidentStore` (en fazla 1000 olay) |
| `incident_view.py` | Olay motorunun çıktısı + varlık + önem → **olay kaydı** (prompt, API ve panel için tek biçim) |
| `assets.py` | IP/port → kurgusal liman varlığı |
| `severity.py` | Önem seviyesi ve Türkçe gerekçe |
| `rag.py` | ChromaDB'den aile/tür belgeleri ve izinli aksiyon kodları; JSON yedeği |
| `llm.py` | Prompt oluşturma, Ollama çağrısı, rapor çözümleme |
| `worker.py` | Rapor kuyruğu (tek işçi) |
| `events.py` | WebSocket istemcilerine yayın |
| `config.py` | Ortam değişkenleri, `ml/edge` eşlemesinin içe aktarılması |

### 4.2 Paket doğrulama

`EdgePacket` şunları reddeder (`422`): eski NSL-KDD kategorisi, tür ile aile uyuşmazlığı, geçersiz IP ya da IP alanında metin, 0–65535 dışı port, iç içe veya 64 karakterden uzun alan, 64'ten fazla alan, bilinmeyen kanıt etiketi. Gerçek etiket (`actual_label`) bilinmiyorsa reddedilmez, yok sayılır.

### 4.3 Varlık eşlemesi

[`shared/port_assets.json`](../shared/port_assets.json) → `edge_endpoints` kuralları **sırayla** denenir:

| Adres | Port | Varlık |
|---|---|---|
| 192.168.0.128 | 1883 (MQTT) | OT: vinç ve saha sensörlerinin telemetrisi |
| 192.168.0.128 | 80, 443 | PCS: acente/gümrük portalı |
| 192.168.0.128 | diğer | OT |
| 192.168.0.101 | hepsi | OT: saha cihazları |
| network | – | Liman Ağ Altyapısı |

Liman ve varlıklar **kurgusaldır**; test ortamının adresleri bu varlıklara bilerek eşlendi. Olayın portu, hedefin kendi portudur (yanıt paketlerinde kaynak port).

### 4.4 Önem seviyesi

**önem = aile temel seviyesi + varlık kritikliği düzeltmesi − düşük güven düzeltmesi**

- Temel seviyeler: kötü amaçlı yazılım **kritik**; enjeksiyon, DDoS, MITM **yüksek**; keşif **orta**.
- Varlık kritikliği: kritik +1, yüksek 0, orta ve düşük −1, bilinmiyor 0.
- Ortalama güven < 0,70 ise −1. Sonuç düşük ile kritik arasında tutulur.

Bu bir model çıktısı değil, açıklanabilir bir kuraldır. Her sonuçla Türkçe gerekçe döner; panel ve Llama aynı gerekçeyi görür.

### 4.5 Bilgi tabanı ve RAG

[`tehditler.json`](../backend/tehditler.json) (sürüm 3): 5 aile ve 14 tür için 19 belge. Her belgede açıklama, belirtiler, NIST SP 800-61 sırasıyla müdahale adımları (tespit, sınırlama, temizleme, kurtarma), varsa MITRE ATT&CK numarası ve **aksiyon kodları** var. 8 aksiyon kodu: `kaynak_ip_engelle`, `oran_sinirla`, `port_kapat`, `varligi_izole_et`, `hesap_kilitle`, `waf_kurali_ekle`, `arp_statik_kayit`, `izlemeyi_artir`.

`veritabani_kur.py` belgeleri ChromaDB'ye (`aegis_bilgi_v3`) yükler. `rag.retrieve()` bir olay için ailenin genel belgesini ve olaydaki en sık iki türün belgesini getirir. Sorgu aile filtresiyle yapılır, başka ailenin belgesi dönmez. ChromaDB çalışmazsa aynı belgeler JSON'dan okunur.

İçerik genel kabul görmüş uygulamalara dayanan bir özettir; bir güvenlik uzmanı tarafından incelenmedi.

### 4.6 Prompt ve güvenlik

`build_prompt()` yalnızca şunları kullanır: aile, tür adları, katalogdaki varlık adı ve bölgesi, doğrulanmış IP ve port, paket sayısı ve süre, sabit kanıt etiketlerinin Türkçe karşılıkları, önem ve gerekçesi, RAG metni, izinli aksiyon listesi. Her değer ayrıca izin listesinden ya da biçim denetiminden geçer; geçmeyen değer "Bilinmiyor" olur.

**Neden bu kadar sıkı?** Saldırı paketlerinin içinde gerçek SQL ve betik metinleri var. Bunlar prompt'a girerse modele talimat verebilir (prompt enjeksiyonu). Ham içerik bu yüzden hiçbir aşamada prompt'a girmez.

İstenen biçim: `ÖZET` / `ADIMLAR` (3–5) / `AKSİYONLAR` (izinli listeden 1–3 kod). `parse_report()` yanıtı bölümlerine ayırır; listede olmayan kodları reddedip ayrıca kaydeder, biçim bozuksa `format_ok = false` işaretler. Sıcaklık 0,2.

### 4.7 Worker

Tek işçi, sırayla çalışır, çünkü yerel Ollama aynı anda birden fazla isteği verimli işleyemez. Kuyruk 100 olay; doluysa rapor "Atlandı" olur. Zaman aşımı 180 sn. Rapor olay **açılırken** bir kez yazılır, olay büyüdükçe yenilenmez (Ollama yükünü sınırlamak için; bu bir sınırlılık).

### 4.8 Uçlar ve canlı olaylar

| Uç | Görevi |
|---|---|
| `POST /api/alert` | Paket alır, sayar, olay motoruna verir |
| `GET /api/incidents` | Olay listesi; filtre: `status`, `family`, `severity`, `asset` |
| `GET /api/incidents/{id}` | Olay detayı: örnek paketler, önem gerekçesi, rapor |
| `GET /api/stats` · `/api/health` · `/api/model/metrics` | Sayaçlar · bileşen durumu · model metrikleri |
| `WS /ws/events` | `incident.created`, `incident.updated` (olay başına en fazla saniyede bir), `incident.closed`, `report.updated`, `stats.updated` |

### 4.9 Kendini test et

<details><summary><b>1.</b> Olayın önemi neden modelden değil de bir kuraldan geliyor?</summary>

Önem, "bu olay ne kadar acil?" sorusunun cevabı; liman için neyin kritik olduğu bir iş kararıdır (ör. OT sistemleri kritik). Kural açıklanabilir ve denetlenebilir; her sonuçla gerekçesi de gösterilir. Modelin güveni yalnızca bir düzeltme olarak işe karışır.
</details>

<details><summary><b>2.</b> Llama listede olmayan bir aksiyon önerirse ne olur?</summary>

`parse_report()` o kodu reddeder ve `rejected_actions` alanına yazar; panelde "yok sayılan öneri" olarak gösterilir. Model yalnızca bilgi tabanının bu olay için izin verdiği kodlardan seçebilir.
</details>

<details><summary><b>3.</b> ChromaDB çalışmazsa rapor yine yazılır mı?</summary>

Evet. Aynı belgeler doğrudan `tehditler.json`'dan okunur; raporda kaynak "yedek bilgi tabanı" olarak görünür.
</details>

<details><summary><b>4.</b> Rapor neden olay başına bir kez yazılıyor?</summary>

Llama bir raporu 4–11 saniyede yazıyor ve tek işçi var. Olay büyüdükçe raporu yenilemek kuyruğu tıkar. Bunun bedeli: olay açıldıktan sonra ailesi değişirse rapor eski bilgiye dayanır.
</details>

---

## Bölüm 5 — Panel: veri katmanı, store, kayıtlı oturum (`frontend/src/`)

### 5.1 Katmanlar

```
Sayfalar (pages/) ── bileşenler (components/) ──▶ store (store/AegisProvider.jsx)
                                                       │
                                     services/dataSource.js  (TEK veri arayüzü)
                                      ├─ canlı: api.js (REST) + socket.js (WebSocket)
                                      └─ örnek veri: mock/mockBackend.js (kayıtlı oturum)
```

Bileşenler backend'e doğrudan erişmez; yalnızca `dataSource`'u kullanır. Böylece canlı mod ile örnek veri modu aynı kodu çalıştırır.

### 5.2 Store

[`AegisProvider.jsx`](../frontend/src/store/AegisProvider.jsx): Bellekte en fazla 500 olay tutulur (en yeni önce).

- **Açılışta** REST ile anlık görüntü alınır: `/api/stats` ve son 200 olay.
- **Canlıda** WebSocket olayları `reducer()` ile işlenir. Özet olaylar (`incident.*`) ile tam kayıt (`report.updated`) birleştirilir; tam kayıttaki örnek paketler ve rapor korunur.
- **Bildirim:** Yeni kritik ve yüksek önemli olaylarda çıkar.
- **Yeniden başlama:** Backend yeniden başlarsa (`traffic.started_at` değişir) liste sıfırlanır; aksi hâlde sayaçlarla liste tutarsız olurdu.
- **Yeniden bağlanma:** Bağlantı koparsa, geri geldiğinde anlık görüntü yeniden alınır; kaçan olaylar böylece geri gelir.

Performans: Store, React context yerine küçük bir dış depoda; bileşenler yalnızca ihtiyaç duydukları parçaya abone olur.

### 5.3 WebSocket istemcisi

[`socket.js`](../frontend/src/services/socket.js): Kopunca 1 saniyeden başlayıp en fazla 30 saniyeye kadar artan, rastgele sapmalı aralıklarla yeniden bağlanır. Sunucu 20 saniyede bir ping gönderir; 45 saniye hiç mesaj gelmezse bağlantı ölü sayılır. Üç başarısız denemeden sonra durum "çevrimdışı" olur, denemeye devam eder.

### 5.4 Olay detayı ve rapor

- [`AlertDrawer.jsx`](../frontend/src/components/alerts/AlertDrawer.jsx): Olay detayı URL'de tutulur (`?olay=INC-00001`); her sayfadan açılır ve paylaşılabilir. Erişilebilirlik: açılınca odak panele geçer, Esc ile kapanır, Tab panel içinde kalır.
- [`ReportPanel.jsx`](../frontend/src/components/report/ReportPanel.jsx): Rapor özet ve adımlar olarak gösterilir. Aksiyonlar **"Önerilen aksiyonlar · uygulanmadı"** çipleridir. Rapor metni HTML olarak yorumlanmaz; model ne yazarsa yazsın sayfaya kod olarak giremez.

### 5.5 Örnek veri modu: kayıtlı gerçek oturum

`npm.cmd run dev:mock`, gerçek sistemden kaydedilmiş bir oturumu oynatır:

- **Kayıt** ([`backend/tools/record_session.py`](../backend/tools/record_session.py)): Gerçek backend, simülatör ve yerel Llama 3 çalışırken WebSocket olayları zamanlarıyla kaydedildi. Sonuç: 16 olay, 16 gerçek rapor.
- **Oynatıcı** ([`mock/mockBackend.js`](../frontend/src/services/mock/mockBackend.js)):
  - Kayıttaki zamanları "şimdi"ye kaydırır ve olayları kaydedildiği hızla yayar.
  - Sayfa yenilenince kaldığı yerden devam eder; bitince baştan başlar.
  - Henüz oynatılmamış bir raporu erken göstermez.

**Neden yapay üretici değil?** Gösterilen olaylar ve raporlar uydurma olmasın diye: panelde görülen her rapor gerçekten Llama 3'ün yazdığı bir rapordur. Sayfalarda "Örnek veri" rozeti her zaman görünür.

### 5.6 Kendini test et

<details><summary><b>1.</b> Panel neden hem REST hem WebSocket kullanıyor?</summary>

WebSocket yalnızca bağlandıktan sonra olanları iletir. Geçmiş olaylar (sayfa ilk açıldığında ya da bağlantı kopup geri geldiğinde) REST ile alınır.
</details>

<details><summary><b>2.</b> Örnek veri modundaki raporlar gerçek mi?</summary>

Evet. Oturum gerçek sistemden kaydedildi; raporları gerçekten yerel Llama 3 yazdı. Yalnızca zamanlar oynatma anına kaydırılıyor. Sistem Durumu sayfası ise kayıt anındaki sağlık bilgisini gösterir.
</details>

<details><summary><b>3.</b> Llama'nın yazdığı metin panelde zararlı bir kod çalıştırabilir mi?</summary>

Hayır. Rapor metni HTML olarak yorumlanmaz; React metni kaçışlayarak gösterir. Yalnızca numaralı liste ve kalın yazı gibi birkaç biçim tanınır.
</details>

---

## Bölüm 6 — Testler ve değerlendirme: hangi sayı nereden geliyor

### 6.1 Sayıların kaynağı

| Sayı | Değer | Dosya | Nasıl üretilir |
|---|---|---|---|
| Ayrı test Macro F1 / yanlış alarm | 0,829 / %8,9 | `ml/models/edge/metrics.json` | `python ml/edge/train.py` |
| Karışık test Macro F1 / yanlış alarm | 0,786 / %10,1 | aynı (`mixed_tuned.test`) | aynı |
| Tüm deneyler (E1–E7) | – | `ml/models/edge/experiments.json` | aynı |
| Ayrık veride doğrulama: yanlış alarm / tespit / aile | %3,2 / %96,2 / %93,9 | `ml/models/edge/external_validation.json` | `python ml/edge/external_validation.py` |
| Senaryo paket düzeyi: yanlış alarm / tespit / aile | %10,0 / %90,3 / %77,1 | `ml/models/edge/scenario_evaluation.json` | `python ml/edge/simulator.py --dry-run` |
| Olay motoru, ön kayıtlı son test | 3,71 yanlış olay/sa · 38/40 · %92 | `ml/models/edge/incident_final_check.json` | `python ml/edge/incident_eval.py --final` (tek seferlik) |
| Olay kuralı ve kapalı test | 3,75 yanlış olay/sa · 37/39 · %94 | `ml/models/edge/incident_rule.json`, `incident_evaluation.json` | `python ml/edge/incident_eval.py` |
| Llama rapor biçimi | 5/5 (test), 16/16 (kayıtlı oturum) | `backend/tests/test_llm.py --llm`, `frontend/src/services/mock/session.json` | test komutu, kaydedici |

Ayrıntılı raporlar: `docs/G1_EDGE_MODEL_RAPORU.md` (model, G2 dahil), `docs/G3_BACKEND_RAPORU.md` (olay motoru, backend), `docs/G4_PANEL_RAPORU.md` (panel).

### 6.2 Testler

`python backend/tests/run_all.py` (gerçek Llama için `--llm`):

| Dosya | Ne doğrular |
|---|---|
| `test_packets.py` | 300 gerçek senaryo paketi kabul ediliyor; 12 hatalı girdi reddediliyor |
| `test_incidents.py` | Hedef seçimi, çift gruplama, açma/pencere/kapanma, ısınma, kanıt ve güven şartı, ham içerik yok |
| `test_assets.py` | Adres kuralları, yanıt paketlerinde port, senaryo kapsamı |
| `test_severity.py` | 11 durumluk tablo, sınırlama |
| `test_rag.py` | Her aile ve tür için belge, aile filtresi, JSON yedeği |
| `test_llm.py` | Prompt izin listesi, enjeksiyon denemesi, çözümleme; `--llm` ile gerçek Llama |
| `test_api_incidents.py` | Uçtan uca: 8.000 paketle backend'in açtığı olaylar kuru çalıştırmayla birebir aynı; filtreler, WebSocket |

### 6.3 Önceden yazılmış kurallar ve tutmayan hedefler

Bu projede sonuçları güzelleştirmemek için bir kural izledik: **seçimi sonuçları görmeden yazılmış bir kurala bırakmak ve sonucu olduğu gibi raporlamak.**

| Karar | Önceden yazılan kural | Sonuç |
|---|---|---|
| Ana model (G1) | Doğrulama Macro F1 | E5; ayrık veride doğrulamada teyit edildi |
| Ana model (G2) | Karışık doğrulama Macro F1 | E7 |
| G2 başarı ölçütleri | Senaryoda yanlış alarm < %20 · tespit en fazla ~5 puan düşer · ayrık veride doğrulamada yanlış alarm ≤ %10 | ✅ · **❌ (−7,3 puan)** · ✅ |
| Olay kuralı | Ayarda ≤ 6 yanlış olay/sa, sonra en çok tespit | Kapalı testte 3,75/sa ✅ |

**Değerlendirmede bulunan ve düzeltilen hatalar** (hepsi raporlarda var):
- Olay motoru saldırganı da hedef sanıyordu (G3.3).
- Senaryo üreticisinde son 7 atak arada sakin trafik olmadan art arda geliyordu (G3.3). Düzeltildi, tüm ölçümler yenilendi.
- Veri setindeki kayık satırlar backend'de reddediliyordu (G3.7). Düzeltildi; sonuçlar değişmedi.

### 6.4 Kendini test et

<details><summary><b>1.</b> "Kapalı test" ne demek, neden gerekti?</summary>

Tasarımı değiştirirken değerlendirme senaryosunun sonuçlarını gördük; o senaryo artık bağımsız değildi. Son tasarımı, kural seçiminde kullanılmayan yeni bir senaryoda (tohum 99) ölçtük; raporlanan olay sonuçları bu senaryodan. Ama "hiç görülmemiş, bir kez ölçülmüş" denemez. Senaryo ilk kez ölçüldüğünde (33/39 atak) SQL sonuçları incelendi ve senaryo üreticisinde hata bulundu. Üretici düzeltilip senaryo aynı tohumla yeniden üretildi ve yeniden ölçüldü (37/39). Tahmin modülündeki IP/port temizliğinden sonra ölçüm bir kez daha çalıştırıldı; sonuç aynı çıktı. Senaryo ayrıca görülmüş senaryoyla 3.127 (%8) kaynak satırı paylaşıyor. Doğru ifade: "ayrı bir test senaryosunda". Bu yüzden 4 Aralık'ta ek bir **son test** yapıldı: önceki üç senaryoyla hiç ortak satırı olmayan yeni bir senaryo üretildi, kural ve ölçüt ölçümden önce kaydedilip commit edildi ve ölçüm bir kez yapıldı. Sonuç: saatte 3,71 yanlış olay, 40 atağın 38'i, aile doğruluğu %92; ölçüt sağlandı. Bu senaryo da aynı test ortamından geliyor.
</details>

<details><summary><b>2.</b> Hangi hedefimizi tutturamadık?</summary>

Karışık eğitimde saldırı tespitinin en fazla ~5 puan düşmesini hedeflemiştik; 7,3 puan düştü (özellikle Password ve DDoS_HTTP). Bunu gizlemeden raporladık. Eski modelin yüksek tespiti kısmen normal trafiğin üçte birine "saldırı" demesinden geliyordu.
</details>

<details><summary><b>3.</b> Sistemin uçtan uca çalıştığını nasıl gösteriyoruz?</summary>

İki yolla. Otomatik test, 8.000 gerçek paketi backend'e gönderip açılan olayların kuru çalıştırmayla birebir aynı olduğunu doğruluyor. Ayrıca gerçek sunucu, simülatör ve Llama 3 ile canlı denemeler yapıldı ve panel tarayıcıda kontrol edildi.
</details>

---

## Bölüm 7 — Sınırlılıklar, sonraki aşamalar ve olası jüri soruları

### 7.1 Sınırlılıklar

| Konu | Açıklama |
|---|---|
| Simüle trafik | Paketler gerçek bir limandan değil, Edge-IIoTset test ortamından gelir. Liman ve varlıklar kurgusaldır. |
| Tek test ortamı | Saldırılar tek bir ortamda, tek saldırgan makineden üretildi (web saldırıları DVWA üzerinde). Başka ağlara genelleme doğrulanmadı. Çift gruplama, saldırganın yalnızca saldırı sırasında konuşmasından yararlanıyor. |
| Veri kalitesi | DDoS_UDP ve MITM satırlarında sütun kayması var; bu türlerin yüksek başarısı kısmen bundan gelebilir. Modbus verisi neredeyse yok. |
| Zayıf türler | Password (ayrı testte recall %34), Fingerprinting (%28), DDoS_HTTP (%57). |
| Yanlış alarm | Paket düzeyinde ~%10; olay kuralı bunu büyük ölçüde süzüyor ama tamamen değil. Soğuk başlangıçta ~1 ek yanlış olay. |
| Yoğun senaryo | Ataklar arasında ~23–27 sn var; gerçek ağdan çok daha yoğun. |
| Rapor | Olay açılırken bir kez yazılır. Llama bazen fazla kesin konuşur ("kontrol ele geçirildi") ya da uygun olmayan aksiyon seçer (fidye yazılımına "hesap kilitle"). |
| Kalıcılık ve güvenlik | Olaylar bellekte; yeniden başlatınca silinir. Kimlik doğrulama yok; sistem yalnızca yerelde çalışmak için tasarlandı. |
| Bilgi tabanı | Özet rehber; uzman incelemesinden geçmedi. |

### 7.2 Sonraki aşamalar (hocanın mimarisi)

| Aşama | İçerik |
|---|---|
| **A — Ajanlar** | Orkestratör, olayı ailesine göre 5 uzman ajandan birine yönlendirir. Altyapı hazır: her olayın tek bir ailesi var, bilgi tabanı ve aksiyon kodları aileye göre ayrılmış. |
| **B — Aksiyon ekranı** | Analist, önerilen aksiyonları onaylar ya da reddeder; onaylananlar simüle bir güvenlik duvarına uygulanır (ör. engellenen IP'nin paketleri artık olay açmaz). |
| **C — Fine-tuning verisi** | Kendi olaylarımız, Llama raporları ve analistin düzeltmeleri (B'den) eğitim verisine dönüşür. G3.6'daki kalite sorunları ilk hedefler. |
| **D — Fine-tuning** | Yerel Llama'nın bu veriyle ince ayarı (ör. LoRA). |
| **E — Değerlendirme ve tez** | Fine-tuning öncesi/sonrası rapor kalitesi, aksiyon doğruluğu, uçtan uca süre. |

### 7.3 Olası jüri soruları

<details><summary><b>1.</b> "Modeliniz %99 doğruluk veren makalelerden neden daha düşük?"</summary>

Çünkü sızıntılı alanları (akış numarası, sıra numarası gibi oturuma özgü alanlar) bilerek çıkardık ve bölmeyi kayıt sırasına göre yaptık. Yazarların alanlarıyla bizim sonucumuz da çok yüksek çıkıyordu, ama bunun bir kısmının ezber olduğunu gösterdik (E1–E2). Ayrıca modeli gerçekçi karışık trafikte ve aynı test ortamının eğitimde kullanılmayan 2 milyon satırında doğruladık; çoğu çalışma bunu yapmıyor.
</details>

<details><summary><b>2.</b> "Neden bulut tabanlı büyük bir model (GPT vb.) kullanmadınız?"</summary>

Liman ağ verisi hassas; dışarı çıkmaması gerekiyor. Bu yüzden her şey yerel: model, bilgi tabanı ve Llama 3 (8B, tek bir RTX 4060 üzerinde rapor başına 4–11 sn). Sonraki aşamada kendi verimizle ince ayar yapmayı planlıyoruz.
</details>

<details><summary><b>3.</b> "LLM yanlış bir şey önerirse ne olur?"</summary>

Üç güvence var: (1) Model yalnızca bilgi tabanının izin verdiği aksiyon kodlarını seçebilir; diğerleri reddedilir. (2) Aksiyonlar uygulanmaz, yalnızca öneri olarak gösterilir; analist onayı sonraki aşamada. (3) Prompt'a ham paket içeriği girmediği için saldırgan, paket içine yazdığı metinle modeli yönlendiremez.
</details>

<details><summary><b>4.</b> "Neden paket başına değil olay başına alarm?"</summary>

Saniyede onlarca paket geliyor ve model tek tek paketlerde yanılabiliyor (~%10). Paket başına alarm, analisti boğardı. Olay motoru, aynı saldırgandan aynı varlığa gelen paketleri toplayıp yalnızca yeterli kanıt birikince olay açıyor (kapalı testte saatte 3,75 yanlış olay).
</details>

<details><summary><b>5.</b> "Test ettiğiniz senaryoyu kendiniz ürettiniz; sonuçlara nasıl güvenelim?"</summary>

Senaryolar, eğitimde hiç kullanılmayan ayrı bir dosyadan üretildi; paket ölçümünde eğitim dosyasıyla çakışan satırlar, olay ölçümünde ise paketlerinin çoğu eğitim dosyasında bulunan ataklar sayılmadı. Kural bir senaryoda seçilip başka bir senaryoda ölçüldü. Dürüst sınır: test senaryosunu ilk ölçümden sonra inceledik, üreticide hata bulup senaryoyu yeniden ürettik ve tekrar ölçtük; ayrıca görülmüş senaryoyla %8 satır paylaşıyor. Tam bağımsız bir ölçüm sonraki iş.
</details>

<details><summary><b>6.</b> "Bu sistem gerçek bir limanda çalışır mı?"</summary>

Doğrudan değil. Şu an simüle trafikle ve kurgusal varlıklarla çalışıyor. Gerçek bir ağda (1) model o ağın trafiğiyle yeniden eğitilmeli ya da en azından doğrulanmalı, (2) varlık envanteri gerçek adreslerle doldurulmalı, (3) kalıcı depolama ve kimlik doğrulama eklenmeli. Mimari buna uygun: tespit, olay, rapor ve panel katmanları birbirinden ayrı.
</details>
