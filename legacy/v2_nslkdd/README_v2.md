# AEGIS · Port SOC

**Yapay Zeka Destekli Siber Güvenlik İhlal Tespit ve Olay Müdahale Sistemi**: limanlar için ara katman.

AEGIS ağ trafiğini XGBoost ile beş sınıfa ayırır (Normal, DoS, Probe, R2L, U2R). Tespit edilen her saldırı için bilgi tabanından (ChromaDB, RAG) ilgili çözüm adımlarını getirir ve yerel Llama 3 modeline Türkçe bir müdahale raporu yazdırır. Bütün akış React tabanlı bir SOC panelinde canlı izlenir. Sistem tamamen yerelde çalışır; ağ verisi hiçbir dış servise gönderilmez.

```
simulator.py ──POST /api/alert──▶ FastAPI (aegis_api) ──▶ ChromaDB (RAG) ──▶ Ollama / Llama 3
  (NSL-KDD + XGBoost)               │  Normal trafik sayılır,     arka plan rapor kuyruğu
                                    │  saldırı alarm olur
                                    └──WebSocket + REST──▶ React SOC paneli (localhost:5173)
```

## Klasör yapısı

```
aegis-main/
├── ml/                     Makine öğrenmesi
│   ├── attack_mapping.py     NSL-KDD etiketi → 5 kategori (tek kaynak)
│   ├── main.py               5 sınıflı XGBoost eğitimi → models/
│   ├── predict.py            Tek kayıt tahmini
│   ├── simulator.py          Test verisini canlı trafik gibi backend'e gönderir
│   ├── data/                 KDDTrain+.txt, KDDTest+.txt (repoda yok, bkz. data/README.md)
│   └── models/               aegis_xgb_multiclass.pkl, metrics.json
├── backend/
│   ├── aegis_api/            FastAPI v2 (async, WebSocket, REST)
│   ├── tehditler.json        RAG bilgi tabanı kaynağı
│   └── veritabani_kur.py     ChromaDB'yi tehditler.json'dan oluşturur
├── frontend/               React + Vite + Tailwind SOC paneli
├── shared/port_assets.json Kurgusal "Örnek Liman" varlık envanteri (backend + frontend)
├── docs/                   Proje dokümanı (AEGIS_PROJECT.md) ve haftalık raporlar
├── extras/                 Ana akışta kullanılmayan dosyalar (MCAD ham verisi vb.)
├── legacy/                 İlk sürümün (v1) değiştirilmemiş kopyası, referans için
└── requirements.txt
```

## Gereksinimler

- **Python 3.12+** (3.14 ile test edildi). `chromadb` kurulumunda sorun çıkarsa Python 3.12 ile bir sanal ortam kullanın.
- **Node.js 20+** (24 ile test edildi)
- **[Ollama](https://ollama.com)** ve `llama3` modeli

## Kurulum (bir kez)

```bash
python -m pip install -r requirements.txt
ollama pull llama3
python backend/veritabani_kur.py
cd frontend && npm install
```

NSL-KDD dosyalarını `ml/data/` klasörüne koyun. Model `ml/models/` içinde yoksa eğitin (yaklaşık 2 dakika sürer):

```bash
cd ml && python main.py
```

## Çalıştırma (3 terminal)

| # | Klasör | Komut |
|---|---|---|
| 1 | `backend/` | `python -m uvicorn aegis_api.main:app --port 8000` |
| 2 | `frontend/` | `npm run dev` → http://localhost:5173 |
| 3 | `ml/` | `python simulator.py --limit 100 --delay 1 --shuffle` |

Ollama arka planda çalışıyor olmalıdır. Simülatör parametreleri: `--limit` (0 = tüm test seti), `--delay` (saniye), `--start`, `--shuffle`, `--url`.

**Backend olmadan demo:** `cd frontend && npm run dev:mock`. Bu modda panel tarayıcıda üretilen **örnek veriyi** gösterir ve üst barda sarı **ÖRNEK VERİ** rozeti görünür.

API dokümantasyonu: http://127.0.0.1:8000/docs

## Gerçek veriyle test

1. Üç bileşeni yukarıdaki gibi başlatın.
2. Panelde üst bar **Canlı** göstermeli ve ÖRNEK VERİ rozeti görünmemelidir.
3. Simülatör çalıştıkça sayaçlar ve grafikler güncellenir. Kritik saldırıda kırmızı uyarı bandı çıkar.
4. Bir alarma tıklayın. Llama 3 raporu önce "Kuyrukta", sonra "Hazırlanıyor", ardından "Hazır" durumuna geçer.
5. **Sistem Durumu** sayfasında ChromaDB, Llama 3 ve kuyruk durumu görünür.
6. Backend'i kapatıp açın. Panel "Yeniden bağlanıyor" gösterir ve kendiliğinden yeniden bağlanır.

## Yapılandırma

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `AEGIS_LLM_MODEL` | `llama3` | Ollama model adı |
| `AEGIS_LLM_TIMEOUT` | `180` | Tek rapor için zaman aşımı (sn) |
| `AEGIS_MAX_ALERTS` | `1000` | Bellekte tutulan en fazla alarm |
| `AEGIS_QUEUE_SIZE` | `100` | Rapor kuyruğu kapasitesi (dolarsa rapor "atlandı" olur) |
| `AEGIS_CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | İzinli panel adresleri |
| `OLLAMA_HOST` | Ollama varsayılanı | Ollama sunucu adresi |
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000` | Panelin bağlandığı backend (`frontend/.env`) |

## Model performansı (KDDTest+)

5 sınıfta doğruluk **%78,6**, Macro F1 **0,56**, Normal/Saldırı ayrımında doğruluk **%80**. R2L ve U2R sınıflarının yakalanma oranı düşüktür (%12 ve %7), ama iki sınıfın nedeni farklıdır:

- **U2R:** Test örneklerinin %82'si eğitimde hiç bulunmayan türlerdendir (çoğu `httptunnel`) ve eğitimde toplam yalnızca 52 U2R örneği vardır.
- **R2L:** Test örneklerinin %80'i eğitimde görülen türlerdendir; ancak bu türler eğitimde çok az örnekle temsil edilir ve test örnekleri eğitimdekilerden farklı dağılır. Örneğin `guess_passwd` eğitimde 53, testte 1.231 kez geçer ve model bunların hiçbirini yakalayamaz.

Ayrıntılar panelde **Model Performansı** sayfasında.

## Bilinen sınırlamalar

- **Trafik simüle ediliyor.** Veriler gerçek bir ağdan değil, NSL-KDD veri setinden gelir. Liman ve varlıkları **kurgusaldır**.
- **Saldırı türünün doğruluğu**, panelde veri setinin gerçek etiketiyle karşılaştırılır. Gerçek bir ağda bu etiket bulunmaz.
- **Alarmlar bellekte tutulur.** Backend yeniden başlayınca geçmiş silinir (panel bunu algılayıp kendini sıfırlar).
- **Kimlik doğrulama yok.** Backend yalnızca yerel makinede (127.0.0.1) dinlemek için tasarlandı; ağa açmayın.
- **Llama 3 öneri sunar, karar vermez.** Raporlar analist tarafından değerlendirilmelidir.
- **Tehdit İstihbaratı** sayfası, kamuya açık MCAD (Maritime Cyber Attack Database) vakalarını gösterir. Bu veri gerçek vakalardır, örnek veri değildir.

## Ekip

| Öğrenci No | Ad Soyad | Sorumluluk |
|---|---|---|
| 230609021 | Mehmet Ali Salman | Backend, ChromaDB bilgi tabanı, Llama 3 entegrasyonu |
| 230609037 | Yusuf Demirci | Veri analizi, model eğitimi, simülatör |
