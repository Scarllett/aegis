
import argparse
import time
from pathlib import Path

import requests
import pandas as pd

from predict import predict_traffic

API_URL = "http://127.0.0.1:8000/api/alert"
TEST_DATA_PATH = Path(__file__).resolve().parent / "data" / "KDDTest+.txt"

COLUMNS = [
    "duration", "protocol_type", "service", "flag", "src_bytes",
    "dst_bytes", "land", "wrong_fragment", "urgent", "hot",
    "num_failed_logins", "logged_in", "num_compromised",
    "root_shell", "su_attempted", "num_root", "num_file_creations",
    "num_shells", "num_access_files", "num_outbound_cmds",
    "is_host_login", "is_guest_login", "count", "srv_count",
    "serror_rate", "srv_serror_rate", "rerror_rate",
    "srv_rerror_rate", "same_srv_rate", "diff_srv_rate",
    "srv_diff_host_rate", "dst_host_count", "dst_host_srv_count",
    "dst_host_same_srv_rate", "dst_host_diff_srv_rate",
    "dst_host_same_src_port_rate", "dst_host_srv_diff_host_rate",
    "dst_host_serror_rate", "dst_host_srv_serror_rate",
    "dst_host_rerror_rate", "dst_host_srv_rerror_rate",
    "label", "difficulty"
]

RETRY_DELAYS = (1, 2, 4, 8)  # saniye; backend kısa süre erişilemezse


def send_with_retry(url, payload):
    """
    Kaydı backend'e gönderir. Bağlantı hatası veya 5xx durumunda artan
    aralıklarla yeniden dener. 4xx (geçersiz veri) yeniden denenmez.
    Başarısız olursa None döner.
    """
    for attempt, delay in enumerate((0, *RETRY_DELAYS)):
        if delay:
            print(f"  ↻ {delay} sn sonra yeniden deneniyor ({attempt}/{len(RETRY_DELAYS)})...")
            time.sleep(delay)
        try:
            # Backend v2 raporu arka planda ürettiği için yanıt anında gelir.
            response = requests.post(url, json=payload, timeout=10)
        except requests.RequestException as error:
            print("  Bağlantı hatası:", error.__class__.__name__)
            continue
        if response.status_code >= 500:
            print("  Backend hatası: HTTP", response.status_code)
            continue
        if response.status_code >= 400:
            print("  Geçersiz istek (HTTP", response.status_code, "):", response.text[:200])
            return response
        return response
    return None


def parse_args():
    parser = argparse.ArgumentParser(description="AEGIS trafik simülatörü")
    parser.add_argument("--limit", type=int, default=20, help="Gönderilecek kayıt sayısı (0 = tümü)")
    parser.add_argument("--delay", type=float, default=1.0, help="Kayıtlar arası bekleme (sn)")
    parser.add_argument("--start", type=int, default=0, help="Başlangıç satırı")
    parser.add_argument("--shuffle", action="store_true", help="Kayıtları karıştır")
    parser.add_argument("--url", default=API_URL, help="Backend alert endpoint adresi")
    return parser.parse_args()


def main():
    args = parse_args()
    data = pd.read_csv(TEST_DATA_PATH, header=None, names=COLUMNS)
    if args.shuffle:
        data = data.sample(frac=1, random_state=42).reset_index(drop=True)
    data = data.iloc[args.start:]
    if args.limit > 0:
        data = data.head(args.limit)

    print("Simülatör başladı.")
    print("API:", args.url, "| Kayıt:", len(data))

    for sent, (index, row) in enumerate(data.iterrows(), start=1):
        record = row[COLUMNS[:41]].to_dict()

        # Modelin tahminini al
        result = predict_traffic(record)

        # Backend'e gönderilecek JSON (v1 alanları + v2 isteğe bağlı alanlar)
        payload = {
            "features": record,
            "prediction": result["prediction"],
            "confidence": result["confidence"],
            "actual_label": str(row["label"]),
            "probabilities": result["probabilities"],
            "model_version": result["model_version"],
        }

        response = send_with_retry(args.url, payload)
        if response is None:
            print("Gönderim başarısız: backend'e ulaşılamadı, simülasyon durduruluyor.")
            print("Backend çalışıyor mu? (cd backend && python -m uvicorn aegis_api.main:app --port 8000)")
            break

        print(
            f"Kayıt {sent} (satır {index + 1}): "
            f"{result['prediction']:<6} | "
            f"Güven: {result['confidence']:.4f} | "
            f"Gerçek: {row['label']:<14} | "
            f"HTTP: {response.status_code}"
        )

        # Trafik akışını taklit et
        time.sleep(args.delay)

    print("Simülasyon tamamlandı.")


if __name__ == "__main__":
    main()
