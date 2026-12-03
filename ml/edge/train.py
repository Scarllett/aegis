"""
AEGIS — Edge-IIoTset XGBoost eğitimi (14 saldırı türü + Normal, 5 aile). Sürüm 3.1

Yöntem (G1.5 düzeltmeleri):
  * Bölme: her türün kayıt sırasına göre %70 eğitim / %10 doğrulama / %20 test.
    Eşik ve ana model seçimi YALNIZCA doğrulama kümesinde yapılır; test en sonda raporlanır.
  * Ağırlık: Normal sınıfı cezalandırılmaz (eski "balanced" ayarı Normal'i 0,43'e düşürüyordu).
  * Eşik: P(Normal) >= t ise Normal; t, doğrulamada yanlış alarm <= %10 iken
    Macro F1'i en yüksek yapan değerdir.
  * Değerlendirme: paket düzeyi + bağlantı düzeyi (bir bağlantının paketleri çoğunluk oyu).
  * Yeniden etiketleme (E6): eğitimdeki bir saldırı paketinin tüm özellikleri, eğitimdeki
    bir NORMAL paketle birebir aynıysa o paket saldırı kanıtı taşımaz -> Normal kabul edilir.
    (Veri setindeki etiket gürültüsü: saldırı oturumundaki sıradan ACK paketleri de saldırı etiketli.)

Deneyler:
  E1  strict_time        Sıkı alanlar
  E2  authors_time       Yazarların alanları (sızıntı karşılaştırması)
  E3  strict_random      Sıkı alanlar, rastgele bölme
  E4  strict_content     Sıkı + paket içeriği
  E5o stateful_oldweight Sıkı + içerik + bağlantı + pencere, ESKİ ağırlık (önce/sonra)
  E5  stateful           Sıkı + içerik + bağlantı + pencere
  E6  stateful_relabel   E5 + bilgisiz saldırı paketlerinin yeniden etiketlenmesi
  E7  stateful_mixed     E5 + KARIŞIK DİZİLER: eğitim satırları ayrıca saldırı ve normal trafiğin
                         iç içe aktığı bir dizide de işlenir (mixing.py). Model, saldırının bıraktığı
                         "kirli" sayaçları taşıyan masum paketleri görür. (G2 bulgusu)

Karışık değerlendirme (sürüm 3.2): her bölümün (eğitim/doğrulama/test) KENDİ satırlarından ayrı
bir karışık dizi kurulur; bölümler arası satır geçişi yoktur. Zaman bölmeli deneylerin hepsi
karışık doğrulama ve karışık testte de raporlanır.

Ana model (sonuçlar görülmeden belirlenen kural): E5 ve E7 arasından KARIŞIK doğrulama Macro F1'i
yüksek olan. Her aday için eşik karışık doğrulamada (yanlış alarm <= %10) yeniden seçilir; böylece
E5'e de kendi en iyi eşiği verilmiş olur. Gerçek kullanım karışık trafik olduğu için ölçüt budur.

Çalıştırma:  python train.py
Çıktı      :  ml/models/edge/aegis_edge_xgb.pkl, metrics.json, experiments.json,
              candidates/<ad>.pkl (ayrık veride doğrulama için aday modeller)
"""

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import train_test_split
from sklearn.utils.class_weight import compute_sample_weight
from xgboost import XGBClassifier

from edge_mapping import (
    CATEGORICAL_COLUMNS, CLASSES, FAMILY_ORDER, FEATURE_POLICIES, LABEL_COLUMNS, TYPE_TO_FAMILY,
)
from features import extract_dataframe
from mixing import mixed_stream

BASE_DIR = Path(__file__).resolve().parent
ML_DIR = BASE_DIR.parent
DATA_PATH = ML_DIR / "data" / "edge_iiotset" / "ML-EdgeIIoT-dataset.csv"
MODEL_DIR = ML_DIR / "models" / "edge"

MODEL_VERSION = "3.2.0-edge"
RANDOM_STATE = 42
TRAIN_FRACTION, VAL_FRACTION = 0.7, 0.1
MAX_CLASS_WEIGHT = 10.0
TARGET_FPR = 0.10
THRESHOLD_GRID = [0.5, 0.4, 0.3, 0.25, 0.2, 0.15, 0.1, 0.07, 0.05, 0.03, 0.02, 0.01]

CONTENT_ONLY = ["pl_len", "pl_entropy", "pl_printable", "uri_len", "uri_special",
                "pkt_sql", "pkt_xss", "pkt_upload", "pkt_auth", "pkt_traversal", "pkt_http_req"]

# (ad, alan politikası, bölme, ek özellik, ağırlık, yeniden etiketleme, karışık eğitim)
EXPERIMENTS = [
    ("strict_time", "strict", "time", None, "fixed", False, False),
    ("authors_time", "authors", "time", None, "fixed", False, False),
    ("strict_random", "strict", "random", None, "fixed", False, False),
    ("strict_content", "strict", "time", "content", "fixed", False, False),
    ("stateful_oldweight", "strict", "time", "stateful", "balanced", False, False),
    ("stateful", "strict", "time", "stateful", "fixed", False, False),
    ("stateful_relabel", "strict", "time", "stateful", "fixed", True, False),
    ("stateful_mixed", "strict", "time", "stateful", "fixed", False, True),
]
MAIN_CANDIDATES = ["stateful", "stateful_mixed"]
SAVED_CANDIDATES = ["stateful", "stateful_relabel", "stateful_mixed"]


# ------------------------------------------------------------------ veri

def load_dataset() -> pd.DataFrame:
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"Veri bulunamadı: {DATA_PATH}")
    df = pd.read_csv(DATA_PATH, low_memory=False)
    before = len(df)
    df = df.drop_duplicates(keep="first").reset_index(drop=True)  # sıra korunur
    print(f"Veri: {before} satır, {before - len(df)} tam tekrar çıkarıldı -> {len(df)}")
    unknown = set(df["Attack_type"]) - set(CLASSES)
    if unknown:
        raise ValueError(f"Eşlemede olmayan türler: {unknown}")
    return df


def split(df: pd.DataFrame, method: str) -> tuple[pd.Index, pd.Index, pd.Index]:
    """
    time  : Her türün kayıtları yakalama sırasıyla dizilidir (doğrulandı);
            ilk %70 eğitim, sonraki %10 doğrulama, son %20 test.
    random: Tabakalı rastgele bölme, aynı oranlar (karşılaştırma için).
    """
    if method == "random":
        rest, test = train_test_split(df.index, test_size=0.2, stratify=df["Attack_type"], random_state=RANDOM_STATE)
        train, val = train_test_split(rest, test_size=VAL_FRACTION / (TRAIN_FRACTION + VAL_FRACTION),
                                      stratify=df.loc[rest, "Attack_type"], random_state=RANDOM_STATE)
        return pd.Index(train), pd.Index(val), pd.Index(test)
    parts = {"train": [], "val": [], "test": []}
    for _, group in df.groupby("Attack_type", sort=False):
        a = int(len(group) * TRAIN_FRACTION)
        b = int(len(group) * (TRAIN_FRACTION + VAL_FRACTION))
        parts["train"].append(group.index[:a])
        parts["val"].append(group.index[a:b])
        parts["test"].append(group.index[b:])
    return tuple(p[0].append(p[1:]) for p in (parts["train"], parts["val"], parts["test"]))


def build_features(df: pd.DataFrame, policy: str) -> pd.DataFrame:
    drop = [c for c in FEATURE_POLICIES[policy] + LABEL_COLUMNS if c in df.columns]
    X = df.drop(columns=drop)
    for col in CATEGORICAL_COLUMNS:
        # '0', '0.0' ve boşluklu varyantlar aynı "yok" değeridir
        X[col] = X[col].astype(str).str.strip().replace({"0.0": "0", "": "0"})
    # Sayısal olmayan her sütun sayıya zorlanır (kayık satırlardan gelen metinler, dtype=str ile
    # okunmuş canlı veri, simülatörün yardımcı sütunları). Modele girmeyen sütunlar sonra elenir.
    for col in [c for c in X.columns if c not in CATEGORICAL_COLUMNS and not pd.api.types.is_numeric_dtype(X[c])]:
        X[col] = pd.to_numeric(X[col], errors="coerce")
    X = pd.get_dummies(X, columns=CATEGORICAL_COLUMNS, dtype=np.uint8)
    # Kategorik değerler saldırı içeriği taşıyabilir (ör. http.referer'da Shellshock metni);
    # XGBoost '[', ']' ve '<' içeren sütun adlarını kabul etmez.
    X.columns = [re.sub(r"[\[\]<>]", "_", str(c)) for c in X.columns]
    if X.columns.duplicated().any():
        raise ValueError("Sütun adı temizliği çakışma üretti; adları gözden geçirin.")
    return X.fillna(0).astype(np.float32)


# ------------------------------------------------------------------ yardımcılar

def sample_weights(y: pd.Series, mode: str) -> np.ndarray:
    w = np.clip(compute_sample_weight("balanced", y), None, MAX_CLASS_WEIGHT)
    if mode == "fixed":  # Normal'i cezalandırma: saldırı sınıflarının ortalama ağırlığını ver
        w[y.values == 0] = w[y.values != 0].mean()
    return w


INDISTINGUISHABLE_SHARE = 0.9


def relabel_uninformative(X: pd.DataFrame, y: pd.Series) -> tuple[pd.Series, dict, dict]:
    """
    Normal bir paketle birebir aynı özelliklere sahip saldırı paketlerini Normal yapar.
    Bir sınıfın %90'ından fazlası normalle aynıysa o sınıf yeniden etiketlenmez
    (sınıf tamamen kaybolurdu); "ayırt edilemez" olarak raporlanır.
    """
    signature = pd.util.hash_pandas_object(X.round(4), index=False)
    normal_signatures = set(signature[y.values == 0])
    ambiguous = (y.values != 0) & signature.isin(normal_signatures).values
    indistinguishable = {}
    for cls in np.unique(y.values[y.values != 0]):
        in_class = y.values == cls
        share = ambiguous[in_class].mean()
        if share > INDISTINGUISHABLE_SHARE:
            indistinguishable[CLASSES[cls]] = round(float(share), 4)
            ambiguous[in_class] = False
    counts = pd.Series(np.array(CLASSES)[y.values[ambiguous]]).value_counts().to_dict()
    y_new = y.copy()
    y_new[ambiguous] = 0
    return y_new, counts, indistinguishable


def decide(proba: np.ndarray, threshold: float | None) -> np.ndarray:
    """threshold None: en olası sınıf. Aksi hâlde P(Normal) >= t ise Normal, değilse en olası saldırı."""
    if threshold is None:
        return proba.argmax(1)
    attack = proba[:, 1:].argmax(1) + 1
    return np.where(proba[:, 0] >= threshold, 0, attack)


def fpr_and_detection(y_true: np.ndarray, pred: np.ndarray) -> tuple[float, float]:
    normal = y_true == 0
    return float(np.mean(pred[normal] != 0)), float(np.mean(pred[~normal] != 0))


def choose_threshold(y_val: np.ndarray, proba_val: np.ndarray) -> tuple[float, list]:
    curve, best = [], None
    for t in THRESHOLD_GRID:
        p = decide(proba_val, t)
        fpr, det = fpr_and_detection(y_val, p)
        f1 = f1_score(y_val, p, average="macro")
        curve.append({"t": t, "fpr": round(fpr, 4), "detection": round(det, 4), "macro_f1": round(f1, 4)})
        if fpr <= TARGET_FPR and (best is None or f1 > best[1]):
            best = (t, f1)
    if best is None:  # hedefe ulaşılamadıysa en düşük yanlış alarmlı eşik
        best = (min(curve, key=lambda c: c["fpr"])["t"], None)
    return best[0], curve


def packet_metrics(y_true: np.ndarray, pred: np.ndarray) -> dict:
    labels = list(range(len(CLASSES)))
    report = classification_report(y_true, pred, labels=labels, target_names=CLASSES, zero_division=0, output_dict=True)
    fam_true = [TYPE_TO_FAMILY[CLASSES[i]] for i in y_true]
    fam_pred = [TYPE_TO_FAMILY[CLASSES[i]] for i in pred]
    fam_report = classification_report(fam_true, fam_pred, labels=FAMILY_ORDER, zero_division=0, output_dict=True)
    fpr, det = fpr_and_detection(y_true, pred)
    return {
        "accuracy": round(accuracy_score(y_true, pred), 4),
        "macro_f1": round(f1_score(y_true, pred, average="macro"), 4),
        "family_accuracy": round(accuracy_score(fam_true, fam_pred), 4),
        "family_macro_f1": round(f1_score(fam_true, fam_pred, labels=FAMILY_ORDER, average="macro"), 4),
        "false_alarm_rate": round(fpr, 4),
        "attack_detection": round(det, 4),
        "per_class": {c: {"precision": round(report[c]["precision"], 4), "recall": round(report[c]["recall"], 4),
                          "f1": round(report[c]["f1-score"], 4), "support": int(report[c]["support"])} for c in CLASSES},
        "per_family": {f: {"precision": round(fam_report[f]["precision"], 4), "recall": round(fam_report[f]["recall"], 4),
                           "f1": round(fam_report[f]["f1-score"], 4), "support": int(fam_report[f]["support"])}
                       for f in FAMILY_ORDER},
        "confusion_matrix": confusion_matrix(y_true, pred, labels=labels).tolist(),
        "family_confusion_matrix": confusion_matrix(fam_true, fam_pred, labels=FAMILY_ORDER).tolist(),
    }


def flow_metrics(y_true: np.ndarray, pred: np.ndarray, flow_ids: np.ndarray) -> dict:
    """
    Bağlantı düzeyi: bir bağlantının paketlerinin çoğunluğu saldırı derse bağlantı saldırıdır;
    türü, saldırı diyen paketlerin en sık tahmin ettiği türdür. Analist paketleri değil olayları görür.
    """
    frame = pd.DataFrame({"flow": flow_ids, "y": y_true, "p": pred})
    rows = []
    for _, g in frame.groupby("flow", sort=False):
        truth = int(g["y"].mode().iloc[0])
        attack_votes = g["p"][g["p"] != 0]
        if len(attack_votes) * 2 >= len(g):
            predicted = int(attack_votes.mode().iloc[0])
        else:
            predicted = 0
        rows.append((truth, predicted))
    f = np.array(rows)
    fpr, det = fpr_and_detection(f[:, 0], f[:, 1])
    return {
        "flows": int(len(f)), "normal_flows": int(np.sum(f[:, 0] == 0)),
        "accuracy": round(accuracy_score(f[:, 0], f[:, 1]), 4),
        "macro_f1": round(f1_score(f[:, 0], f[:, 1], average="macro"), 4),
        "false_alarm_rate": round(fpr, 4), "attack_detection": round(det, 4),
    }


# ------------------------------------------------------------------ deney

def build_mixed(df: pd.DataFrame, stateful: pd.DataFrame, flow_ids: pd.Series):
    """
    Zaman bölmesinin her bölümü için o bölümün KENDİ satırlarından karışık bir dizi kurar ve
    özellikleri bu dizide (tek kayıt gibi, sıfırlamasız) yeniden çıkarır. Karışık satırlar
    asıl tabloya yeni indekslerle eklenir; asıl satırların indeksleri değişmez.
    """
    rng = np.random.default_rng(RANDOM_STATE)
    frames, feats, flows, mixes = [df], [stateful], [flow_ids], {}
    offset = len(df)
    for part, idx in zip(("train", "val", "test"), split(df, "time")):
        m = mixed_stream(df.loc[idx], rng).reset_index(drop=True)
        m.index += offset
        offset += len(m)
        f, fid = extract_dataframe(m, return_flow_ids=True)
        fid = f"mix_{part}|" + fid.str.split("|", n=1).str[1]
        frames.append(m)
        feats.append(f)
        flows.append(fid)
        mixes[part] = m.index
        print(f"  karışık {part}: {len(m):,} satır")
    return pd.concat(frames), pd.concat(feats), pd.concat(flows), mixes


def short_metrics(y_true: np.ndarray, pred: np.ndarray) -> dict:
    m = packet_metrics(y_true, pred)
    return {k: m[k] for k in ("accuracy", "macro_f1", "family_accuracy", "false_alarm_rate", "attack_detection")}


def run_experiment(df, stateful, flow_ids, base_index, mixes,
                   name, policy, split_method, extra, weighting, relabel, mixed):
    """df/stateful/flow_ids: asıl + karışık satırlar. base_index: asıl satırlar. mixes: karışık bölümler."""
    print(f"\n=== {name}  (alanlar: {policy}, bölme: {split_method}, ek: {extra}, ağırlık: {weighting}, "
          f"yeniden etiket: {relabel}, karışık eğitim: {mixed}) ===")
    X_all = build_features(df, policy)
    if extra == "content":
        X_all = pd.concat([X_all, stateful[CONTENT_ONLY].astype(np.float32)], axis=1)
    elif extra == "stateful":
        X_all = pd.concat([X_all, stateful.astype(np.float32)], axis=1)
    y_all = df["Attack_type"].map(CLASSES.index).astype(int)
    train_idx, val_idx, test_idx = split(df.loc[base_index], split_method)
    if mixed:
        train_idx = train_idx.append(mixes["train"])
        val_idx = mixes["val"]  # eşik, gerçek kullanıma benzeyen karışık doğrulamada seçilir

    X_train = X_all.loc[train_idx]
    constant = [c for c in X_train.columns if X_train[c].nunique() <= 1]
    X_train = X_train.drop(columns=constant)
    columns = list(X_train.columns)
    X_val, X_test = X_all.loc[val_idx, columns], X_all.loc[test_idx, columns]
    y_train = y_all.loc[train_idx]
    y_val, y_test = y_all.loc[val_idx].values, y_all.loc[test_idx].values

    relabeled, indistinguishable = {}, {}
    if relabel:
        y_train, relabeled, indistinguishable = relabel_uninformative(X_train, y_train)
        print(f"  Normal kabul edilen bilgisiz saldırı paketi: {sum(relabeled.values())} {relabeled}")
        if indistinguishable:
            print(f"  Normalden AYIRT EDİLEMEYEN sınıflar (yeniden etiketlenmedi): {indistinguishable}")

    model = XGBClassifier(
        objective="multi:softprob", num_class=len(CLASSES), n_estimators=300, max_depth=8,
        learning_rate=0.1, subsample=0.9, colsample_bytree=0.8, tree_method="hist",
        eval_metric="mlogloss", random_state=RANDOM_STATE, n_jobs=-1,
    )
    started = time.time()
    model.fit(X_train, y_train, sample_weight=sample_weights(y_train, weighting))
    train_seconds = round(time.time() - started, 1)

    proba_val, proba_test = model.predict_proba(X_val), model.predict_proba(X_test)
    threshold, curve = choose_threshold(y_val, proba_val)
    val_pred = decide(proba_val, threshold)
    test_pred = decide(proba_test, threshold)
    test_pred_argmax = decide(proba_test, None)

    val_fpr, val_det = fpr_and_detection(y_val, val_pred)
    result = {
        "name": name, "policy": policy, "split": split_method, "extra": extra, "mixed_training": mixed,
        "weighting": weighting, "relabel": relabel, "relabeled_counts": relabeled,
        "indistinguishable_classes": indistinguishable,
        "train_rows": int(len(X_train)), "val_rows": int(len(X_val)), "test_rows": int(len(X_test)),
        "feature_count": len(columns), "train_seconds": train_seconds,
        "threshold": threshold, "threshold_curve_val": curve,
        "val": {"macro_f1": round(f1_score(y_val, val_pred, average="macro"), 4),
                "false_alarm_rate": round(val_fpr, 4), "attack_detection": round(val_det, 4)},
        "test_packet": packet_metrics(y_test, test_pred),
        "test_packet_argmax": {k: v for k, v in packet_metrics(y_test, test_pred_argmax).items()
                               if k in ("accuracy", "macro_f1", "false_alarm_rate", "attack_detection")},
        "test_flow": flow_metrics(y_test, test_pred, flow_ids.loc[test_idx].values),
        "top_features_gain": [[f, round(v, 2)] for f, v in sorted(
            model.get_booster().get_score(importance_type="gain").items(), key=lambda kv: -kv[1])[:15]],
    }
    if split_method == "time":  # karışık diziler zaman bölmesinden kurulduğu için yalnız burada geçerli
        mv, mt = mixes["val"], mixes["test"]
        proba_mv = model.predict_proba(X_all.loc[mv, columns])
        proba_mt = model.predict_proba(X_all.loc[mt, columns])
        y_mv, y_mt = y_all.loc[mv].values, y_all.loc[mt].values
        tuned, tuned_curve = choose_threshold(y_mv, proba_mv)
        result["val_mixed"] = short_metrics(y_mv, decide(proba_mv, threshold))
        result["test_mixed"] = short_metrics(y_mt, decide(proba_mt, threshold))
        result["mixed_tuned"] = {
            "threshold": tuned, "threshold_curve": tuned_curve,
            "val": short_metrics(y_mv, decide(proba_mv, tuned)),
            "test": short_metrics(y_mt, decide(proba_mt, tuned)),
            "test_separate": short_metrics(y_test, decide(proba_test, tuned)),
            "test_mixed_flow": flow_metrics(y_mt, decide(proba_mt, tuned), flow_ids.loc[mt].values),
        }
        mtu = result["mixed_tuned"]
        print(f"  KARIŞIK (eşik karışık doğrulamada t={tuned}): doğrulama F1 {mtu['val']['macro_f1']} | "
              f"test F1 {mtu['test']['macro_f1']}, yanlış alarm %{100*mtu['test']['false_alarm_rate']:.1f}, "
              f"tespit %{100*mtu['test']['attack_detection']:.1f} | aynı eşikle ayrı test F1 "
              f"{mtu['test_separate']['macro_f1']}")
    tp, tf = result["test_packet"], result["test_flow"]
    print(f"  eşik t={threshold} (doğrulama: F1 {result['val']['macro_f1']}, yanlış alarm %{100*val_fpr:.1f})")
    print(f"  TEST paket : doğruluk {tp['accuracy']} | Macro F1 {tp['macro_f1']} | yanlış alarm %{100*tp['false_alarm_rate']:.1f} "
          f"| tespit %{100*tp['attack_detection']:.1f} | aile {tp['family_accuracy']}")
    print(f"  TEST bağlantı ({tf['flows']}): doğruluk {tf['accuracy']} | Macro F1 {tf['macro_f1']} | "
          f"yanlış alarm %{100*tf['false_alarm_rate']:.1f} | tespit %{100*tf['attack_detection']:.1f}")
    return result, model, columns, constant


def main() -> None:
    df = load_dataset()
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    trained_at = datetime.now(timezone.utc).isoformat()

    started = time.time()
    stateful, flow_ids = extract_dataframe(df, group_column="Attack_type", return_flow_ids=True)
    print(f"Durum takipli özellikler: {stateful.shape} ({time.time() - started:.1f} sn)")

    base_index = df.index
    df, stateful, flow_ids, mixes = build_mixed(df, stateful, flow_ids)
    print(f"Karışık diziler hazır ({time.time() - started:.1f} sn)")

    results, models = [], {}
    for spec in EXPERIMENTS:
        result, model, columns, constant = run_experiment(df, stateful, flow_ids, base_index, mixes, *spec)
        results.append(result)
        if result["name"] in SAVED_CANDIDATES:
            models[result["name"]] = (model, columns, constant, result)

    def bundle(name: str) -> dict:
        model, columns, constant, result = models[name]
        return {
            "model": model, "feature_columns": columns, "dropped_constant": constant, "classes": CLASSES,
            "policy": result["policy"], "extra": result["extra"],
            "threshold": result["mixed_tuned"]["threshold"],   # kullanımdaki eşik (karışık doğrulama)
            "threshold_separate_val": result["threshold"],      # ayrı kayıt doğrulamasındaki eşik
            "experiment": name, "version": MODEL_VERSION, "trained_at": trained_at,
        }

    (MODEL_DIR / "candidates").mkdir(exist_ok=True)
    for name in SAVED_CANDIDATES:
        joblib.dump(bundle(name), MODEL_DIR / "candidates" / f"{name}.pkl")

    # Ana model KARIŞIK DOĞRULAMA sonucuna göre seçilir (test'e bakılmaz)
    main_name = max(MAIN_CANDIDATES, key=lambda n: models[n][3]["mixed_tuned"]["val"]["macro_f1"])
    result = models[main_name][3]
    print(f"\nAna model (karışık doğrulama Macro F1'ine göre): {main_name}")
    joblib.dump(bundle(main_name), MODEL_DIR / "aegis_edge_xgb.pkl")
    metrics = {"version": MODEL_VERSION, "trained_at": trained_at, "dataset": "Edge-IIoTset (ML-EdgeIIoT-dataset.csv)",
               "classes": CLASSES, "families": FAMILY_ORDER, "experiment": main_name, **result}
    (MODEL_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")

    overview = []
    for r in results:
        overview.append({
            "name": r["name"], "feature_count": r["feature_count"], "threshold": r["threshold"],
            "relabeled": sum(r["relabeled_counts"].values()), "val": r["val"],
            "test_packet": {k: r["test_packet"][k] for k in ("accuracy", "macro_f1", "family_accuracy",
                                                             "false_alarm_rate", "attack_detection")},
            "test_packet_argmax": r["test_packet_argmax"], "test_flow": r["test_flow"],
            "mixed_training": r["mixed_training"], "val_mixed": r.get("val_mixed"), "test_mixed": r.get("test_mixed"),
            "mixed_tuned": ({k: v for k, v in r["mixed_tuned"].items() if k != "threshold_curve"}
                            if "mixed_tuned" in r else None),
            "per_class_recall": {c: r["test_packet"]["per_class"][c]["recall"] for c in CLASSES},
            "top_features_gain": r["top_features_gain"][:8],
        })
    (MODEL_DIR / "experiments.json").write_text(json.dumps(overview, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Kaydedildi: {MODEL_DIR}")


if __name__ == "__main__":
    main()
