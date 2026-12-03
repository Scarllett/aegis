# AEGIS — Mimari ve Kod Rehberi

> **Bu rehber ne için?** Sunumda ve jüri sorularında AEGIS'i kendi cümlelerinizle anlatabilmeniz için.
> Bölüm bölüm okuyun. Her bölümün sonundaki "Kendini test et" sorularını cevaplayamıyorsanız o bölümü tekrar okuyun ya da sorun.

| Bölüm | Konu | Durum |
|---|---|---|
| 1 | Büyük resim: bir kaydın yolculuğu | ✅ Hazır |
| 2 | Makine öğrenmesi (`ml/`) | Sırada |
| 3 | Backend (`backend/aegis_api/`) | — |
| 4 | RAG ve Llama 3 | — |
| 5 | Frontend (`frontend/src/`) | — |
| 6 | Tasarım kararları ve gerekçeleri | — |
| 7 | Sınırlamalar ve olası jüri soruları | — |

---

## Bölüm 1 — Büyük resim: bir kaydın yolculuğu

### 1.1 AEGIS tek cümlede

**AEGIS, bir ağ bağlantısına bakıp saldırı olup olmadığına ve saldırının türüne karar veren, saldırıysa bilgi tabanından çözüm adımlarını bulup yerel bir dil modeline Türkçe müdahale raporu yazdıran ve bunların hepsini canlı bir panelde gösteren bir sistemdir.**

Sistemin dört parçası var:

```
┌────────────┐   POST    ┌──────────────┐  arka plan  ┌──────────────────┐
│ Simülatör  │ ────────▶ │   Backend    │ ──────────▶ │ ChromaDB + Llama3│
│ + XGBoost  │           │  (FastAPI)   │ ◀────────── │  (RAG + rapor)   │
│   ml/      │           │ backend/     │             └──────────────────┘
└────────────┘           └──────┬───────┘
                                │ WebSocket (canlı) + REST (geçmiş)
                                ▼
                         ┌──────────────┐
                         │  SOC Paneli  │
                         │  frontend/   │
                         └──────────────┘
```

### 1.2 Bir kaydın yolculuğu (gerçek bir örnekle)

18 Kasım'daki gerçek testten bir kaydı baştan sona takip edelim. Bu kayıt NSL-KDD test setinde **`neptune`** etiketli bir saldırı: aynı makineye çok sayıda yarım bırakılmış bağlantı açarak onu çökertmeye çalışan bir DoS saldırısı.

---

**Adım 1 — Simülatör kaydı okur.**
[`ml/simulator.py`](../ml/simulator.py) → `main()` (satır 70)

Simülatör, `KDDTest+.txt` dosyasından bir satır okur. Bu satırda bağlantıyı tarif eden **41 özellik** var:

```
protocol_type = tcp       service = private     flag = REJ
src_bytes = 0             dst_bytes = 0         count = 124   ...
```

Gerçek bir ağ trafiği olmadığı için, simülatör bu satırları saniyede bir göndererek canlı trafik varmış gibi davranır.

---

**Adım 2 — Model karar verir.**
[`ml/predict.py`](../ml/predict.py) → `predict_traffic()` (satır 45)

Eğitilmiş XGBoost modeli 41 özelliğe bakıp **beş sınıfın her biri için bir olasılık** hesaplar:

```
Normal: 0.00   DoS: 1.00   Probe: 0.00   R2L: 0.00   U2R: 0.00
```

En yüksek olasılık kazanır: **tahmin = DoS, güven = 1.00**. Bu adım simülatörün içinde, yani backend'e gitmeden önce olur.

---

**Adım 3 — Sonuç backend'e gönderilir.**
[`ml/simulator.py`](../ml/simulator.py) → `send_with_retry()` (satır 34)

Simülatör şu JSON'u `POST http://127.0.0.1:8000/api/alert` adresine yollar:

```json
{
  "features": { ...41 özellik... },
  "prediction": "DoS",
  "confidence": 1.0,
  "actual_label": "neptune",
  "probabilities": { "Normal": 0.0, "DoS": 1.0, ... }
}
```

`actual_label`, veri setinin **gerçek** etiketidir. Model bunu görmez; sadece panelde "model doğru mu bildi?" diye karşılaştırmak için taşınır. Backend erişilemezse simülatör 1, 2, 4 ve 8 saniye bekleyip tekrar dener.

---

**Adım 4 — Backend kaydı karşılar.**
[`backend/aegis_api/main.py`](../backend/aegis_api/main.py) → `receive_alert()` (satır 119)

Burada iki şey kontrol edilir:

1. **Veri geçerli mi?** Alan sayısı, tipler ve uzunluklar kontrol edilir. Bozuk veri `422` hatasıyla reddedilir.
2. **Tahmin "Normal" mi?** Normalse kayıt sadece sayaçlara eklenir ve iş biter. Rapor üretilmez (bkz. 1.4).

Bizim kaydımız DoS olduğu için devam eder.

---

**Adım 5 — Alarm oluşturulur.**
[`backend/aegis_api/store.py`](../backend/aegis_api/store.py) → `create_alert()` (satır 77)

Backend kayda üç bilgi ekler:

| Eklenen | Değer | Nereden |
|---|---|---|
| `id` | `1a58cc68-…` | Rastgele benzersiz kimlik |
| `severity` (önem) | **high** | [`severity.py`](../backend/aegis_api/severity.py) → DoS her zaman "yüksek" |
| `asset` (hedef varlık) | **tos** | [`assets.py`](../backend/aegis_api/assets.py) → `private` servisi, Terminal İşletim Sistemi'ne eşlenmiş |

Alarm bellekteki listeye eklenir ve raporun durumu **`pending`** (kuyrukta) olarak işaretlenir.

---

**Adım 6 — Panele "yeni alarm var" denir. Bu anlıktır.**
[`backend/aegis_api/events.py`](../backend/aegis_api/events.py) → `broadcast()` (satır 38)

Backend, WebSocket ile bağlı bütün panellere `alert.created` olayını gönderir. Panelde alarm **hemen** görünür. Rapor henüz yok, ama ekranda "Kuyrukta" yazar.

Aynı anda simülatöre `202 Accepted` cevabı döner. Simülatör raporu beklemeden bir sonraki kayda geçer.

---

**Adım 7 — Rapor kuyruğa girer.**
[`backend/aegis_api/worker.py`](../backend/aegis_api/worker.py) → `enqueue()` (satır 54) ve `_process()` (satır 84)

Arka planda tek bir "işçi" (worker) çalışır ve kuyruktaki alarmları **sırayla** alır. Sırası gelince durumu **`processing`** (hazırlanıyor) yapar ve panele haber verir.

---

**Adım 8 — Bilgi tabanından çözüm aranır (RAG).**
[`backend/aegis_api/rag.py`](../backend/aegis_api/rag.py) → `retrieve()` (satır 78)

ChromaDB'den **"DoS" kategorisine ait** belge istenir. Dönen metin şu:

> *Kategori: DoS | Açıklama: Hizmet aksatma saldırısı… | Çözüm: Trafik filtreleme kurallarını sıkılaştırın, rate limiting uygulayın ve gereksiz portları kapatın.*

---

**Adım 9 — Llama 3 raporu yazar.**
[`backend/aegis_api/llm.py`](../backend/aegis_api/llm.py) → `build_prompt()` (satır 35) ve `generate()` (satır 57)

Backend, Llama 3'e bir talimat (prompt) hazırlar: saldırı türü, önem seviyesi, güven skoru, protokol, servis, bayrak, bayt sayıları ve **RAG'den gelen çözüm metni**. Bu talimat yerel Ollama'ya gönderilir; Llama 3 yaklaşık 5–7 saniyede Türkçe raporu yazar.

---

**Adım 10 — Rapor panele ulaşır.**
[`worker.py`](../backend/aegis_api/worker.py) → `_publish()` (satır 79) → panelde [`AegisProvider.jsx`](../frontend/src/store/AegisProvider.jsx) → `reducer()` (satır 62)

Durum **`ready`** (hazır) olur ve `report.updated` olayı panele gider. Paneldeki "store" kaydı günceller; alarm detay panelinde [`ReportPanel.jsx`](../frontend/src/components/report/ReportPanel.jsx) raporu biçimli şekilde gösterir.

---

### 1.3 En önemli fikir: iki ayrı hız

AEGIS'in tasarımındaki en önemli karar şu: **alarm hızlı yoldan, rapor yavaş yoldan gider.**

```
zaman →   0 sn                                   ~6 sn
          │                                      │
Hızlı yol ├─ tahmin → kayıt → panelde alarm ✔    │
          │  (milisaniyeler)                     │
Yavaş yol ├─ kuyruk → RAG → Llama 3 ─────────────┴─ panelde rapor ✔
```

**Neden?** İlk sürümde (v1) backend, Llama 3 raporu bitirene kadar simülatörü bekletiyordu. Llama yavaşlarsa ya da kapanırsa bütün akış duruyordu. Şimdi:

- Llama 3 kapalı olsa bile **alarmlar gelmeye devam eder**; sadece rapor "Hata" olur.
- Saldırılar ardı ardına gelirse raporlar kuyrukta sırasını bekler; sistem tıkanmaz.
- Kuyruk dolarsa (100 alarm) yeni raporlar "Atlandı" olarak işaretlenir, ama alarmların kendisi kaybolmaz.

### 1.4 Normal bir kayıt ne olur?

Model "Normal" derse:

1. Backend kaydı **sadece sayar**: toplam trafik, normal trafik, dakikalık zaman çizelgesi.
2. Alarm oluşturulmaz, Llama 3 çağrılmaz.
3. Panel saniyede bir güncellenen istatistikle ("Analiz edilen trafik" kartı ve trafik grafiği) bunu görür.

Test setindeki kayıtların yaklaşık %43'ü normal. Bunların her biri için rapor yazdırmak, v1'deki gereksiz yükün ana kaynağıydı.

### 1.5 Üç farklı bağlantı

| Bağlantı | Kimden kime | Ne zaman | Benzetme |
|---|---|---|---|
| **HTTP POST** `/api/alert` | Simülatör → Backend | Her kayıtta | Mektup göndermek |
| **REST GET** `/api/alerts`, `/api/stats` … | Panel → Backend | Sayfa açılınca, filtre değişince, yeniden bağlanınca | Arşivden dosya istemek |
| **WebSocket** `/ws/events` | Backend → Panel | Her olayda, anında | Açık telefon hattı |

Panel neden ikisini birden kullanıyor? WebSocket sadece **bağlandıktan sonra** olanları iletir. Sayfa ilk açıldığında ya da bağlantı kopup geri geldiğinde, geçmişi REST ile ister. Kopukluk sırasında kaçan alarmlar böylece geri gelir.

### 1.6 Kim neyden sorumlu?

| Klasör | İçerik | Sorumlu |
|---|---|---|
| `ml/` | Veri seti, eğitim, tahmin, simülatör | **Yusuf Demirci** |
| `backend/` | API, alarm deposu, kuyruk, RAG, Llama 3 bağlantısı | **Mehmet Ali Salman** |
| `frontend/` | SOC paneli | Ortak |
| `shared/` | Liman varlık listesi (backend ve panel aynı dosyayı okur) | Ortak |

Sunumda herkes kendi kısmını derinlemesine, diğerlerini ise bu bölümdeki seviyede anlatabilmeli.

### 1.7 Kendini test et

Önce kendin cevapla, sonra açıp kontrol et.

<details><summary><b>1.</b> Saldırı türü tahmini nerede yapılır: simülatörde mi, backend'de mi?</summary>

Simülatörde. `predict_traffic()` simülatörün içinde çağrılır; backend'e tahmin edilmiş sonuç gelir. (Bu, "ara katman" fikrine uygun: backend, tahmini dışarıdaki bir tespit aracından alıyormuş gibi tasarlandı.)
</details>

<details><summary><b>2.</b> Llama 3 kapalıysa ne olur?</summary>

Alarmlar normal şekilde gelir ve panelde görünür. Sadece raporlar "Hata" durumuna düşer. Akış durmaz, çünkü rapor üretimi arka plandaki kuyrukta yapılıyor.
</details>

<details><summary><b>3.</b> Bir DoS alarmının önem seviyesi neden "Yüksek"?</summary>

`severity.py` içindeki sabit kural yüzünden: DoS → Yüksek, Probe → Orta, R2L ve U2R → Kritik. Güven skoru 0,70'in altındaysa seviye bir kademe düşer. Bu bir model çıktısı değil, bizim belirlediğimiz deterministik bir kural.
</details>

<details><summary><b>4.</b> `actual_label` neden gönderiliyor? Model onu kullanıyor mu?</summary>

Hayır, model kullanmıyor. Sadece panelde "model doğru tahmin etti mi?" karşılaştırması ve "canlı doğruluk" göstergesi için taşınıyor. Gerçek bir ağda böyle bir etiket olmaz; bunu sunumda açıkça söylemek gerekir.
</details>

<details><summary><b>5.</b> Panel ilk açıldığında geçmiş alarmları nereden alıyor?</summary>

REST ile: `GET /api/alerts` ve `GET /api/stats`. WebSocket ise yalnızca bağlandıktan sonraki yeni olayları getirir.
</details>

<details><summary><b>6.</b> Normal trafik için neden rapor üretilmiyor?</summary>

Gereksiz olduğu için: rapor bir müdahale önerisi, normal trafikte müdahale edilecek bir şey yok. Ayrıca trafiğin yaklaşık yarısı normal; her biri için Llama 3 çağırmak sistemi gereksiz yere yavaşlatır. Bu, v1'deki sorunlardan biriydi.
</details>
