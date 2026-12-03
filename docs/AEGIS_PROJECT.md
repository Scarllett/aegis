# AEGIS PROJECT DOCUMENTATION

## 1. Project Information

**Project Name:** AEGIS

**Full Name:** Yapay Zeka Destekli Siber Güvenlik İhlal Tespit ve Olay Müdahale Sistemi

**Project Type:** AI-Powered Cybersecurity Monitoring and Incident Response System

**Project Goal:**

Ağ trafiğini gerçek zamanlı analiz ederek siber güvenlik tehditlerini tespit etmek, tehditleri sınıflandırmak ve LLM destekli müdahale raporları oluşturmak.

Frontend tarafında sistemin bütün çalışma durumunu görselleştiren profesyonel bir SOC Dashboard geliştirilecektir.

## 2. Sistem Mimarisi (sürüm 3, 2026-11-27)

Eski sistem (NSL-KDD, paket başına alarm) `legacy/v2_nslkdd/` klasöründedir. Aşağıdaki akış güncel sistemi anlatır.

### Veri akışı

1. **Simülatör** (`ml/edge/simulator.py`): Edge-IIoTset karışık trafik senaryosunu paket paket oynatır.
2. **Model** (`ml/edge/predict.py`): Her paket, durum takipli özellik çıkarıcıdan ve XGBoost 3.2'den geçer. Çıktı: tür, aile, güven, ağ bağlamı ve kanıt etiketleri.
3. **Backend** (`backend/aegis_api`, FastAPI v3): `POST /api/alert` paketi doğrular ve sayar.
4. **Olay motoru** (`ml/edge/incidents.py`): Saldırı paketlerini (korunan varlık, karşı taraf) çiftine göre olaylara gruplar.
5. **Olay kaydı:** Olaya varlık (`shared/port_assets.json`) ve önem seviyesi (aile + varlık kritikliği + güven) eklenir.
6. **Rapor:** Olay açılınca worker, ChromaDB'den (RAG) aile ve tür belgelerini getirir ve yerel Llama 3'e Türkçe bir rapor yazdırır. Rapor özet, adımlar ve izinli listeden seçilmiş aksiyon kodlarından oluşur.
7. **Panel** (React): Olayları WebSocket ve REST üzerinden canlı gösterir. Aksiyonlar "uygulanmadı" olarak işaretlidir.

### Sistem davranışı

- Normal paketler sayılır, olay açmaz.
- Tek bir saldırı tahmini olay açmaz. Grup için 30 sn içinde güveni en az 0,6 olan 20 saldırı paketi gerekir (kural ayar senaryosunda seçildi). Olay, 15 sn yeni saldırı paketi gelmezse kapanır.
- Rapor olay başına bir kez, olay açılırken yazılır.
- Hiçbir veri dışarı çıkmaz: model, RAG ve LLM yereldir.

**Güncelleme (2026-11-11):** Kullanıcı onayıyla "ML ve backend'e dokunma" kuralı esnetildi.

## 3. Makine Öğrenmesi

- **Veri seti:** Edge-IIoTset (`ML-EdgeIIoT-dataset.csv` eğitim; `DNN-EdgeIIoT-dataset.csv` ayrık veride doğrulama ve senaryolar). 14 saldırı türü + Normal, 5 aile: DoS/DDoS, Keşif, MITM, Enjeksiyon, Kötü amaçlı yazılım. Eşleme: `ml/edge/edge_mapping.py`.
- **Model:** XGBoost `multi:softprob`, 15 sınıf, sürüm **3.2.0-edge**, deney **E7 `stateful_mixed`**.
  - **Özellikler:** Sıkı alan politikası (IP, port, zaman ve oturum kimlikleri çıkarılır) + paket içeriği + bağlantı durumu + kaynak/hedef pencereleri.
  - **Karışık eğitim:** Ayrı kayıtlara ek olarak, saldırı ve normal trafiğin iç içe aktığı diziler.
  - **Eşik:** Karışık doğrulamada seçildi, t = 0,25. P(Normal) ≥ t ise Normal, değilse en olası saldırı.
- **Bölme:** Her tür kendi kayıt sırasına göre %70 eğitim / %10 doğrulama / %20 test. Seçimler yalnızca doğrulamada yapıldı.
- **Sonuçlar:**
  - Ayrı test: Macro F1 0,829, yanlış alarm %8,9.
  - Karışık test: Macro F1 0,786, yanlış alarm %10,1.
  - Ayrık veride doğrulama (2,06 milyon satır, aynı test ortamı): yanlış alarm %3,2, tespit %96,2.
  - Ayrıntılar: `docs/G1_EDGE_MODEL_RAPORU.md`.
- **Dosyalar:** `ml/models/edge/aegis_edge_xgb.pkl` (model), `metrics.json`, `experiments.json`, `external_validation.json`, `incident_rule.json`, `incident_evaluation.json`, `scenario_evaluation.json`.

## 4. Backend

- **Framework:** FastAPI, asenkron. Sürüm 3.0.0-dev. Başlatma: `uvicorn aegis_api.main:app`.
- **Uçlar:**
  - `POST /api/alert`: paket alır.
  - `GET /api/incidents`: filtreler `status`, `family`, `severity`, `asset`.
  - `GET /api/incidents/{id}`
  - `GET /api/stats`, `GET /api/health`, `GET /api/model/metrics`
  - `WS /ws/events`: `incident.created/updated/closed`, `report.updated`, `stats.updated`.
- **Modüller:** `schemas` (paket doğrulama), `store` (trafik sayaçları, olay deposu), `incident_view` (olay kaydı), `assets` (IP/port → varlık), `severity` (önem ve gerekçe), `rag` (ChromaDB `aegis_bilgi_v3`, JSON yedeği), `llm` (prompt ve çözümleme), `worker` (rapor kuyruğu).
- **Güvenlik:** Prompt'a yalnızca doğrulanmış ve izinli değerler girer; ham paket içeriği girmez. Model yalnızca izinli aksiyon kodlarını seçebilir.
- **Testler:** `backend/tests/run_all.py`, 7 dosya. Ayrıntılar: `docs/G3_BACKEND_RAPORU.md`.

## 5. Frontend

- **Yığın:** React 19, Vite, Tailwind, Lucide, Recharts, Framer Motion, Axios.
- **Sayfalar:** Genel Bakış, Olaylar, Varlıklar (liman haritası), Tehdit İstihbaratı (MCAD), Model Performansı, Sistem Durumu.
- **Veri modları:**
  - Canlı (`npm run dev`): gerçek backend.
  - Örnek veri (`npm run dev:mock`): kayıtlı gerçek oturumun yeniden oynatılması.
- **Tasarım:** Koyu SOC teması. Kırmızı, turuncu ve sarı yalnızca önem seviyesi için kullanılır; aileler kategorik renklerle gösterilir.
- **Ayrıntılar:** `docs/G4_PANEL_RAPORU.md`.

## 6. Geliştirme Kuralları

1. Adım adım ilerlenir; her aşamada kullanıcının açık onayı alınır.
2. Yan bulgular kendiliğinden düzeltilmez; önce bildirilir, sorulur.
3. Dosyalar silinmez; eski sürümler `legacy/` klasörüne taşınır.
4. Örnek veri ile gerçek veri her zaman açıkça ayrılır.
5. Doğrulanmamış uç veya veri alanı varmış gibi kabul edilmez.
6. Her aşama test edilir; test edilmemiş şey test edilmiş gibi gösterilmez.
7. Seçimler (eşik, kural, model) önceden yazılmış kurallarla ve testi görmeden yapılır; sonuçlar olduğu gibi raporlanır.
8. Bulut model kullanılmaz; veri dışarı çıkmaz.
9. Belgeler her onaylanan aşamadan sonra güncellenir.

## 7. Yol Haritası

| Aşama | Açıklama | Durum |
|---|---|---|
| G1 | Edge-IIoTset modeli, sızıntı ve yanlış alarm düzeltmeleri, ayrık veride doğrulama | Tamamlandı |
| G2 | Karışık trafik senaryosu ve simülatör; karışık eğitim (model 3.2) | Tamamlandı |
| G3 | Backend: olay motoru, varlık, önem, RAG, olay başına Llama raporu, API | Tamamlandı |
| G4 | Panelin yeni backend'e geçirilmesi, kayıtlı oturumla örnek veri modu | Tamamlandı |
| G5 | Test ve dokümantasyon (README, kod rehberi, özet) | Tamamlandı |
| A | Aileye göre 5 uzman ajan ve orkestratör (hocanın mimarisi) | Bekliyor |
| B | Aksiyon ekranı: analist onayı + simüle güvenlik duvarı | Bekliyor |
| C | Fine-tuning verisi (kendi raporlarımız + analist düzeltmeleri) | Bekliyor |
| D | Llama fine-tuning | Bekliyor |
| E | Değerlendirme ve tez | Bekliyor |

Eski NSL-KDD yol haritası (Adım 0–4, 2026-11-11/13) tamamlanmıştı; ayrıntıları değişiklik günlüğündedir.

## 8. Proje Durumu (2026-11-27)

- **ML:** Model 3.2.0-edge tamamlandı ve doğrulandı.
- **Backend:** v3 tamamlandı; canlı uçtan uca denemesi gerçek Llama 3 ile yapıldı.
- **Frontend:** Yeni backend'e bağlı; iki modda da tarayıcıda doğrulandı.
- **Testler:** 7/7 backend test dosyası geçiyor (gerçek Llama denemesi dahil).
- **Açık konular:** Bkz. README "Bilinen sınırlılıklar".

## 9. Mimari Kararlar

Bu bölüm yalnızca kullanıcı tarafından onaylanmış kararlarla güncellenir.

**Güncel (Edge-IIoTset, sürüm 3):**
- **(2026-11-22)** Veri seti NSL-KDD'den Edge-IIoTset'e geçti (14 tür, 5 aile). Hocanın mimarisi hedef: orkestratör → aileye göre 5 uzman ajan → yerel LLM → aksiyon önerisi (analist onayı + simüle güvenlik duvarı) → kendi verimizle fine-tuning.
- **(2026-11-22)** Sıkı alan politikası: IP, port, zaman ve oturum kimlikleri modele girmez.
- **(2026-11-23)** Model seçimi karışık doğrulamaya göre yapılır (gerçek kullanım karışık trafik). E7 seçildi.
- **(2026-11-23)** Backend yalnızca Edge-IIoTset ile çalışır; NSL-KDD akışı `legacy/` klasörüne taşındı. Panel G4'e kadar canlı modda çalışmadı.
- **(2026-11-25)** Olay = (korunan varlık, karşı taraf) grubu. Korunan adresler varlık envanterinden gelir; `192.168.0.170` test ortamının saldırgan makinesi olduğu için envanterde yoktur.
- **(2026-11-25)** Olay kuralı ayar senaryosunda önceden yazılmış kuralla seçilir ve ayrı bir test senaryosunda ölçülür (bu senaryonun neden tamamen bağımsız sayılmadığı: `docs/G3_BACKEND_RAPORU.md`).
- **(2026-11-25)** Önem = aile temel seviyesi + varlık kritikliği − düşük güven; Türkçe gerekçeyle birlikte.
- **(2026-11-25)** Bilgi tabanı 5 aile + 14 tür; 8 aksiyon kodu. Aksiyonlar yalnızca öneridir.
- **(2026-11-27)** Örnek veri modu, gerçek sistemden kaydedilmiş bir oturumu oynatır (yapay üretici yok).

**Eski (NSL-KDD dönemi; tarihsel kayıt, bir kısmı artık geçerli değil):**
- **(2026-11-11)** ML ve backend frontend ihtiyaçlarına göre değiştirilebilir.
- **(2026-11-11)** Model 5 sınıflı olacak: Normal, DoS, Probe, R2L, U2R.
- **(2026-11-11)** İletişim: WebSocket (canlı olaylar) + REST GET (geçmiş ve anlık görüntü).
- **(2026-11-11)** Backend asenkron olacak: Normal trafik anında elenecek, Llama 3 arka planda çalışacak.

- **(2026-11-11, varsayılan olarak uygulandı)** Alarm deposu bellek içi (en fazla 1000 alarm, yeniden başlatınca sıfırlanır). Arayüz SQLite'a geçişe uygun.
- **(2026-11-11, varsayılan olarak uygulandı)** Önem seviyesi: U2R/R2L kritik, DoS yüksek, Probe orta; güven < 0.70 ise bir seviye düşer.
- **(2026-11-13)** Alan: **liman güvenliği**. AEGIS, mevcut güvenlik araçlarının üzerinde çalışan bir ara katman olarak konumlanıyor.
  - Kurgusal "Örnek Liman" varlık envanteri kullanılacak, gerçek liman adı kullanılmayacak. NSL-KDD `service` alanı varlıklara eşlenecek.
  - RAG kaynakları: MCAD (`extras/mcad_veri.json`, 424 denizcilik vakası) ve IMO/BIMCO/IACS rehberlerinin kaynaklı Türkçe özetleri.
  - OT/IoT veri seti bu projenin kapsamı dışında ("gelecek çalışmalar").

## 10. Change Log

### 2026-11-11 — Adım 1 ve Adım 2
- Yeni klasör yapısı oluşturuldu (`ml/`, `backend/`, `docs/`, `extras/`, `frontend/`). Dosyalar kopyalandı; eski klasörler silinmedi.
- Eklenenler: `requirements.txt`, `.gitignore`, `ml/attack_mapping.py`.
- `ml/main.py` ve `ml/predict.py` 5 sınıflı olarak yeniden yazıldı.
- `ml/simulator.py`: yalnızca veri yolu `ml/data/` olarak güncellendi.
- Test sonuçları (Claude tarafından çalıştırıldı; KDDTest+ üzerinde, eğitim 1 dk 45 sn):
  - 5 sınıf doğruluk 0.7860, Macro F1 0.5602, Normal/Saldırı doğruluğu 0.7995
  - Recall: Normal 0.97, DoS 0.84, Probe 0.69, R2L 0.12, U2R 0.07
  - R2L ve U2R düşük, ama nedenleri farklı: U2R test örneklerinin %82'si eğitimde hiç bulunmayan türler (çoğu httptunnel); R2L test örneklerinin %80'i eğitimde görülen türler, ancak bunlar eğitimde çok az örnekli ve farklı dağılıyor (ör. guess_passwd eğitimde 53, testte 1.231). (2026-11-23'te düzeltildi.)
  - `predict.py` demosu ve simülatör veri formatı uyumu doğrulandı.
  - Kullanıcının kendi bilgisayarındaki testi bekleniyor.

### 2026-11-11 — Adım 3: Backend v2

**Yeni dosyalar (`backend/aegis_api/`):** `config.py`, `schemas.py`, `severity.py`, `store.py`, `events.py`, `rag.py`, `llm.py`, `worker.py`, `main.py`

**Değişenler:**
- `backend/veritabani_kur.py`: script'e göre mutlak yol kullanıyor, `upsert` ile tekrar çalıştırılabiliyor.
- `ml/simulator.py`: `--limit`, `--delay`, `--start`, `--shuffle`, `--url` parametreleri; `probabilities` ve `model_version` alanları; zaman aşımı 10 sn.
- `backend/backend.py` → `backend/legacy/backend_v1.py` (referans için saklandı).

**Davranış:**
- `POST /api/alert`: Normal → 200 `ignored`; saldırı → 202 `accepted`. Rapor arka planda tek worker ile üretiliyor.
- RAG, kategori + `kategori` metadata filtresiyle sorgulanıyor. ChromaDB yoksa `tehditler.json` yedek olarak kullanılıyor.
- Endpointler: `GET /api/health`, `/api/alerts`, `/api/alerts/{id}`, `/api/stats`, `/api/model/metrics`, `WS /ws/events`.
- WebSocket olayları: `hello`, `alert.created`, `report.updated`, `stats.updated`, `ping`/`pong`.

**Test (Claude, Python 3.14, FastAPI 0.162, ChromaDB 1.5.9):** 30/30 uçtan uca test geçti.
- Ollama kapalıyken: raporlar `failed` oldu, simülatör ve worker durmadı, health `degraded` verdi.
- Sahte Ollama sunucusuyla: 6/6 rapor `ready`, CORS, filtreler, 404/422 doğrulamaları geçti.
- **Gerçek Llama 3 ile test edilmedi** (bu bilgisayarda Ollama kurulu değil).
- Kuyruk dolma (`skipped`) yolu test edilmedi.

### 2026-11-13 — Adım 4.1 ve 4.2: Port SOC arayüzü (örnek veri)

**Onaylanan tasarım (4.1):** 6 sayfa (Genel Bakış, Olaylar, Liman Varlıkları, Tehdit İstihbaratı, Model Performansı, Sistem Durumu). Alarm detayı sağdan açılan panel olarak, `?alarm=<id>` ile paylaşılabilir. Renkler yalnızca önem seviyesi için kullanılıyor. Harita çevrimdışı çalışıyor, React Router eklendi.

**Teknoloji:** React 19, Vite 8, Tailwind 4, React Router 7, Recharts 3, Framer Motion, Lucide, d3-geo + topojson-client + world-atlas (çevrimdışı dünya haritası). Axios Adım 4.3'te eklenecek.

**Yapı:** `frontend/src/` altında `app/`, `pages/`, `components/` (layout, alerts, report, charts, port, intel, ui), `services/` (dataSource + mock), `store/`, `hooks/`, `config/`, `utils/`, `data/`.

**Veri ayrımı:**
- **Örnek veri:** `services/mock/mockBackend.js` dosyası backend v2 şemasını ve WebSocket olaylarını birebir taklit ediyor. Bu modda üst barda ÖRNEK VERİ rozeti görünüyor, id'ler `mock-` ile başlıyor, raporlar "ÖRNEK RAPOR" başlığı taşıyor.
- **Gerçek veri:** Tehdit İstihbaratı sayfası (MCAD, 424 vaka) ve Model Performansı sayfası (`ml/models/metrics.json` kopyası). Bu sayfalarda "Gerçek veri" etiketi var.

**Güvenlik:** Llama raporu HTML olarak işlenmiyor (`ReportText.jsx`, dangerouslySetInnerHTML yok). Hatalar ErrorBoundary ile yakalanıyor.

**Palet:** Saldırı türleri için 4 renk dataviz doğrulayıcısından geçti (koyu yüzey #11161B, CVD ΔE 16, kontrast ≥ 3:1).

**Test (Claude, tarayıcı önizlemesi):**
- `vite build` başarılı.
- 6 sayfa 1440 px ve 375 px genişlikte açıldı. Detay paneli, filtreler, harita seçimi, bildirimler ve mobil menü çalışıyor. Konsolda hata yok.
- Uyarı: ana JS paketi 822 KB, Adım 5'te bölünecek.

**Backend'e eklenecekler (Adım 4.3):** Her alarma `asset` alanı (şu an frontend servis eşlemesiyle hesaplıyor) ve `GET /api/intel`.

### 2026-11-13 — Adım 4.3: Canlı backend entegrasyonu

**Backend:**
- `shared/port_assets.json`: Liman varlık envanterinin tek kaynağı (kurgusal). NSL-KDD'deki 70 servisin tamamı eşlendi, çakışma yok.
- `aegis_api/assets.py` (yeni). `store.py` her alarma ve özete `asset` alanını ekliyor. `config.py`'ye `PORT_ASSETS_PATH` eklendi.
- `/api/intel` eklenmedi; MCAD verisi frontend'e gömülü.

**Frontend:**
- `services/api.js` (Axios, 8 sn zaman aşımı, anlaşılır hata mesajları).
- `services/socket.js` (üstel geri çekilme 1–30 sn, 45 sn heartbeat kontrolü, çevrimiçi olunca anında yeniden deneme, 3 denemeden sonra "offline").
- `dataSource.js`: `live` varsayılan. Mock yalnızca `dev:mock` modunda yükleniyor.
- Store: Yeniden bağlanınca ve ilk görüntü alınamadıysa anlık görüntü yeniden alınıyor. Rapor durumu ileri olan kayıt korunuyor. Backend yeniden başladıysa (`started_at` değişti) eski alarmlar temizleniyor.
- `ConnectionNotice.jsx`: Kopuk/yeniden bağlanıyor bandı; son veriler ekranda kalıyor.
- Komutlar: `npm run dev` (canlı), `npm run dev:mock` (örnek veri). Ayarlar `.env` ve `.env.mock` dosyalarında.

**Test (Claude; backend v2 + gerçek simülatör + test amaçlı sahte Ollama):**
- 60 ve 400 kayıtlık simülasyonlarda alarmlar, istatistikler, kritik bant, bildirimler ve rapor durumları panelde canlı aktı.
- Detay paneli gerçek veriyle çalıştı; `asset` alanı backend'den geldi.
- Açılışta backend kapalıyken "Bağlanıyor → Bağlantı yok" geçişi, uyarı bandı ve yeniden dene butonu çalıştı; backend açılınca panel kendiliğinden bağlandı ve veriyi yükledi.
- Oturum ortasında kopma: "Yeniden bağlanıyor" bandı çıktı, veriler korundu; backend dönünce yeniden bağlandı ve sıfırlanan depoyla senkronize oldu.
- Canlı ve mock build'leri başarılı.
- **Test edilmeyenler:** Gerçek Llama 3 (bu makinede Ollama yok) ve 45 sn heartbeat zaman aşımı yolu.
- **Bilinen davranış:** `simulator.py`, backend kapanınca ilk hatada duruyor (`break`).

### 2026-11-13 — Adım 5: Son kontrol ve iyileştirmeler (13 bulgunun tamamı)

| # | Bulgu | Yapılan |
|---|---|---|
| 1 | README yok | Kök dizine `README.md` (kurulum, 3 terminal, mock mod, yapılandırma, sınırlamalar, ekip) ve `ml/data/README.md` eklendi |
| 2 | Olaylar yalnızca son 500 alarmda arıyordu | `useAlertQuery`: filtre ve sayfalama `GET /api/alerts` üzerinden; yeni alarmda en fazla 2 sn'de bir yenileniyor. Backend'e `asset` filtresi eklendi |
| 3 | Simülatör ilk hatada duruyordu | `send_with_retry`: 1/2/4/8 sn aralıkla yeniden deniyor; 4xx yeniden denenmiyor |
| 4 | 886 KB tek paket | Kütüphaneler react/charts/motion/vendor/map paketlerine bölündü; uygulama kodu 51 KB; harita verisi yalnızca İstihbarat sayfasında yükleniyor |
| 5 | Her olayda tüm bileşenler yeniden çiziliyordu | Store `useSyncExternalStore` + seçicilere geçirildi (`useAegisSelector`) |
| 6 | Detay paneli hata sınırı dışındaydı | Panel içeriği ErrorBoundary ile sarıldı |
| 7 | Panelde odak dışarı kaçıyordu | Odak tuzağı, Esc ile kapatma, kapanınca odağın geri dönmesi |
| 8 | Prompt enjeksiyonu | Prompt'a giren servis/protokol/bayrak **izin listesinden**; bayt alanları sayıya indirgeniyor. Şemaya sınırlar eklendi (en fazla 64 alan, düz değerler, metin ≤ 64 karakter, olasılık anahtarları) |
| 9 | Zaman çizelgesi sonda sıfıra düşüyordu | Dolmamış son dakika gösterilmiyor |
| 10 | Bildirim zamanlayıcıları her olayda kuruluyordu | Yalnızca bildirim listesi değişince kuruluyor; önem seviyesi bildirimde saklanıyor |
| 11 | Gizli sekmede sağlık yoklaması | Sekme gizliyken duruyor, görünür olunca hemen yenileniyor |
| 12 | Eski dosyalar | `aegis-main/aegis-main` → `legacy/v1_orijinal/` (silinmedi), `backend_v1.py` da oraya taşındı |
| 13 | Test edilmemiş yollar | Kuyruk dolma ve heartbeat testleri yazıldı ve geçti |

**Test (Claude):**
- Backend uçtan uca: 30/30.
- Backend ek testleri: 15/15 (kuyruk dolma → `skipped`, `asset` alanı ve filtresi, girdi sınırları, prompt izin listesi).
- WebSocket heartbeat: sessiz sunucuda bağlantı ölü sayılıp 3 kez yeniden kuruldu.
- Simülatör yeniden denemesi: kapalı portta 4 deneme, sonra anlaşılır bir mesajla duruyor.
- Tarayıcıda: sunucu tarafı filtreleme, canlı liste yenilemesi (yeni alarm 3 sn içinde göründü), odak tuzağı (30 Tab'da 0 kaçış).
- Canlı ve mock build'leri başarılı; 500 KB uyarısı yok.
- Geliştirme sırasında görülen "hook sırası" hatası HMR kaynaklıydı; tam yenilemeden sonra tekrarlanmadı.
- **Test edilmeyen:** Gerçek Llama 3 (bu makinede Ollama yok).

**Onaylanan sonraki sıra (2026-11-18, acele yok):**
1. Ollama + gerçek Llama 3 testi
2. Mimari ve kod rehberi (savunma hazırlığı)
3. Liman RAG bilgi tabanı (MCAD + IMO/BIMCO/IACS özetleri)
4. 3D liman sahnesi: React Three Fiber + Drei, mevcut panele yükseltme olarak; 2D harita yedek görünüm. Halide bileşeni doğrudan kullanılmayacak, yalnızca giriş animasyonu ve paralaks fikirleri alınacak. TypeScript/shadcn geçişi yapılmayacak.
5. Değerlendirme (rapor kalitesi rubriği), tez metni, sunum

### 2026-11-18 — Gerçek Llama 3 testi (sıra #1)

- Ollama 0.40.16 winget ile kuruldu (kaynak: github.com/ollama/ollama, MIT). `llama3:latest` (4,66 GB) indirildi.
- Donanım: NVIDIA RTX 4060 Laptop GPU (8 GB); model %100 GPU'da çalışıyor.
- Hız: Model bellekteyken ~50 token/sn, bir rapor ~5–7 sn. İlk (soğuk) yükleme ~2 dk; Ollama modeli 5 dk boşta kalınca bellekten çıkarıyor.
- Uçtan uca: Simülatör → backend → ChromaDB → Llama 3 → panel. Raporlar `ready` durumuna geçti ve panelde biçimli gösterildi; `/api/health` genel durumu `ok`.
- **Kalite gözlemi:** Örnek bir DoS raporunda RAG'den gelen 3 çözüm adımı doğru kullanıldı. Ancak "Yüksek" önem seviyesine rağmen "sistemin güvenliği tehlikeye düşmüyor" gibi çelişkili bir sonuç cümlesi vardı. Bu, rapor kalitesi değerlendirmesinde (sıra #5) ölçülmesi gereken bir örnek.
- **Notlar:** Simülatörün ilk açılışı bu makinede ~4 dk sürüyor (büyük olasılıkla Windows Defender taraması). Backend geçici test ortamında (scratchpad venv) çalıştırıldı; kalıcı kurulum için `pip install -r requirements.txt` gerekli.

### 2026-11-22 — Yeni yön: çok ajanlı mimari ve Edge-IIoTset (G1 tamamlandı)

**Karar (hoca + ekip):** Saldırı ailesine göre uzman ajanlar, onları yönlendiren bir orkestratör, somut aksiyon önerileri (analist onayı + simüle güvenlik duvarı) ve fine-tuning. Model adı ("Ollama 4.0") önemsiz; yerel 8B model kullanılacak.

**Veri seti:** NSL-KDD yerine Edge-IIoTset (14 saldırı türü, 5 aile, IP/port/zaman içeriyor). NSL-KDD karşılaştırma için temel çizgi olarak kalıyor. Veri `ml/data/edge_iiotset/` altında; ham PCAP ve sensör dosyaları çıkarılmadı.

**Onaylanan 5 karar:** Canlı sistem yalnızca Edge-IIoTset · sıkı alan politikası · zamana göre bölme · aile bazlı önem (kötü amaçlı yazılım/MITM kritik, enjeksiyon/DDoS yüksek, keşif orta) · geçici olay gruplama (60 sn).

**G1 sonucu:** Ana model E5 (sıkı alanlar + içerik + bağlantı durumu + pencere): 15 sınıfta %86,6 doğruluk, Macro F1 0,868. Sızıntılı alanlarla eğitilen modeli (E2: %85,3, F1 0,825) sızıntısız geçiyor. Açık sorun: normal trafikte %32 yanlış alarm. Ayrıntı: `docs/G1_EDGE_MODEL_RAPORU.md`.

**Düzeltildi (2026-11-23):** README, proje dokümanı, ilerleme özeti PDF'i ve paneldeki Model Performansı metninde R2L açıklaması düzeltildi (asıl sebep örnek azlığı ve dağılım farkı). Not: `Haftalik_Gelisme_Raporu_1.docx`'teki eski cümleye dokunulmadı.

### 2026-11-22 — G1.5 ve bağımsız dış doğrulama

- Teşhis: yanlış alarmların kaynağı veri setindeki etiket gürültüsü (saldırı oturumlarındaki içeriksiz kontrol paketleri de saldırı etiketli). DDoS_UDP normalden ayırt edilemiyor (kaymış sütun izi).
- `ml/edge/train.py` sürüm 3.1: %70/%10/%20 bölme, Normal ağırlığı düzeltmesi, doğrulamada eşik, bağlantı düzeyinde ölçüm, yeniden etiketleme deneyi (E6).
- `ml/edge/external_validation.py`: 2,06 milyon bağımsız satırda E5 %8,5 yanlış alarm / %96,6 tespit / %90,2 aile doğruluğu; E6 %18,1 yanlış alarm. Önceden belirlenen kurala göre **E5 seçildi** (doğrulamanın seçimiyle aynı).
- Rapor: `docs/G1_EDGE_MODEL_RAPORU.md`, `docs/AEGIS_Calisma_Raporu_22Kasim.pdf`.
- **Sıradaki:** G2 (simülatör).

### 2026-11-23 — G2: Karışık trafik simülatörü ve model sürüm 3.2

- **Senaryo ve simülatör:**
  - `ml/edge/scenario.py`, bağımsız DNN dosyasından karışık bir senaryo üretiyor: 39.877 paket, 14 türden 56 atak, normal trafik.
  - `ml/edge/simulator.py`'nin iki modu var: `--dry-run` (ölçüm ve olay kuralı denemesi) ve canlı mod (backend'e gönderim; backend yeni biçimi G3'te öğrenecek).
  - `ml/edge/predict.py`: `EdgePredictor`.
- **Bulgu:** Karışık trafikte E5'in yanlış alarmı %36. Saldırılar hedefin pencere sayaçlarını kirletiyor ve model bunu eğitimde hiç görmemişti. Kanıta dayalı olay kuralı tek başına çözmedi.
- **Düzeltme:**
  - `ml/edge/mixing.py` eklendi.
  - `ml/edge/train.py` sürüm 3.2'ye geçti: E7 `stateful_mixed` deneyi eklendi, tüm deneyler karışık doğrulama ve testte de raporlanıyor, aday modeller `ml/models/edge/candidates/` altına kaydediliyor.
  - Önceden belirlenen kurala göre **E7 seçildi** (eşik t=0,25).
- **Sonuçlar:**
  - Senaryoda yanlış alarm %36,1'den %9,8'e, dış doğrulamada %8,5'ten %3,2'ye indi.
  - Tespit senaryoda %98,1'den %90,8'e düştü; bu ölçüt sağlanmadı.
  - Ayrıntılar: `docs/G1_EDGE_MODEL_RAPORU.md` bölüm 7.
- **Değişen dosyalar:**
  - `external_validation.py` artık modelleri yeniden eğitmiyor, kaydedilen adayları yüklüyor.
  - `scenario.py`, `interleave` fonksiyonunu `mixing.py`'den alıyor.
  - Eski model `legacy/edge_v3.1_ayri_kayit_egitimi/` klasörüne yedeklendi.
- **Açık konu:** Olay kuralı hâlâ saatte yaklaşık 278 yanlış olay açıyor. Olay gruplama ve olay açma kuralı G3'te ele alınacak.

### 2026-11-23 / 25 — G3.1 ve G3.2: Edge paket biçimi ve olay motoru

- **Kararlar:**
  - Backend yalnızca Edge-IIoTset ile çalışacak; NSL-KDD akışı `legacy/v2_nslkdd/` klasörüne taşındı.
  - Canlı panel G4'e kadar yeni backend'le çalışmayacak; örnek veri modu (`npm run dev:mock`) çalışmaya devam ediyor.
- **Backend 3.0.0-dev:**
  - Yeni paket şeması (`schemas.EdgePacket`) ve trafik sayaçları (`store.TrafficStats`) eklendi.
  - Eski `/api/alerts` uçları ve paket başına Llama raporu kaldırıldı.
  - `worker.py`, `severity.py`, `assets.py` ve `llm.py`'deki prompt kodu henüz eski hâlinde; G3.3–G3.6'da yenilenecek.
- **Olay motoru:**
  - `ml/edge/incidents.py`: hedefe göre gruplama, ısınma süresi, olayların kapanması.
  - `ml/edge/incident_eval.py`: kural ayrı bir ayar senaryosunda seçildi.
  - Sonuç (değerlendirme senaryosu): yanlış olay saatte yaklaşık 278'den 10,8'e indi; 39 atağın 24'ü doğru aileyle yakalandı. Önceden belirlenen "saatte ≤ 6 yanlış olay" hedefi değerlendirmede tutmadı (ayarda 5,4).
- **Ortam:** Kalıcı `.venv` kuruldu, `grpcio==1.85.1` sabitlendi. Windows Akıllı Uygulama Denetimi kullanıcı tarafından kapatıldı.
- **Testler:** `backend/tests/` altında 2 dosya; tümü geçiyor.
- **Ayrıntılar:** `docs/G3_BACKEND_RAPORU.md`.

### 2026-11-25 — G3.3: Varlık eşlemesi ve olay motoru düzeltmesi

- **Bulgu:** `192.168.0.170` test ortamının saldırgan makinesi, `.128` ise kurban. Olay motoru saldırganı da hedef sayıyordu; G3.2'nin ilk sonuçları bu hatayla ölçülmüştü.
- **Düzeltme:**
  - Hedef artık envanterdeki korunan taraf.
  - Olaylar (hedef, karşı taraf) çiftine göre gruplanıyor.
  - Kural yeniden ayar senaryosunda seçildi ve ayrı bir test senaryosunda (`scenario_holdout.csv`, tohum 99) ölçüldü.
  - SQL_injection'ın düşük çıkması incelenirken `scenario.py`'de bir hata bulundu: son 7 atak arada sakin trafik olmadan art arda geliyordu. Hata düzeltildi, üç senaryo aynı tohumlarla yeniden üretildi ve ölçüm tekrarlandı.
  - Kapalı test sonucu: saatte 3,75 yanlış olay, 39 atağın 37'si yakalandı, aile doğruluğu %94. Önceden belirlenen "saatte en fazla 6 yanlış olay" hedefi sağlandı. Seçilen kuralda ısınma yok. Trafiğin ortasında soğuk başlangıç genellikle 1 ek yanlış olay üretiyor.
- **Varlık eşlemesi:**
  - `shared/port_assets.json` dosyasına `edge_endpoints` kuralları ve yeni "Liman Ağ Altyapısı" varlığı eklendi.
  - `.128:80` PCS'ye, `.128`'in diğer portları ve `.101` OT'ye eşlendi. `.170` bilerek eşlenmedi.
  - `backend/aegis_api/assets.py` yeniden yazıldı.
- **Testler:** `backend/tests/` altında 3 dosya; tümü geçiyor.

### 2026-11-25 — G3.4: Olay önem seviyesi

- `backend/aegis_api/severity.py` yeniden yazıldı. Önem, aile temel seviyesi ile varlık kritikliği ve düşük güven düzeltmesinden hesaplanıyor; her sonuçla birlikte Türkçe gerekçe dönüyor.
- Kapalı test senaryosunda 64 olayın dağılımı: 21 kritik, 32 yüksek, 10 orta, 1 düşük.
- Test: `backend/tests/test_severity.py`.

### 2026-11-25 — G3.5: Bilgi tabanı (5 aile + 14 tür)

- `backend/tehditler.json` sürüm 3 yazıldı: 19 belge (5 aile, 14 tür) ve 8 aksiyon kodu. ChromaDB'de yeni koleksiyon `aegis_bilgi_v3`.
- `backend/aegis_api/rag.py` yeniden yazıldı: aile ve tür filtresiyle getiriyor; ChromaDB yoksa JSON yedeğine düşüyor; önerilen aksiyon kodlarını da döndürüyor.
- Test: `backend/tests/test_rag.py`.

### 2026-11-27 — G3.6: Olay başına Llama 3 raporu

- Yeni `incident_view.py` olay kaydını oluşturuyor; `llm.py` (prompt ve çözümleme) ile `worker.py` (olay başına rapor) yeniden yazıldı; `store.py`'ye `IncidentStore` eklendi.
- Prompt'ta yalnızca izinli değerler var. Model aksiyon kodlarını yalnızca bilgi tabanının önerdiği listeden seçebiliyor; aksiyonlar uygulanmıyor (aşama B).
- Gerçek Llama 3 denemesi: 5 aile için 5/5 rapor istenen biçimde geldi, model yüklendikten sonra her biri 4–6 sn sürdü. Gözlenen kalite sorunları raporda.
- Test: `backend/tests/test_llm.py`.

### 2026-11-27 — G3.7: Olay uçları ve canlı uçtan uca deneme

- Olay motoru backend'e bağlandı. Yeni uçlar: `/api/incidents` ve `/api/incidents/{id}`. Yeni WebSocket olayları: `incident.*` ve `report.updated`.
- `predict.py` geçersiz IP ve port değerlerini temizliyor (kayık satırlar). Değerlendirme sonuçları değişmedi.
- Uçtan uca test: backend'in açtığı olaylar kuru çalıştırmayla aynı.
- Canlı deneme: 6.000 paket, 20 paket/sn, gerçek Llama 3. 9 olay açıldı, 0 yanlış olay, 6/6 atak yakalandı, 9/9 rapor hazır.
- Test: `backend/tests/test_api_incidents.py`.

### 2026-11-27 — G4: Panel yeni backend'e geçirildi

- Panel artık paket başına alarm yerine olay gösteriyor: aile, saldırgan → varlık, önem ve gerekçe, Llama raporu, uygulanmamış aksiyon önerileri. Tüm sayfalar güncellendi; Tehdit İstihbaratı değişmedi.
- Örnek veri modu artık kayıtlı gerçek bir oturumu yeniden oynatıyor (`frontend/src/services/mock/session.json`, kaydedici `backend/tools/record_session.py`). Eski yapay üretici `legacy/v2_nslkdd/frontend/` klasöründe.
- Doğrulama: tarayıcıda iki modda da test edildi. Canlı modda yeni olaylar WebSocket üzerinden kendiliğinden geldi; konsolda hata yok, üretim derlemeleri başarılı.
- `.claude/launch.json` dosyasına `aegis-frontend-mock` (port 5174) eklendi.
- Ayrıntılar: `docs/G4_PANEL_RAPORU.md`.

### 2026-11-27 — G5: Test ve dokümantasyon (G5.1–G5.6)

- `.gitignore` güncellendi: büyük veri, senaryolar, önbellekler ve model dosyaları. `requirements.txt` dosyasına test ve araç bağımlılıkları eklendi.
- `backend/tests/run_all.py`: tüm testler tek komutla çalışıyor; 7/7 geçti (gerçek Llama dahil).
- README yeniden yazıldı; kurulum ve çalıştırma komutları yazıldığı gibi denendi. Eski README `legacy/v2_nslkdd/README_v2.md` olarak saklandı.
- Bu belgenin bölüm 2–9'u yeni sisteme göre güncellendi.
- `docs/KOD_REHBERI.md` yeni sisteme göre baştan yazıldı (7 bölüm). Eski Bölüm 1 `legacy/v2_nslkdd/docs/` klasöründe.
- G5.7: Özet PDF `docs/AEGIS_G1_G5_Ozet_27Kasim.pdf` (3 sayfa). HTML kaynağı: `docs/pdf_kaynak/AEGIS_G1_G5_Ozet.html` (Edge headless ile basıldı). G5 tamamlandı.

### 2026-12-02 — Belge düzeltmeleri

- Kapalı test senaryosu için yazılan "hiç kullanılmamış" ve "bir kez ölçüldü" ifadeleri yanlıştı; README, kod rehberi, G3 raporu, `incident_eval.py` açıklaması ve özet PDF'te düzeltildi. Ayrıntı: `docs/G3_BACKEND_RAPORU.md`.
- "Saatte 278 → 3,75" karşılaştırması kaldırıldı: senaryo, gruplama ve "yanlış olay" tanımı farklıydı. Aynı nedenle 2026-11-23/25 kaydındaki "278'den 10,8'e indi" ifadesi de doğrudan karşılaştırma olarak okunmamalı.
- Kod rehberindeki soru sayısı 31 (PDF'te 27 yazıyordu).
- README'de PowerShell için `npm` yerine `npm.cmd`.
- "Bağımsız dış doğrulama" ifadesi "ayrık veride doğrulama (aynı test ortamı)" olarak düzeltildi: `DNN-EdgeIIoT-dataset.csv` eğitimle aynı test ortamından gelir. README, G1 raporu, kod rehberi, özet PDF, panelin Model Performansı sayfası ve iki kod açıklamasında. Eski günlük kayıtları değiştirilmedi.

### 2026-12-04 — Olay motoru: ön kayıtlı son test

- `scenario.py --exclude-from`: önceki senaryolarla hiç ortak satırı olmayan senaryo üretimi. `scenario_final.csv` (tohum 20261204), ortak satır 0.
- Kural, ölçüt ve senaryo özeti ölçümden önce `incident_final_preregistration.json` dosyasına yazılıp commit edildi; `incident_eval.py --final` ile tek ölçüm yapıldı.
- Sonuç: saatte 3,71 yanlış olay, 40 atağın 38'i, aile doğruluğu %92. Ön kayıtlı ölçüt (≤ 6/saat) sağlandı. Sınırı: aynı test ortamı. Ayrıntı: `docs/G3_BACKEND_RAPORU.md`.
