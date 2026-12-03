"""
AEGIS — 5 sınıflı XGBoost eğitim scripti.

Sınıflar: Normal, DoS, Probe, R2L, U2R

Çalıştırma (ml/ klasöründen veya herhangi bir yerden):
    python main.py

Girdi : ml/data/KDDTrain+.txt, ml/data/KDDTest+.txt
Çıktı : ml/models/aegis_xgb_multiclass.pkl  (model + meta veri)
        ml/models/metrics.json               (dashboard için metrikler)
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.utils.class_weight import compute_sample_weight
from xgboost import XGBClassifier

from attack_mapping import (
    ALL_COLUMNS,
    CATEGORICAL_COLUMNS,
    CLASSES,
    FEATURE_COLUMNS,
    to_category,
)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
MODEL_DIR = BASE_DIR / "models"
MODEL_PATH = MODEL_DIR / "aegis_xgb_multiclass.pkl"
METRICS_PATH = MODEL_DIR / "metrics.json"

MODEL_VERSION = "2.0.0-multiclass"
RANDOM_STATE = 42

# Sınıf ağırlığı üst sınırı. "balanced" ağırlık U2R için ~480x çıkar ve
# modelin Normal trafiği U2R sanmasına yol açar; bu yüzden sınırlıyoruz.
MAX_CLASS_WEIGHT = 50.0


def load_split(filename: str) -> tuple[pd.DataFrame, pd.Series]:
    path = DATA_DIR / filename
    if not path.exists():
        raise FileNotFoundError(f"Veri dosyası bulunamadı: {path}")

    df = pd.read_csv(path, names=ALL_COLUMNS)
    y = df["label"].map(to_category).map(CLASSES.index).astype(int)
    X = df[FEATURE_COLUMNS]
    return X, y


def encode(X: pd.DataFrame) -> pd.DataFrame:
    return pd.get_dummies(X, columns=CATEGORICAL_COLUMNS, dtype=int)


def build_sample_weights(y: pd.Series) -> np.ndarray:
    weights = compute_sample_weight(class_weight="balanced", y=y)
    return np.clip(weights, None, MAX_CLASS_WEIGHT)


def main() -> None:
    X_train_raw, y_train = load_split("KDDTrain+.txt")
    X_test_raw, y_test = load_split("KDDTest+.txt")

    X_train = encode(X_train_raw)
    X_test = encode(X_test_raw)

    # Test setinde eğitimde olmayan kategorik değerler düşer,
    # eksik sütunlar 0 ile doldurulur.
    X_test = X_test.reindex(columns=X_train.columns, fill_value=0)

    print("Eğitim verisi:", X_train.shape)
    print("Test verisi  :", X_test.shape)
    print("\nEğitim sınıf dağılımı:")
    for idx, count in y_train.value_counts().sort_index().items():
        print(f"  {CLASSES[idx]:<7} {count:>7}")

    model = XGBClassifier(
        objective="multi:softprob",
        num_class=len(CLASSES),
        n_estimators=300,
        max_depth=8,
        learning_rate=0.1,
        subsample=0.9,
        colsample_bytree=0.8,
        eval_metric="mlogloss",
        tree_method="hist",
        random_state=RANDOM_STATE,
        n_jobs=-1,
    )

    print("\nModel eğitiliyor...")
    model.fit(X_train, y_train, sample_weight=build_sample_weights(y_train))

    predictions = model.predict(X_test)
    labels = list(range(len(CLASSES)))

    accuracy = accuracy_score(y_test, predictions)
    macro_f1 = f1_score(y_test, predictions, average="macro")
    binary_accuracy = accuracy_score(y_test != 0, predictions != 0)
    report = classification_report(
        y_test, predictions, labels=labels, target_names=CLASSES,
        zero_division=0, output_dict=True,
    )
    matrix = confusion_matrix(y_test, predictions, labels=labels)

    print(f"\nDoğruluk (5 sınıf)        : {accuracy:.4f}")
    print(f"Macro F1                  : {macro_f1:.4f}")
    print(f"Doğruluk (Normal/Saldırı) : {binary_accuracy:.4f}")
    print("\nSınıflandırma raporu:")
    print(classification_report(
        y_test, predictions, labels=labels, target_names=CLASSES,
        zero_division=0, digits=4,
    ))
    print("Karışıklık matrisi (satır = gerçek, sütun = tahmin):")
    print(pd.DataFrame(matrix, index=CLASSES, columns=CLASSES))

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    trained_at = datetime.now(timezone.utc).isoformat()

    joblib.dump(
        {
            "model": model,
            "feature_columns": X_train.columns.tolist(),
            "classes": CLASSES,
            "version": MODEL_VERSION,
            "trained_at": trained_at,
        },
        MODEL_PATH,
    )

    metrics = {
        "version": MODEL_VERSION,
        "trained_at": trained_at,
        "dataset": "NSL-KDD (KDDTrain+ / KDDTest+)",
        "classes": CLASSES,
        "accuracy": round(accuracy, 4),
        "macro_f1": round(macro_f1, 4),
        "binary_accuracy": round(binary_accuracy, 4),
        "per_class": {
            name: {
                "precision": round(report[name]["precision"], 4),
                "recall": round(report[name]["recall"], 4),
                "f1": round(report[name]["f1-score"], 4),
                "support": int(report[name]["support"]),
            }
            for name in CLASSES
        },
        "confusion_matrix": matrix.tolist(),
    }
    METRICS_PATH.write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(f"\nModel kaydedildi   : {MODEL_PATH}")
    print(f"Metrikler kaydedildi: {METRICS_PATH}")


if __name__ == "__main__":
    main()
