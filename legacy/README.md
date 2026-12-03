# legacy/ — Eski sürüm (referans)

Bu klasör projenin **ilk (v1) sürümünü** değiştirilmeden saklar. Çalışan sistem bu dosyaları KULLANMAZ.

- `v1_orijinal/` — `aegis-main.zip` içinden çıkan ilk kod: ikili (Normal/Anomali) model, v1 simülatör ve tahmin kodu, eğitim notebook'u.
- `v1_orijinal/backend_v1.py` — Senkron çalışan ilk FastAPI backend'i.
- `edge_v3.1_ayri_kayit_egitimi/` — Edge-IIoTset modeli v3.1 (yalnızca ayrı kayıtlarla eğitilmiş) ve raporları; karışık trafik eğitimi (v3.2) öncesi yedek.

- `v2_nslkdd/` — NSL-KDD tabanlı 5 kategorili (DoS/Probe/R2L/U2R) sistem: eğitim (`ml/main.py`), tahmin, simülatör, eşleme, model dosyası, veri seti ve notebook; eski bilgi tabanı (`backend/tehditler.json` kopyası). 2026-11-23'te Edge-IIoTset'e geçişle (G3) devreden çıktı.

Güncel kod: `ml/`, `backend/aegis_api/`, `frontend/`. Bu klasör artık gerekmiyorsa silinebilir.
