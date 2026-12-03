"""
AEGIS — 5 sınıflı trafik tahmini.

Kullanım:
    from predict import predict_traffic
    result = predict_traffic(record)   # record: 41 NSL-KDD alanı içeren dict

Dönen değer:
    {
        "prediction": "DoS",           # Normal | DoS | Probe | R2L | U2R
        "confidence": 0.9876,          # tahmin edilen sınıfın olasılığı
        "is_attack": True,
        "probabilities": {"Normal": 0.01, "DoS": 0.98, ...},
        "model_version": "2.0.0-multiclass"
    }

"prediction" ve "confidence" alanları eski sürümle aynı isimdedir; bu yüzden
simulator.py değişiklik gerektirmeden çalışır.
"""

from functools import lru_cache
from pathlib import Path

import joblib
import pandas as pd

from attack_mapping import CATEGORICAL_COLUMNS, FEATURE_COLUMNS

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "models" / "aegis_xgb_multiclass.pkl"


@lru_cache(maxsize=1)
def load_model() -> dict:
    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Model bulunamadı: {MODEL_PATH}\nÖnce 'python main.py' ile modeli eğitin."
        )
    saved = joblib.load(MODEL_PATH)
    if "classes" not in saved:
        raise ValueError("Bu model dosyası eski (ikili) sürüme ait. Modeli yeniden eğitin.")
    return saved


def predict_traffic(record: dict) -> dict:
    """Tek bir NSL-KDD ağ kaydını analiz eder."""
    saved = load_model()
    model = saved["model"]
    classes = saved["classes"]

    missing = [col for col in FEATURE_COLUMNS if col not in record]
    if missing:
        raise ValueError(f"Eksik özellik alanları: {missing}")

    row = pd.DataFrame([{col: record[col] for col in FEATURE_COLUMNS}])
    row = pd.get_dummies(row, columns=CATEGORICAL_COLUMNS, dtype=int)
    row = row.reindex(columns=saved["feature_columns"], fill_value=0)

    probabilities = model.predict_proba(row)[0]
    index = int(probabilities.argmax())
    prediction = classes[index]

    return {
        "prediction": prediction,
        "confidence": round(float(probabilities[index]), 4),
        "is_attack": prediction != "Normal",
        "probabilities": {
            name: round(float(p), 4) for name, p in zip(classes, probabilities)
        },
        "model_version": saved["version"],
    }


if __name__ == "__main__":
    from attack_mapping import ALL_COLUMNS, to_category

    sample = pd.read_csv(BASE_DIR / "data" / "KDDTest+.txt", names=ALL_COLUMNS)

    print(f"{'#':>3}  {'Gerçek etiket':<16}{'Gerçek kat.':<12}{'Tahmin':<8}{'Güven':>7}")
    for i, row in sample.head(20).iterrows():
        result = predict_traffic(row[FEATURE_COLUMNS].to_dict())
        actual = to_category(row["label"])
        mark = "" if actual == result["prediction"] else "  <-- hatalı"
        print(
            f"{i + 1:>3}  {row['label']:<16}{actual:<12}"
            f"{result['prediction']:<8}{result['confidence']:>7.4f}{mark}"
        )
