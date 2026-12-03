# AEGIS · Port SOC

**Yapay Zekâ Destekli Siber Güvenlik İhlal Tespit ve Olay Müdahale Sistemi**: limanlar için ara katman.

AEGIS, endüstriyel IoT ağ trafiğini paket paket inceler. XGBoost modeli her paketi 14 saldırı türünden birine ya da Normal sınıfına ayırır (Edge-IIoTset; 5 saldırı ailesi). Olay motoru, aynı saldırgandan aynı varlığa gelen saldırı paketlerini **olaylara** dönüştürür. Her olaya kurgusal bir liman varlığı ve önem seviyesi atanır. Bilgi tabanından (ChromaDB, RAG) gelen müdahale adımlarıyla yerel **Llama 3** modeline Türkçe bir rapor yazdırılır; rapor somut aksiyon önerileri de içerir. Bütün akış React tabanlı bir SOC panelinde canlı izlenir. Sistem tamamen yerelde çalışır; ağ verisi hiçbir dış servise gönderilmez.

```
simulator.py ──paket + model tahmini──▶ FastAPI ──▶ olay motoru ──▶ olay (varlık + önem)
(ml/edge, XGBoost 3.2)   POST /api/alert   │                           │ olay açılınca
                                           │                           ▼
                                           │          ChromaDB (RAG) ──▶ Ollama / Llama 3 raporu
                                           └──WebSocket + REST──▶ React SOC paneli (localhost:5173)
```

## Klasör yapısı

```
aegis-main/
├── ml/edge/                Makine öğrenmesi (Edge-IIoTset)
│   ├── edge_mapping.py       14 tür → 5 aile, alan politikası (tek kaynak)
│   ├── features.py           Durum takipli özellikler (bağlantı + pencere) ve kanıt etiketleri
│   ├── mixing.py             Karışık trafik dizileri (eğitim)
│   ├── train.py              XGBoost eğitimi ve deneyler (E1–E7) → ml/models/edge/
│   ├── external_validation.py Ayrık veride doğrulama (2 milyon satır)
│   ├── predict.py            Paket paket tahmin (EdgePredictor)
│   ├── scenario.py           Karışık trafik senaryosu üretici
│   ├── incidents.py          Olay motoru (backend ve ölçüm aynı kodu kullanır)
│   ├── incident_eval.py      Olay kuralının ayarı ve kapalı testi
│   └── simulator.py          Senaryoyu backend'e canlı gönderir / kuru çalıştırma
├── ml/data/edge_iiotset/   Veri seti ve senaryolar (depoda yok, bkz. "Veri seti")
├── ml/models/edge/         Model (.pkl, depoda yok) ve sonuç JSON'ları
├── backend/
│   ├── aegis_api/            FastAPI v3: şema, olay kaydı, varlık, önem, RAG, LLM, worker
│   ├── tehditler.json        Bilgi tabanı: 5 aile + 14 tür, aksiyon kodları
│   ├── veritabani_kur.py     ChromaDB'yi tehditler.json'dan kurar
│   ├── tools/record_session.py  Panelin örnek veri modu için oturum kaydedici
│   └── tests/                Testler (run_all.py)
├── frontend/               React + Vite + Tailwind SOC paneli
├── shared/port_assets.json Kurgusal "Örnek Liman" varlıkları ve test ortamı adres eşlemesi
├── docs/                   Proje dokümanı, G1–G4 raporları, kod rehberi
├── legacy/                 Eski sürümler (v1 ve NSL-KDD tabanlı v2), referans için
└── requirements.txt
```

## Gereksinimler

- **Python 3.12+** (3.14 ile test edildi)
- **Node.js 20+** (24 ile test edildi)
- **Ollama** ve `llama3` modeli (8B; RTX 4060 ile ~50 token/sn, rapor başına 4–10 sn)
- **Windows notu:** Akıllı Uygulama Denetimi bazı Python paketlerinin DLL'lerini engelleyebilir (`grpcio`, `pydantic_core`). `grpcio` bu yüzden `requirements.txt` içinde 1.85.1 sürümüne sabitlendi.

## Veri seti

Edge-IIoTset (Ferrag ve ark., 2022; DOI: 10.36227/techrxiv.18857336.v1). Kaggle'dan iki dosya indirilip `ml/data/edge_iiotset/` klasörüne konur:

- `ML-EdgeIIoT-dataset.csv`: eğitim (157.800 satır)
- `DNN-EdgeIIoT-dataset.csv`: ayrık veride doğrulama ve senaryolar (2,2 milyon satır)

İndirme komutu ve dosya açıklamaları için: `ml/data/edge_iiotset/Readme.txt`.

## Kurulum (bir kez)

Proje kökünde:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull llama3
.venv\Scripts\python.exe backend\veritabani_kur.py
npm.cmd --prefix frontend install
```

Senaryoları üretin. Değerlendirme senaryosu, olay kuralı ayar senaryosu ve kapalı test senaryosu; her biri yaklaşık 1 dk sürer:

```powershell
cd ml\edge
..\..\.venv\Scripts\python.exe scenario.py
..\..\.venv\Scripts\python.exe scenario.py --seed 7 --out ..\data\edge_iiotset\scenario_tune.csv
..\..\.venv\Scripts\python.exe scenario.py --seed 99 --out ..\data\edge_iiotset\scenario_holdout.csv
```

Model dosyası (`ml/models/edge/aegis_edge_xgb.pkl`) yoksa modeli eğitin (~15 dk). Ardından olay kuralını seçin (~5 dk). Olay kuralı `ml/models/edge/incident_rule.json` dosyasında depoda bulunur; bu adım yalnızca kuralı yeniden seçmek ve test önbelleklerini üretmek için gerekir.

```powershell
..\..\.venv\Scripts\python.exe train.py
..\..\.venv\Scripts\python.exe incident_eval.py
```

## Çalıştırma (3 terminal)

| Terminal | Klasör | Komut |
|---|---|---|
| 1. Backend | `backend/` | `..\.venv\Scripts\python.exe -m uvicorn aegis_api.main:app --port 8000` |
| 2. Panel | `frontend/` | `npm.cmd run dev` → http://localhost:5173 |
| 3. Simülatör | `ml/edge/` | `..\..\.venv\Scripts\python.exe simulator.py --rate 20` |

- `--rate 20` senaryonun kendi hızıdır. Olay kuralı bu zaman ölçeğinde seçildi.
- `--limit 2400` ile 2 dakikalık kısa bir deneme yapılabilir.
- **PowerShell notu:** Betik çalıştırma kapalıysa `npm` hata verir; bu yüzden komutlarda `npm.cmd` yazıyor.
- **Backend'siz gösterim** (`frontend/` klasöründen): `npm.cmd run dev:mock`. Panel, gerçek sistemden kaydedilmiş bir oturumu (16 olay, gerçek Llama raporları) yeniden oynatır.
- **Kuru çalıştırma** (backend'e göndermeden ölçüm): `simulator.py --dry-run`.

## Testler

```powershell
.venv\Scripts\python.exe backend\tests\run_all.py          # 7 test dosyası, Ollama gerekmez
.venv\Scripts\python.exe backend\tests\run_all.py --llm    # + gerçek Llama 3 denemesi
```

## Sonuçlar (özet)

| Ölçüm | Sonuç | Kaynak |
|---|---|---|
| Model, ayrı kayıtlar testi | Macro F1 0,829 · yanlış alarm %8,9 · aile doğruluğu %87 | `docs/G1_EDGE_MODEL_RAPORU.md` §7 |
| Model, karışık trafik testi | Macro F1 0,786 · yanlış alarm %10,1 | aynı |
| Ayrık veride doğrulama (2,06 M satır, aynı test ortamı) | yanlış alarm %3,2 · tespit %96,2 · aile doğruluğu %93,9 | aynı |
| Olay motoru, ön kayıtlı son test ² | saatte 3,71 yanlış olay (32 dk'da 2) · 40 atağın 38'i · olayların aile doğruluğu %92 · medyan gecikme 35,5 paket |
| Olay motoru, ayrı test senaryosu ¹ | saatte 3,75 yanlış olay · 39 atağın 37'si · aile doğruluğu %94 | `docs/G3_BACKEND_RAPORU.md` |
| Llama 3 raporları (canlı) | 16/16 rapor istenen biçimde · rapor başına 4–10 sn | `docs/G3_BACKEND_RAPORU.md`, `docs/G4_PANEL_RAPORU.md` |

¹ Kural bu senaryoda seçilmedi, ama senaryo hiç görülmemiş de değil. Senaryo ilk kez ölçüldüğünde (33/39 atak) SQL sonuçları incelendi ve senaryo üreticisinde hata bulundu. Üretici düzeltilip senaryo aynı tohumla yeniden üretildi ve yeniden ölçüldü (37/39). Tahmin modülündeki IP/port temizliğinden sonra ölçüm bir kez daha çalıştırıldı; sonuç aynı çıktı. Senaryo, tasarım sırasında görülen senaryoyla 3.127 (%8), ayar senaryosuyla 730 (%2) kaynak satırı paylaşıyor.

² Önceki senaryolarla hiç ortak satırı olmayan yeni bir senaryoda, kural ve ölçüt ölçümden önce kaydedilip commit edildikten sonra tek kez ölçüldü (`docs/G3_BACKEND_RAPORU.md`). Aynı test ortamından geliyor.

## Bilinen sınırlılıklar

- **Trafik simüle ediliyor.** Paketler Edge-IIoTset test ortamından gelir. Liman ve varlıkları **kurgusaldır**; test ortamındaki adresler bu varlıklara eşlenmiştir.
- **Test ortamında tek saldırgan makine var** (192.168.0.170). Olay gruplama (saldırgan, varlık) çiftine dayanır; gerçek bir ağda sonuçlar farklı olabilir.
- **En zayıf türler:** Password ve DDoS_HTTP. DDoS_UDP paketlerinin çoğu normal paketlerle aynı özellikleri taşır.
- **Olaylar bellekte tutulur.** Backend yeniden başlayınca geçmiş silinir (panel bunu algılayıp kendini sıfırlar). Soğuk başlangıçta genellikle 1 ek yanlış olay görülür.
- **Rapor olay açılırken yazılır**, olay büyüdükçe yenilenmez.
- **Llama 3 öneri sunar, karar vermez.** Aksiyon önerileri uygulanmaz; analist onayı ve simüle güvenlik duvarı sonraki aşamada gelecek.
- **Kimlik doğrulama yok.** Backend yalnızca yerel makinede (127.0.0.1) çalışmak için tasarlandı; ağa açmayın.
- **Tehdit İstihbaratı** sayfası, kamuya açık MCAD (Maritime Cyber Attack Database) vakalarını gösterir. Bu veri gerçek vakalardır, örnek veri değildir.

## Ekip

| Öğrenci No | Ad Soyad | Sorumluluk |
|---|---|---|
| 230609021 | Mehmet Ali Salman | Backend, ChromaDB bilgi tabanı, Llama 3 entegrasyonu |
| 230609037 | Yusuf Demirci | Veri analizi, model eğitimi, simülatör |
