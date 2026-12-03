# G4 — Panel (Port SOC arayüzü): Çalışma Raporu

Tarih: 2026-11-27. Durum: G4 tamam. Sıradaki adım: G5 (test ve dokümantasyon).

## Amaç

Panel, eski NSL-KDD modeline göre yazılmıştı: paket başına bir alarm ve DoS/Probe/R2L/U2R kategorileri. Yeni backend (G3) ise **olay** sunuyor. Bir olay, aynı saldırgandan aynı varlığa gelen saldırı paketlerinin toplamıdır; aile, varlık, önem ve gerekçe, olay başına bir Llama 3 raporu ve aksiyon önerileri içerir. G4'te panel bu modele geçirildi. Görsel tasarım (tema, harita, grafikler) korundu.

## Değişenler

| Katman | Dosya | Değişiklik |
|---|---|---|
| Veri | `services/api.js` | `listIncidents`, `getIncident` (eski `/api/alerts` kaldırıldı) |
| Veri | `store/AegisProvider.jsx` | Store olayları tutuyor. Yeni WebSocket olayları işleniyor: `incident.created/updated/closed`, `report.updated`. Backend yeniden başlatılınca (`traffic.started_at` değişince) liste sıfırlanıyor. Bildirim yalnızca yeni kritik ve yüksek önemli olaylarda çıkıyor. |
| Tema | `config/theme.js` | 5 aile (renk, etiket, açıklama), 14 türün Türkçe adları, kanıt etiketleri, aksiyon kodları, olay durumu. Renk kuralı aynı: kırmızı, turuncu ve sarı yalnızca önem seviyesi için. |
| Varlık | `config/portAssets.js` | Olayın varlığı backend'den nesne olarak geliyor; test ortamı adres kuralları (`edge_endpoints`) dışa açıldı. |
| Bileşen | `alerts/AlertTable.jsx`, `AlertStream.jsx` | Satır = olay. Sütunlar: aile, saldırgan → varlık, paket, süre, güven, açık/kapalı durumu, rapor durumu. |
| Bileşen | `alerts/AlertDrawer.jsx` | Olay detayı: hedef varlık ve rolü, önem gerekçesi, tür dağılımı, kanıt etiketleri, son 20 paket (ham içerik yok). URL parametresi `?olay=<id>`. |
| Bileşen | `report/ReportPanel.jsx` | Rapor özet ve adımlar olarak gösteriliyor. Aksiyonlar **"Önerilen aksiyonlar · uygulanmadı"** etiketli çiplerle veriliyor. Biçim bozuksa uyarıyla ham metin gösteriliyor. Modelin ham yanıtı ve kullanılan bilgi tabanı belgeleri açılır kutuda. |
| Bileşen | `CriticalBanner.jsx`, `Toaster.jsx`, `ui/Badges.jsx` | Aile etiketi, olay durumu rozeti. |
| Sayfa | `Overview.jsx` | Sayaçlar: paket, saldırı tahmini, olay (açık), kritik olay, Llama raporları, canlı aile doğruluğu. Olay ailesi ve önem dağılımı. |
| Sayfa | `Events.jsx` | Filtreler: aile, önem, varlık, durum. Serbest arama ve zaman filtresi kaldırıldı, çünkü yeni backend bunları desteklemiyor. |
| Sayfa | `Assets.jsx`, `port/PortMap.jsx`, `AssetStrip.jsx` | Yeni "Ağ" varlığı haritada. Seçili varlıkta test ortamı adresleri görünüyor. Varlık durumu: açık olaylar ve son 15 dk. |
| Sayfa | `ModelPerformance.jsx` | Yeni model (3.2.0-edge): 15 tür precision/recall, karışık test, aile düzeyinde karışıklık matrisi, değerlendirme notu. |
| Sayfa | `SystemStatus.jsx` | Olay motoru kartı (kural, açık olay, korunan adresler), bilgi tabanı koleksiyonu. |

Tehdit İstihbaratı sayfası kendi gerçek verisini (MCAD) kullandığı için değişmedi.

## Örnek veri modu: kayıtlı gerçek oturum

- **Kaydedici** (`backend/tools/record_session.py`): Backend çalışırken WebSocket olaylarını zamanlarıyla kaydediyor. Oturum bitince her olayın son tam kaydını, istatistikleri, sağlık bilgisini ve model metriklerini ekliyor. İstatistik olayları dosya boyutu için 5 saniyede bir tutuluyor.
- **Kayıt (2026-11-27):** Kapalı test senaryosunun ilk ~10.400 paketi gerçek backend ve yerel Llama 3 üzerinden geçirildi (~11 dk).
  - Sonuç: 16 olay (6 DDoS, 4 keşif, 4 kötü amaçlı yazılım, 1 MITM, 1 enjeksiyon).
  - 16 raporun 16'sı hazır ve istenen biçimde.
  - Dosya: `frontend/src/services/mock/session.json` (0,9 MB; derlemede yalnızca örnek veri modunda yükleniyor, gzip ile ~59 KB).
- **Oynatıcı** (`services/mock/mockBackend.js`):
  - Kayıttaki zamanları "şimdi"ye kaydırıp olayları kaydedildiği hızla yeniden oynatıyor.
  - Sayfa yenilenince kaldığı yerden devam ediyor (başlangıç anı sekmede saklanıyor).
  - Oturum bitince baştan başlıyor; panel bunu backend yeniden başlaması gibi görüp sıfırlanıyor.
  - Henüz oynatılmamış bir raporu erken göstermiyor.
- **Eski yapay üretici** ve eski model metrikleri `legacy/v2_nslkdd/frontend/` klasörüne taşındı.

## Doğrulama (tarayıcıda, 2026-11-27)

- **Örnek veri modu** (`npm run dev:mock`, `localhost:5174`):
  - Bütün sayfalar hatasız açılıyor.
  - Olaylar akışa düşüyor. Detay panelinde Llama raporu ve aksiyon çipleri görünüyor.
  - Sayfa yenilenince oynatma devam ediyor.
  - Konsolda hata yok.
- **Canlı mod** (`npm run dev`, `localhost:5173`, gerçek backend):
  - Backend'deki 18 olay listelendi.
  - Simülatör 2 dakika çalıştırılınca 4 yeni olay **WebSocket üzerinden kendiliğinden** panele düştü. Açık olay "Açık" olarak göründü, raporlar hazırlandı, sayaçlar güncellendi.
  - Konsolda hata yok.
- **Üretim derlemesi:** Her iki modda başarılı.

## Sınırlılıklar

- Örnek veri modunda Sistem Durumu sayfası kayıt anındaki sağlık bilgisini gösteriyor (örn. "1 açık olay" sabit). Sayfada "Örnek veri" rozeti var.
- Bazı bileşen dosya adları (`AlertTable`, `AlertDrawer`, `useAlertQuery`) değişiklik az olsun diye korundu; içerikleri olaylarla çalışıyor.
- Aksiyonlar yalnızca öneri olarak gösteriliyor; analist onayı ve simüle güvenlik duvarı aşama B'de gelecek.
- Panel yalnızca masaüstü genişliğinde gözden geçirildi; mobil görünüm ayrıca test edilmedi.
