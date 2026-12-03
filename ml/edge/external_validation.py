"""
Ayrık veride doğrulama: aday modeller, eğitimde HİÇ kullanılmamış DNN-EdgeIIoT-dataset.csv satırlarında.
Not: Bu dosya eğitim dosyasıyla AYNI test ortamından gelir; farklı bir ağ değildir (gerçek dış doğrulama değil).

Sürüm 3.2: Modeller yeniden eğitilmez; train.py'nin kaydettiği aday dosyaları
(ml/models/edge/candidates/*.pkl) yüklenir. Her model iki eşikle ölçülür:
  * kullanımdaki eşik (karışık doğrulamada seçilen) -> başarı ölçütü bununla kontrol edilir,
  * ayrı kayıt doğrulamasındaki eşik (sürüm 3.1 ile karşılaştırma için).
Ana model seçimi train.py'de (karışık doğrulama) yapılır; burası yalnızca KONTROLDÜR.
Önceden belirlenen başarı ölçütü: kullanımdaki eşikle yanlış alarm <= %10.
(Sürüm 3.1'deki E5/E6 seçim kuralı ve sonucu: legacy/edge_v3.1_ayri_kayit_egitimi/.)

Yöntem
  * ML dosyasındaki satırlarla birebir aynı DNN satırları PUANLANMAZ (çakışma).
    Bağlantı takibi bozulmasın diye yine de sırayla işlenir.
  * Dosya parça parça okunur (bellek), durum her saldırı bloğunun başında sıfırlanır.

Çalıştırma:  python external_validation.py
Çıktı      :  ml/models/edge/external_validation.json
"""

import hashlib
import json
import time

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score
import joblib

import train as T
from edge_mapping import CLASSES, FAMILY_ORDER, TYPE_TO_FAMILY
from features import FEATURE_NAMES, StatefulFeatureExtractor, extract_dataframe

DNN_PATH = T.ML_DIR / "data" / "edge_iiotset" / "DNN-EdgeIIoT-dataset.csv"
ML_PATH = T.DATA_PATH
CHUNK = 100_000
CANDIDATES = ["stateful", "stateful_relabel", "stateful_mixed"]
TARGET_FPR = 0.10


def row_hashes(frame: pd.DataFrame) -> np.ndarray:
    joined = frame.astype(str).agg("\x1f".join, axis=1)
    return joined.map(lambda s: hashlib.md5(s.encode("utf-8")).hexdigest()).values


def load_candidates():
    models, columns = {}, None
    for name in CANDIDATES:
        bundle = joblib.load(T.MODEL_DIR / "candidates" / f"{name}.pkl")
        if columns is None:
            columns = bundle["feature_columns"]
        elif bundle["feature_columns"] != columns:
            raise ValueError("Aday modellerin özellik sütunları farklı; ayrı ayrı hizalanmalı.")
        models[name] = (bundle["model"], bundle["threshold"], bundle["threshold_separate_val"])
        print(f"{name}: kullanımdaki eşik {bundle['threshold']}, ayrı doğrulama eşiği {bundle['threshold_separate_val']}")
    return models, columns


def main():
    started = time.time()
    models, columns = load_candidates()

    print("Eğitim dosyasının satır özetleri hesaplanıyor (çakışma kontrolü)...")
    ml_hashes = set(row_hashes(pd.read_csv(ML_PATH, dtype=str, keep_default_na=False)))

    extractor = StatefulFeatureExtractor()
    current_block = None
    y_parts, overlap_parts, preds = [], [], {n: [] for n in models}
    preds_sep = {n: [] for n in models}
    total = 0
    for chunk in pd.read_csv(DNN_PATH, dtype=str, keep_default_na=False, chunksize=CHUNK):
        overlap = np.fromiter((h in ml_hashes for h in row_hashes(chunk)), dtype=bool, count=len(chunk))
        records = []
        for rec in chunk.to_dict("records"):
            if rec["Attack_type"] != current_block:
                extractor.reset()
                current_block = rec["Attack_type"]
            records.append(extractor.process_packet(rec))
        stateful = pd.DataFrame.from_records(records, index=chunk.index, columns=FEATURE_NAMES)
        X = pd.concat([T.build_features(chunk, "strict"), stateful.astype(np.float32)], axis=1)
        X = X.reindex(columns=columns, fill_value=0).astype(np.float32)
        for name, (model, threshold, threshold_sep) in models.items():
            proba = model.predict_proba(X)
            preds[name].append(T.decide(proba, threshold))
            preds_sep[name].append(T.decide(proba, threshold_sep))
        y_parts.append(chunk["Attack_type"].map(CLASSES.index).values)
        overlap_parts.append(overlap)
        total += len(chunk)
        print(f"  işlenen: {total:,} satır ({time.time() - started:.0f} sn)")

    y = np.concatenate(y_parts)
    keep = ~np.concatenate(overlap_parts)
    yk = y[keep]
    per_class_counts = {c: int(np.sum(yk == i)) for i, c in enumerate(CLASSES)}
    print(f"\nToplam {len(y):,} satır, eğitim dosyasıyla çakışan {int((~keep).sum()):,}, "
          f"bağımsız puanlanan {int(keep.sum()):,}")
    print("Bağımsız satırların türlere dağılımı:", per_class_counts)

    results = {"rows_total": int(len(y)), "rows_overlap": int((~keep).sum()), "rows_scored": int(keep.sum()),
               "scored_per_class": per_class_counts, "models": {}}
    present = [i for i, c in enumerate(CLASSES) if per_class_counts[c] > 0]
    def score(p):
        fpr, det = T.fpr_and_detection(yk, p)
        fam_true = [TYPE_TO_FAMILY[CLASSES[i]] for i in yk]
        fam_pred = [TYPE_TO_FAMILY[CLASSES[i]] for i in p]
        return {
            "false_alarm_rate": round(fpr, 4), "attack_detection": round(det, 4),
            "macro_f1_present_classes": round(f1_score(yk, p, labels=present, average="macro"), 4),
            "accuracy": round(accuracy_score(yk, p), 4),
            "family_accuracy": round(accuracy_score(fam_true, fam_pred), 4),
            "family_macro_f1": round(f1_score(fam_true, fam_pred, labels=FAMILY_ORDER, average="macro"), 4),
            "recall_per_class": {CLASSES[i]: round(float(np.mean(p[yk == i] == i)), 4) for i in present},
            "false_alarms_predicted_as": pd.Series([CLASSES[i] for i in p[(yk == 0) & (p != 0)]]).value_counts().head(5).to_dict(),
        }

    for name, (model, threshold, threshold_sep) in models.items():
        used = score(np.concatenate(preds[name])[keep])
        sep = score(np.concatenate(preds_sep[name])[keep])
        results["models"][name] = {"threshold": threshold, "threshold_separate_val": threshold_sep,
                                   "meets_fpr_target": used["false_alarm_rate"] <= TARGET_FPR,
                                   "with_threshold": used, "with_separate_val_threshold": sep}
        for label, r, t in (("kullanımdaki eşik", used, threshold), ("ayrı doğrulama eşiği", sep, threshold_sep)):
            print(f"\n{name} ({label} t={t}): yanlış alarm %{100*r['false_alarm_rate']:.2f} | tespit %{100*r['attack_detection']:.1f} "
                  f"| Macro F1 {r['macro_f1_present_classes']} | aile doğruluğu {r['family_accuracy']}")
            print("  recall:", r["recall_per_class"])
            print("  yanlış alarmların tahmin edildiği türler:", r["false_alarms_predicted_as"])

    main_bundle = joblib.load(T.MODEL_DIR / "aegis_edge_xgb.pkl")
    results["main_model"] = main_bundle["experiment"]
    results["main_meets_fpr_target"] = results["models"][main_bundle["experiment"]]["meets_fpr_target"]
    print(f"\nAna model {results['main_model']}: yanlış alarm <= %10 ölçütü "
          f"{'SAĞLANDI' if results['main_meets_fpr_target'] else 'SAĞLANMADI'}")
    (T.MODEL_DIR / "external_validation.json").write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Toplam süre {time.time() - started:.0f} sn")


if __name__ == "__main__":
    main()
