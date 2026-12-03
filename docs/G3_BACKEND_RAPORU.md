# G3 — Backend (Edge-IIoTset, olay motoru): Çalışma Raporu

Durum: G3 tamam (G3.1–G3.7). Sıradaki adım: G3.8 kapsamındaki son kontroller ve ardından G4 (panel).

## G3.1 — Yeni paket biçimi (2026-11-23)

- **Eski sistem taşındı:** NSL-KDD akışı `legacy/v2_nslkdd/` klasörüne alındı: eğitim, tahmin, simülatör, eşleme, model, veri ve notebook. Hiçbir dosya silinmedi.
- **Backend sürüm 3.0.0-dev:** `POST /api/alert`, `ml/edge/simulator.py`'nin gönderdiği paketi kabul ediyor. Pakette 46 alan, 15 türden tahmin, aile, güven, ağ bağlamı, bağlantı kimliği ve kanıt etiketleri var.
- **Doğrulamalar:**
  - Tür ile aile tutarlı olmalı.
  - IP ve port biçimi geçerli olmalı. IP alanına metin yazılamaz, bu da prompt enjeksiyonuna karşı koruma sağlıyor.
  - Alan sayısı ve uzunluğu sınırlı.
  - Kanıt etiketleri yalnızca sabit bir izin listesinden gelebilir.
- **Paketler tek tek saklanmıyor.** Yalnızca sayaçlar (tür ve aile), canlı doğruluk ve zaman çizelgesi tutuluyor.
- **Python ortamı:** Kalıcı ortam proje klasöründe kuruldu (`.venv`).
  - Windows Uygulama Denetimi önce `grpcio` 1.85.3 sürümünün DLL'ini engelledi. Çalışan 1.85.1 sürümü `requirements.txt` dosyasına sabitlendi.
  - Sonra `pydantic_core` DLL'i de engellendi. Kullanıcı Akıllı Uygulama Denetimi'ni kapattı (2026-11-25).
- **Testler:** `backend/tests/test_packets.py`. Gerçek senaryodan 300 paket gönderiliyor ve 12 hatalı girdinin reddedildiği kontrol ediliyor. Sağlık kontrolü, model metrikleri ve WebSocket da test ediliyor.

**Bulgu (soğuk başlangıç):** Model, başlangıcını görmediği uzun bağlantıları şüpheli buluyor. Senaryonun ortasından başlanınca normal paketlerde yanlış alarm %72; aynı paketler senaryonun başından işlenince %1,5. Canlı sistemde bu, her başlatmada yaşanır. Çözüm olarak olay motoruna ısınma süresi eklendi (G3.2).

## G3.2 — Olay motoru (2026-11-25; G3.3'te düzeltildi)

`ml/edge/incidents.py` dosyası saf Python ile yazıldı. Simülatörün kuru çalıştırması ve backend **aynı kodu** kullanıyor; böylece ölçülen davranış canlıda görülenle aynı.

- **Gruplama: (hedef, karşı taraf) çifti.** Gruplama aileye göre değil. Aynı saldırgandan aynı varlığa gelen paketler, farklı ailelerle tahmin edilmiş olsalar bile aynı olaya ekleniyor. Olayın ailesi paketlerin çoğunluk oyuyla belirleniyor.
  - **Hedef:** Varlık envanterindeki korunan taraf (`shared/port_assets.json` → `edge_endpoints`). İki uç da envanterde yoksa iç ağdaki taraf; o da yoksa "network" (IP'siz trafik).
  - **Karşı taraf:** İç ağdaysa kendi adresi. Dış adreslerin hepsi tek bir "external" grubu sayılıyor; böylece sahte kaynaklı selde yüzlerce adres tek olayda kalıyor.
- **Olay açma:** Grup için, pencere içinde olay açmaya yetkili en az N saldırı paketi gerekiyor. İsteğe bağlı olarak kanıt ve güven şartı da konabiliyor.
- **Isınma (seçenek):** Sistem başladıktan sonraki ilk saniyelerde olay açılmıyor. Bu sürede ilk kez görülen bağlantılar "önceden açık" sayılıyor; paketleri hiçbir zaman olay açamıyor, ama açık bir olaya eklenebiliyor. Kural seçimi sonunda ısınmasız kural seçildi (aşağıya bakınız).
- **Kapanma:** Gruba belirli bir süre yeni saldırı paketi gelmezse olay kapanıyor.
- **Ham içerik yok:** Olay özetinde ve örnek paketlerde ham içerik tutulmuyor; yalnızca tür, güven, kanıt etiketi, IP ve port var.
- **Kanıt etiketleri:** `features.evidence_of` beş etiket üretiyor: `icerik_kalibi`, `http_istegi`, `cok_hedef`, `cok_port`, `cok_kaynak`. Eşikler eğitim bölümünde belirlendi.

### Tasarım geçmişi (dürüstlük notu)

| Tasarım | Değerlendirme senaryosu (tohum 42, eski üretici) | Sorun |
|---|---|---|
| 1. Hedef = varış adresi | 10,8 yanlış olay/saat, 24/39 atak | Saldırganı (`.170`) da hedef sayıyordu. Sunucunun yanıtları saldırgana ayrı olay açıyordu; atakları kendiliğinden ayırması tesadüftü. |
| 2. Hedef = envanterdeki korunan taraf | 0 yanlış olay, **3/39** atak | Saldırıların neredeyse hepsi aynı sunucuya (`.128`) geliyor. Sunucunun normal trafiğindeki yanlış alarmlar olayı açık tuttu; olay başına 5,4 atak birleşti. |
| 3. **(Hedef, karşı taraf) çifti** | 0 yanlış olay, 32/39 atak | Şu anki tasarım. |

Tasarım değişikliğine kısmen değerlendirme senaryosunun sonuçlarına bakılarak karar verildi. Bu yüzden o senaryo artık "temiz" değil. Son tasarım, kural seçiminde kullanılmayan üçüncü bir senaryoda (`scenario_holdout.csv`, tohum 99) ölçüldü. Raporlanan sonuç budur; ama bu senaryo da tamamen bağımsız değil (aşağıdaki "Kapalı testin bağımsızlığı" notuna bakınız).

### Senaryo üreticisi hatası (2026-11-25)

SQL_injection'ın kapalı testte 1/4 çıkması incelenirken `scenario.py`'de bir hata bulundu. Ataklar arasındaki sakin aralık hesaplanırken atak sırasında eşzamanlı akan normal trafik hesaba katılmıyordu. Normal trafik sona doğru tükeniyor ve **son 7 atak, arada hiç sakin trafik olmadan art arda geliyordu**. Aynı saldırgandan aynı sunucuya geldikleri için tek olayda birleşiyorlardı.

Hata üç senaryonun hepsindeydi. Paket düzeyindeki ölçümler neredeyse etkilenmedi.

- **Düzeltme:** Sakin aralık artık eşzamanlı trafikten artan normal paketlerden hesaplanıyor. Her atağın öncesinde sakin trafik olduğunu doğrulayan bir denetim de eklendi.
- **Yeniden üretim:** Üç senaryo aynı tohumlarla yeniden üretildi; en kısa sakin aralık şimdi yaklaşık 23 saniye.
- **Yeniden ölçüm:** Kural ayarda yeniden seçildi ve yeniden üretilen kapalı testte ölçüldü. Gruplama tasarımı ve seçim kuralı değişmedi; senaryo verisi ve seçilen parametreler değişti.
- **Kapalı testin bağımsızlığı (düzeltme, 2026-12-02):** Bu raporda kapalı testin "hiç kullanılmamış" olduğu ve "bir kez" ölçüldüğü yazıyordu; doğru değildi. Senaryo ilk kez ölçüldüğünde (33/39 atak) SQL sonuçları incelendi ve senaryo üreticisinde hata bulundu. Üretici düzeltilip senaryo aynı tohumla yeniden üretildi ve yeniden ölçüldü (37/39). Tahmin modülündeki IP/port temizliğinden sonra ölçüm bir kez daha çalıştırıldı; sonuç aynı çıktı. Ayrıca senaryo, görülmüş senaryoyla 3.127 (%8), ayar senaryosuyla 730 (%2) kaynak satırı paylaşıyor ve aynı test ortamından geliyor. Sonuç "ayrı bir senaryoda ölçüm" olarak okunmalı. Tam bağımsız bir sonuç için yeni tohumlu, satır paylaşmayan bir senaryoda tek ölçüm gerekir; bu henüz yapılmadı.
- **Eski sayılar:** Hatalı senaryolarla ölçülen kapalı test sonucu (3,75 yanlış olay/saat, 33/39 atak) artık geçersiz.

### Ayar ve kapalı test (`ml/edge/incident_eval.py`)

- **Senaryolar:**
  - Ayar: `scenario_tune.csv`, tohum 7. Kural yalnızca bu senaryoda seçildi.
  - Kapalı test: `scenario_holdout.csv`, tohum 99. Ayar senaryosuyla ortak kaynak satırı 730, görülmüş senaryoyla 3.127.
- **Önceden yazılan seçim kuralı:** Ayar senaryosunda saatte en fazla 6 yanlış olay; bunlar arasında en çok atağı tespit eden kural. Eşitlikte sırasıyla daha az yanlış olay, daha kısa gecikme, daha basit kural.
- **Ölçütler:**
  - Bir olay, paketlerinin yarısından azı gerçek saldırıysa yanlış sayılıyor.
  - Bir atak, ailesi doğru bir olayın **ana atağıysa** tespit edilmiş sayılıyor. Başka bir atağın olayına karışan atak ayrıca sayılmıyor; böylece birçok atağı tek olayda birleştiren kurallar ödüllendirilmiyor.
  - Yalnızca bağımsız ataklar sayılıyor.
- **Tarama:** 648 kural denendi.
- **Seçilen kural:** 30 sn pencerede güveni en az 0,6 olan 20 paket, kanıt şartı yok, **ısınma yok**, 15 sn sessizlikte kapanma (`ml/models/edge/incident_rule.json`).

| | Ayar | **Kapalı test** | Kapalı test, eski temel kural ¹ |
|---|---|---|---|
| Yanlış olay / saat | 5,4 | **3,75** (32 dk'da 2 olay) | 9,4 |
| Tespit edilen atak | 38/40 | **37/39** | 6/39 |
| Medyan gecikme (paket) | 40,5 | 33 (~1,7 sn) | – |
| Olay aile doğruluğu | – | **%94** | %80 |
| Olay başına atak | – | 1,0 | 3,9 |

¹ N=3, 60 sn pencere, kanıt ve güven şartı yok, ısınma yok, 60 sn sessizlikte kapanma; gruplama aynı. Sayım tabanlı G2 kuralı (aile + hedef) saatte yaklaşık 278 yanlış olay açıyordu, ama bu sayı doğrudan karşılaştırılamaz: senaryo, gruplama ve "yanlış olay" tanımı farklıydı.

**Önceden belirlenen hedef kapalı testte sağlandı:** saatte 3,75 yanlış olay, hedef en fazla 6'ydı.

**Kapalı testte tür bazında tespit:** DDoS_HTTP dışındaki tüm türlerde bütün ataklar yakalandı: Backdoor, DDoS_ICMP, DDoS_TCP, DDoS_UDP, Password, SQL_injection, Uploading ve Vulnerability_scanner 4/4, Port_Scanning 3/3. **DDoS_HTTP 2/4.**
- Fingerprinting, MITM, Ransomware ve XSS'in bağımsız atağı yok: atakların çoğu eğitim dosyasında bulunan satırlardan oluşuyor.
- Görülmüş senaryoda (temiz değil) sonuç: 3,6 yanlış olay/saat, 37/39 atak.

### Son test: önceki senaryolarla hiç ortak satırı olmayan senaryo (2026-12-04)

Kapalı test senaryosu tamamen bağımsız sayılmadığı için olay motoru bir kez daha, temiz bir senaryoda ölçüldü.

- **Senaryo:** `scenario_final.csv`, tohum 20261204, `scenario.py --exclude-from` ile üretildi. Önceki üç senaryoyla **0** ortak kaynak satırı var (doğrulandı).
  - Önceki senaryolar MITM ve Fingerprinting bloklarının çoğunu kullandığı için bu türlerden daha az atak yerleşti (2 ve 1). Bu türlerin atakları zaten eğitim dosyasında bulunduğu için tespit sayımına girmiyorlar.
- **Ön kayıt:** Ölçümden **önce** kural, başarı ölçütü (saatte en fazla 6 yanlış olay), model sürümü ve senaryonun SHA-256 özeti `ml/models/edge/incident_final_preregistration.json` dosyasına yazıldı ve commit edildi (`01a9412`). `incident_eval.py --final` bu kaydı doğrulamadan çalışmıyor, sonuç dosyası varsa ikinci kez çalışmıyor.
- **Tek ölçüm:** Kural, model ve senaryo ölçümden sonra değiştirilmedi.

| Ölçüm | Kapalı test (`scenario_holdout.csv`) | **Son test (`scenario_final.csv`)** |
|---|---|---|
| Yanlış olay / saat | 3,75 (2 olay) | **3,71** (2 olay) |
| Tespit edilen atak | 37/39 | **38/40** |
| Olayların aile doğruluğu | %94 | **%92** |
| Olay başına atak | 1,0 | 1,02 |
| Medyan gecikme (paket) | 33 | 35,5 |

**Ön kayıtlı ölçüt sağlandı.** Tür bazında: Backdoor, DDoS_ICMP, DDoS_TCP, DDoS_UDP, Password, Port_Scanning, SQL_injection, Uploading ve Vulnerability_scanner 4/4; **DDoS_HTTP 2/4**. Fingerprinting, MITM, Ransomware ve XSS'in bu senaryoda bağımsız atağı yok.

**Bu testin de sınırı:** Senaryo, eğitimle aynı test ortamından (aynı saldırgan makine, aynı sunucular) geliyor; satırlar farklı ama ağ aynı. Sayılar küçük (40 atak, 2 yanlış olay). Başka bir ağda doğrulama yapılmadı.

Sonuç dosyası: `ml/models/edge/incident_final_check.json`.

**Isınma neden seçilmedi?** Düzeltilmiş senaryolarda ilk atak 23. saniyede geliyor. Isınma bu atağı kaçırıyor; çift gruplama ve 20 paket şartı da soğuk başlangıç yanlış alarmlarını zaten büyük ölçüde engelliyor. Kural seçimi bu yüzden ısınmasız kuralı seçti.

**Ek kontrol: trafiğin ortasında soğuk başlangıç.** Kapalı test senaryosu üç farklı noktadan, model durumu da sıfırdan başlatılarak oynatıldı:

| Başlangıç noktası | Isınma yok: yanlış olay / atak | 60 sn ısınma: yanlış olay / atak |
|---|---|---|
| %25 | 2 / 27 de 29 | 1 / 26 da 29 |
| %50 | 4 / 20 de 21 | 3 / 20 de 21 |
| %75 | 1 / 11 de 11 | 0 / 9 da 11 |

Soğuk başlangıç genellikle **1 ek yanlış olay** üretiyor; ısınma bunu gideriyor ama bazen bir atağı kaçırıyor. Etki küçük. Backend yeniden başlatıldığında ilk dakikada bir yanlış olay görülebilir; bu raporlanacak bir sınırlılık.

**Sınırlılıklar:**
- Test ortamında tek bir saldırgan makine var (`.170`). Çift gruplama, saldırganın yalnızca saldırı sırasında konuşmasından yararlanıyor.
- Aynı saldırganın 15 saniyeden kısa aralıklarla yaptığı saldırılar tek olayda birleşir.
- Gerçek bir ağda, ve dış kaynaklı saldırılar tek "external" grubunda toplandığı için, sonuç farklı olabilir.
- Senaryolarda ataklar arasında ~23–27 saniye var; gerçek bir ağdan çok daha yoğun.

**Testler:** `backend/tests/test_incidents.py`, 7 test: hedef seçimi (envanter), çift gruplama, açma, pencere, ısınma ve önceden açık bağlantılar, kanıt ve güven şartı, olay özetinde ham içerik olmaması.

**Canlı mod notu:** Backend zamanı paketin varış anından alıyor. Kuru çalıştırmayla aynı davranış için simülatörü senaryo hızında çalıştırmak gerekiyor: `--rate 20`.

## G3.3 — Varlık eşlemesi (2026-11-25)

**Bulgu:** Saldırı trafiği incelendiğinde test ortamındaki rollerin şöyle olduğu görüldü:
- `192.168.0.128` neredeyse tüm saldırıların kurbanı: MQTT aracısı (1883) ve web uygulaması (80).
- `192.168.0.170` saldırgan makine:
  - Web saldırıları `.170` → `.128:80` yönünde.
  - Backdoor ve Ransomware'de kurban `.170:4321` adresine kendisi bağlanıyor.
  - Uploading'de `.170:3333` üzerinden ters bağlantı var.
- `192.168.0.101` normal IoT cihazları.

Bu bulgu G3.2'deki hedef seçimi hatasını da ortaya çıkardı; yukarıdaki tasarım geçmişine bakınız.

**Eşleme** (`shared/port_assets.json` → `edge_endpoints`; kurallar sırayla denenir, ilk eşleşen kullanılır):

| Adres | Port | Varlık | Rol |
|---|---|---|---|
| 192.168.0.128 | 1883 | OT (Vinç ve Otomasyon) | MQTT aracısı: saha sensörlerinin telemetrisi |
| 192.168.0.128 | 80, 443 | PCS (Liman Topluluk Sistemi) | Web uygulaması: acente ve gümrük portalı |
| 192.168.0.128 | diğer | OT | Uç sunucunun diğer servisleri |
| 192.168.0.101 | hepsi | OT | Saha cihazları (MQTT yayıncıları) |
| network | – | **Liman Ağ Altyapısı** (yeni varlık) | IP'siz trafik veya yalnızca dış adresli trafik |

- `192.168.0.170` bilerek eşlenmedi: saldırgan makinesi korunan bir varlık değil.
- Eski NSL-KDD servis eşlemesi (`services`) katalogda duruyor, çünkü frontend hâlâ onu kullanıyor.
- `backend/aegis_api/assets.py`: `asset_for_endpoint(ip, port)` ve `asset_info()` fonksiyonları. Olay motoru, hedefin kendi portunu tutuyor; yanıt paketlerinde bu kaynak port oluyor.
- **Kapsam (görülmüş senaryo, 65 olay):** Yalnızca 1 olay eşleşmedi. Bu olay `192.168.0.152` adresindeki bir MITM olayı; adres envanterde yok, olay yine açılıyor. Web saldırıları PCS'ye, Backdoor ve Ransomware olayları OT'ye düşüyor.
- **Testler:** `backend/tests/test_assets.py`: adres kuralları, yanıt paketlerinde port, senaryo kapsamı.

## G3.4 — Önem seviyesi (2026-11-25)

`backend/aegis_api/severity.py`: Kural deterministik ve açıklanabilir; model çıktısı değil. Her sonuçla birlikte Türkçe bir gerekçe listesi dönüyor, böylece analist ve LLM aynı gerekçeyi görüyor.

**önem = ailenin temel seviyesi + varlık kritikliği düzeltmesi − düşük güven düzeltmesi**

Sonuç düşük ile kritik arasında sınırlanıyor.

| Aile | Temel seviye | Gerekçe |
|---|---|---|
| Kötü amaçlı yazılım | Kritik | Arka kapı, fidye yazılımı, parola ele geçirme: sistemin kontrolü kaybediliyor |
| Enjeksiyon | Yüksek | Veri sızıntısı veya web uygulamasının ele geçirilmesi |
| DoS/DDoS | Yüksek | Hizmet kesintisi; liman operasyonu durur |
| Ortadaki adam | Yüksek | Trafik dinlenir veya değiştirilir |
| Keşif | Orta | Henüz zarar yok, saldırının ön adımı |

- **Varlık kritikliği:** kritik +1, yüksek 0, orta ve düşük −1. Varlık bilinmiyorsa düzeltme yapılmıyor.
- **Güven:** Olayın ortalama model güveni 0,70'in altındaysa −1.

**Kapalı test senaryosunda dağılım (64 olay):** 21 kritik, 32 yüksek, 10 orta, 1 düşük.
- **Kritik:** OT'ye yönelik kötü amaçlı yazılım ve DDoS olayları.
- **Yüksek:** PCS'ye yönelik enjeksiyon olayları.
- **Orta:** PCS üzerindeki keşif olayları.

Senaryodaki olayların neredeyse hepsi gerçek saldırı olduğu için kritik oranı yüksek (%33). Normal bir günde bu oranın çok daha düşük olması beklenir.

**Testler:** `backend/tests/test_severity.py`: 11 durumluk tablo, sınırlama, "normal" ailesinin reddedilmesi, kapalı test dağılımı.

## G3.5 — Bilgi tabanı (RAG) (2026-11-25)

- **`backend/tehditler.json` sürüm 3:** 19 belge, yani 5 aile belgesi ve 14 tür belgesi. Eski NSL-KDD bilgi tabanı `legacy/v2_nslkdd/backend/` altında duruyor.
  - **İçerik:** Her belgede açıklama, belirtiler ve müdahale adımları var. Aile belgelerinde adımlar NIST SP 800-61 aşamalarına göre sıralı: tespit, sınırlama, temizleme, kurtarma. Liman bağlamı da ekli: vinç telemetrisi, PCS portalı, operasyonun durması.
  - **MITRE ATT&CK numaraları** yalnızca eşleşmenin açık olduğu türlerde verildi (ör. T1498, T1190, T1557.002, T1486, T1110). XSS, Backdoor ve kötü amaçlı yazılım ailesinde bilerek boş bırakıldı.
  - **Aksiyon kodları:** 8 kod tanımlandı: `kaynak_ip_engelle`, `oran_sinirla`, `port_kapat`, `varligi_izole_et`, `hesap_kilitle`, `waf_kurali_ekle`, `arp_statik_kayit`, `izlemeyi_artir`. Her belge önerdiği kodları listeliyor. Bu kodlar ileride (aşama B) analist onayıyla simüle güvenlik duvarına gönderilecek.
  - **Not:** İçerik genel kabul görmüş uygulamalara dayanan bir özet rehber; uzman incelemesinden geçmedi.
- **ChromaDB:** Yeni koleksiyon `aegis_bilgi_v3` (`python backend/veritabani_kur.py`). Eski koleksiyon dokunulmadan kalıyor. Gömme modeli bilgisayarda zaten yüklüydü; internete veri gönderilmiyor.
- **Getirme** (`backend/aegis_api/rag.py`): Bir olay için bağlam, ailenin belgesi ile olaydaki en sık iki türün belgesinden oluşuyor.
  - Sorgu aile ve tür filtresiyle yapılıyor; başka ailenin belgesi dönmüyor.
  - ChromaDB yoksa aynı belgeler JSON dosyasından alınıyor.
  - Sonuçla birlikte önerilen aksiyon kodları da dönüyor.
- **Testler:** `backend/tests/test_rag.py`: kapsam (her aile ve tür için belge, aile-tür tutarlılığı, tanımlı aksiyon kodları), ChromaDB'den getirme, aile filtresi, JSON yedeği.

## G3.6 — Olay başına Llama 3 raporu (2026-11-27)

- **Olay kaydı** (`backend/aegis_api/incident_view.py`): Olay motorunun çıktısı varlık bilgisi ve önem seviyesiyle birleştiriliyor. Prompt'a, API'ye ve panele giden tek biçim bu. Ham paket içeriği kayda girmiyor.
- **Prompt** (`backend/aegis_api/llm.py`): İçinde olayın ailesi, türleri, hedef varlığı, adres ve portu, karşı taraf, paket sayısı ve süre, kanıt etiketleri, önem seviyesi ve gerekçesi var. Bunlara bilgi tabanından gelen bağlam ve **yalnızca bu olay için önerilen aksiyon kodları** ekleniyor.
  - Her alan izin listesinden ya da biçim denetiminden geçiyor; geçmeyen değer "Bilinmiyor" yazılıyor. Test, kayda zararlı bir metin girse bile bu metnin prompt'a ulaşmadığını doğruluyor.
  - İstenen biçim: `ÖZET` / `ADIMLAR` (3–5 adım) / `AKSİYONLAR` (izinli listeden 1–3 kod). Sıcaklık 0,2.
- **Çözümleme:** Rapor bölümlerine ayrılıyor.
  - Listede olmayan aksiyon kodları reddediliyor ve ayrıca kaydediliyor.
  - Bir bölüm ikinci kez gelirse (ör. modelin eklediği çeviri) yok sayılıyor.
  - Biçim uymuyorsa rapor `format_ok=false` olarak işaretleniyor.
  - **Aksiyonlar uygulanmıyor.** Analist onayı ve simüle güvenlik duvarı aşama B'de gelecek.
- **Worker** (`backend/aegis_api/worker.py`): Olay başına bir rapor üretiliyor: bilgi tabanından getirme → prompt → Llama 3 → çözümleme. Tek kuyruk kullanılıyor; kuyruk dolarsa rapor "skipped" oluyor. Rapor olay açıldığı andaki kayda göre yazılıyor; olay büyüdükçe yenilenmiyor (sınırlılık).

### Gerçek Llama 3 denemesi (yerel Ollama, llama3 8B Q4, RTX 4060)

Kapalı test senaryosundan her aile için bir olay seçildi (`python tests/test_llm.py --llm`).

- **İlk deneme:**
  - 5/5 rapor istenen biçimdeydi, ama her raporda tek adım vardı.
  - Bir raporda model kendiliğinden İngilizce bir çeviri bölümü ekledi; çözümleyici bu bölümün kelimelerini aksiyon sanıp reddetti.
  - Düzeltme: Prompt'a "yalnızca Türkçe, ek bölüm yok, 3–5 adım" eklendi; çözümleyici yalnızca ilk `AKSİYONLAR` satırını okuyacak hâle getirildi.
- **İkinci deneme:**
  - 5/5 rapor hazır ve istenen biçimde; her raporda 3 adım var.
  - Seçilen aksiyonlar hep izinli listeden geldi, reddedilen kod olmadı.
  - Süre: ilk çağrı modeli yüklediği için ~45 sn, sonrakiler 4–6 sn.

| Aile | Varlık | Önem | Modelin seçtiği aksiyonlar |
|---|---|---|---|
| Enjeksiyon | PCS | Yüksek | kaynak_ip_engelle, waf_kurali_ekle, izlemeyi_artir |
| Keşif | PCS | Orta | kaynak_ip_engelle, port_kapat, izlemeyi_artir |
| Kötü amaçlı yazılım | Vinç-OT | Kritik | varligi_izole_et, kaynak_ip_engelle, hesap_kilitle |
| DoS/DDoS | PCS | Yüksek | oran_sinirla, kaynak_ip_engelle, waf_kurali_ekle |
| Ortadaki adam | Ağ | Yüksek | arp_statik_kayit, varligi_izole_et, izlemeyi_artir |

**Gözlenen kalite sorunları** (aşama C ve D'deki fine-tuning için girdi):
- Fidye yazılımı raporunda "sistemin kontrolü ele geçirildi" deniyor. Bu kesin değil; elimizde yalnızca tespit var.
- Aynı raporda `hesap_kilitle` seçilmiş. Fidye yazılımı için en uygun aksiyon bu değil.
- Adımlar çoğu zaman aksiyon kodunu ve açıklamasını tekrar ediyor; olaya özgü ayrıntı az.
- Enjeksiyon olayında model, olaydaki karışık tür tahminlerini (Password, Port_Scanning…) olduğu gibi saldırı türü olarak sayıyor.

**Testler:** `backend/tests/test_llm.py`: prompt izin listesi, prompt enjeksiyonu denemesi, çözümleme (ek bölüm, reddedilen kod, biçimsiz yanıt), sahte modelle worker akışı, isteğe bağlı gerçek Llama denemesi.

## G3.7 — Olay uçları, WebSocket ve canlı bağlantı (2026-11-27)

- **`backend/aegis_api/main.py`:** Olay motoru backend'e bağlandı.
  - Akış: paket → olay motoru (kural `incident_rule.json`'dan okunuyor) → olay kaydı (varlık ve önem) → olay açılınca kuyrukta Llama 3 raporu.
  - Trafik durduğunda da sessiz olaylar kapanıyor; bunun için arka planda saniyede bir kontrol yapılıyor.
  - Backend, olay motoruna zamanı paketin varış anı olarak veriyor. Testlerde bu saat senaryo zamanıyla değiştirilebiliyor.
- **Yeni uçlar:**
  - `GET /api/incidents`: filtreler `status`, `family`, `severity`, `asset`.
  - `GET /api/incidents/{id}`: örnek paketler, önem gerekçesi ve rapor.
  - `/api/stats`: trafik ve olay sayaçları.
  - `/api/health`: olay motoru ve worker durumu da dahil.
- **WebSocket olayları:** `incident.created`, `incident.updated` (olay başına en fazla saniyede bir), `incident.closed`, `report.updated`, `stats.updated`.
- **Bulgu (kayık satır):** Veri setindeki bazı satırlarda port alanında metin var (ör. `_googlecast._tcp.local`). Backend bu paketleri 422 ile reddediyor ve paketler olay motoruna ulaşmıyordu.
  - Düzeltme: `predict.py` artık geçersiz IP ve port değerlerini boş bırakıyor.
  - Tahmin önbellekleri yeniden üretildi ve değerlendirme tekrarlandı; kapalı test sonuçları birebir aynı kaldı.

### Testler
- **`backend/tests/test_api_incidents.py`:** Kapalı test senaryosunun ilk 8.000 paketi backend'e gönderiliyor; backend'in saati senaryo zamanına bağlı, Llama yerine sahte model kullanılıyor.
  - Backend'in açtığı 12 olay, aynı paketlerle yapılan kuru çalıştırmadakiyle **aynı**: kimlik, aile, hedef, karşı taraf ve paket sayısı eşleşiyor.
  - Tüm olaylar kapanıyor ve raporlanıyor.
  - Filtreler, 404/422 yanıtları ve WebSocket olay türleri doğrulanıyor.
  - İşleme hızı test ortamında ~190 paket/sn; gereken hız 20.
- Backend'in 7 test dosyasının hepsi geçiyor.

### Canlı uçtan uca deneme (gerçek sunucu, gerçek Llama 3)

- Backend `uvicorn` ile başlatıldı. Simülatör kapalı test senaryosunun ilk 6.000 paketini 20 paket/sn hızla gönderdi (5 dakika).
- **Sonuç:**
  - 6.000 paketin hepsi kabul edildi, hiç ret yok.
  - **9 olay** açıldı ve hepsi kapandı.
  - Aynı paketlerle yapılan kuru çalıştırmada da 9 olay çıktı; aileler, hedefler ve karşı taraflar aynı. Paket sayıları yalnızca son üç olayda 1–3 farklı; sebep, gerçek saatteki küçük zamanlama farkları.
  - Kuru çalıştırmaya göre bu dilimde **0 yanlış olay** var ve bağımsız 6 atağın 6'sı yakalandı.
- **Raporlar:** 9/9 hazır ve istenen biçimde; her biri 5–10 sn sürdü. Aksiyonlar hep izinli listeden seçildi.
- **Olay dağılımı:**
  - Aileler: 3 keşif, 3 DDoS, 1 enjeksiyon, 1 kötü amaçlı yazılım, 1 MITM.
  - Önem: 2 kritik, 4 yüksek, 3 orta.
  - Varlıklar: 6 PCS, 2 OT, 1 Ağ.
- **Paket düzeyi (canlı):** yanlış alarm %11,8, aile doğruluğu %87,5. Sistem bu dilimin başında soğuk başlatıldığı için yanlış alarm biraz yüksek.

**Bilinen sınırlılıklar:**
- Olaylar bellekte tutuluyor; backend yeniden başlayınca siliniyor.
- Rapor yalnızca olay açılırken yazılıyor, olay büyüdükçe yenilenmiyor.
- Panel (frontend) henüz yeni API'yi kullanmıyor; G4'te güncellenecek.
