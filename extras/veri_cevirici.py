import json
import pandas as pd
import os

# Terminalin nerede çalıştığından bağımsız olarak, scriptin bulunduğu klasörü çalışma dizini yapıyoruz.
klasor_yolu = os.path.dirname(os.path.abspath(__file__))
girdi_dosyasi = os.path.join(klasor_yolu, 'mcad_veri.json')
cikti_dosyasi = os.path.join(klasor_yolu, 'mcad_liman_saldirilari.csv')

print(f"JSON dosyası '{girdi_dosyasi}' aranıyor...")

try:
    with open(girdi_dosyasi, 'r', encoding='utf-8') as f:
        ham_veri = json.load(f)
    
    df = pd.json_normalize(ham_veri)
    print(f"Başarıyla okundu. Toplam vaka sayısı: {len(df)}")
    
    # Sadece 'Port' (Liman) olanları filtreliyoruz
    if 'type' in df.columns:
        df_limanlar = df[df['type'].fillna('').str.contains('Port', case=False, na=False)].copy()
        print(f"Filtreleme tamamlandı. Sadece Limanlarla ilgili vaka sayısı: {len(df_limanlar)}")
        kaydedilecek_df = df_limanlar
    else:
        kaydedilecek_df = df
        
    # 'icon' ve 'url' gibi modele yaramayacak gereksiz sütunları siliyoruz
    sutunlar_silinecek = ['icon', 'url']
    for sutun in sutunlar_silinecek:
        if sutun in kaydedilecek_df.columns:
            kaydedilecek_df = kaydedilecek_df.drop(columns=[sutun])
            
    # Koordinatları (lat, lng) dışarı çıkartıyoruz ('position.lat' gibi sütun isimlerini düzeltmek için)
    # pd.json_normalize zaten alt sözlükleri nokta ile ayırır (position.lat, position.lng). Biz bunları olduğu gibi bırakıyoruz.

    kaydedilecek_df.to_csv(cikti_dosyasi, index=False, encoding='utf-8')
    
    print(f"\n✅ İŞLEM BAŞARILI!")
    print(f"Temizlenmiş liman verileriniz şu yola kaydedildi:\n{cikti_dosyasi}")

except FileNotFoundError:
    print(f"\n❌ HATA: '{girdi_dosyasi}' dosyası bulunamadı.")
    print("Lütfen 'mcad_veri.json' dosyasının bu Python kodu ile aynı klasörde olduğundan emin olun.")
except ModuleNotFoundError as e:
    print(f"\n❌ EKSİK KÜTÜPHANE: {e}")
    print("Terminalde şu komutu çalıştırın: pip install pandas")
except Exception as e:
    print(f"\n❌ Beklenmeyen bir hata oluştu: {str(e)}")