"""
AEGIS — Edge-IIoTset canlı tahmin modülü.

Paketleri SIRAYLA işler: her paket önce bağlantı takipçisinden (features.py) geçer,
sonra eğitimdeki ana modelle (train.py, sürüm 3.2) sınıflandırılır. Simülatör ve
ileride backend bu sınıfı kullanır; eğitimdekiyle aynı özellik hesabı garanti edilir.

Kullanım:
    p = EdgePredictor()
    sonuc = p.predict_packet(satir_sozlugu)          # tek paket (canlı)
    sonuclar = p.predict_frame(dataframe)            # çok paket (toplu, sırayla)
"""

from __future__ import annotations

import ipaddress
from functools import lru_cache

import joblib
import numpy as np
import pandas as pd

from edge_mapping import CLASSES, FAMILIES, TYPE_TO_FAMILY
from features import FEATURE_NAMES, StatefulFeatureExtractor, evidence_of
from train import MODEL_DIR, build_features, decide

MODEL_PATH = MODEL_DIR / "aegis_edge_xgb.pkl"

# Ajanların ve backend'in ihtiyaç duyacağı ağ bağlamı (modele GİRMEZ)
CONTEXT_FIELDS = {
    "src_ip": "ip.src_host", "dst_ip": "ip.dst_host",
    "src_port": "tcp.srcport", "dst_port": "tcp.dstport", "udp_port": "udp.port",
}


@lru_cache(maxsize=1)
def load_bundle() -> dict:
    if not MODEL_PATH.exists():
        raise FileNotFoundError(f"Model bulunamadı: {MODEL_PATH}. Önce 'python train.py' çalıştırın.")
    bundle = joblib.load(MODEL_PATH)
    if bundle.get("classes") != CLASSES:
        raise ValueError("Model dosyasındaki sınıf listesi edge_mapping.py ile uyuşmuyor; modeli yeniden eğitin.")
    return bundle


def _context_value(field: str, value) -> str | None:
    """
    Bağlam alanı: IP alanları geçerli bir IP, port alanları 0-65535 sayı olmalı; değilse None.
    Veri setinde kayık satırlar var (ör. port alanında '_googlecast._tcp.local'); backend bu
    biçimleri reddettiği için temizlik kaynakta yapılır, böylece paket yine de işlenir.
    """
    s = _clean(value)
    if s is None:
        return None
    if field.endswith("_ip"):
        try:
            return str(ipaddress.ip_address(s))
        except ValueError:
            return None
    return s if s.isdigit() and int(s) <= 65535 else None


def _clean(value) -> str | None:
    s = "" if value is None else str(value).strip()
    if s in ("", "0", "0.0", "nan"):
        return None
    if s.endswith(".0") and s[:-2].isdigit():  # veride portlar "80.0" biçiminde
        return s[:-2]
    return s


class EdgePredictor:
    def __init__(self) -> None:
        bundle = load_bundle()
        self.model = bundle["model"]
        self.columns = bundle["feature_columns"]
        self.threshold = bundle["threshold"]
        self.version = bundle["version"]
        self.extractor = StatefulFeatureExtractor()

    def reset(self) -> None:
        self.extractor.reset()

    def _matrix(self, frame: pd.DataFrame, stateful: pd.DataFrame) -> pd.DataFrame:
        X = pd.concat([build_features(frame, "strict"), stateful.astype(np.float32)], axis=1)
        return X.reindex(columns=self.columns, fill_value=0).astype(np.float32)

    def _result(self, proba: np.ndarray, label: int, row: dict, flow_key, feats: dict) -> dict:
        attack_type = CLASSES[label]
        family = TYPE_TO_FAMILY[attack_type]
        return {
            "prediction": attack_type,
            "family": family,
            "family_label": FAMILIES[family]["label"],
            "is_attack": label != 0,
            "confidence": round(float(proba[label]), 4),
            "probabilities": {c: round(float(p), 4) for c, p in zip(CLASSES, proba)},
            "context": {k: _context_value(k, row.get(src)) for k, src in CONTEXT_FIELDS.items()},
            "flow_id": "|".join(map(str, flow_key)) if flow_key else None,
            "evidence": evidence_of(feats),  # sabit etiketler; ham içerik DEĞİL
            "model_version": self.version,
        }

    def predict_packet(self, row: dict) -> dict:
        """Tek paketi bağlantı durumunu güncelleyerek sınıflandırır."""
        feats = self.extractor.process_packet(row)
        stateful = pd.DataFrame([feats], columns=FEATURE_NAMES)
        frame = pd.DataFrame([row])
        proba = self.model.predict_proba(self._matrix(frame, stateful))[0]
        label = int(decide(proba[None, :], self.threshold)[0])
        return self._result(proba, label, row, self.extractor.last_flow_key, feats)

    def predict_frame(self, frame: pd.DataFrame) -> list[dict]:
        """Çok sayıda paketi SIRAYLA işler (durum korunur), modeli toplu çalıştırır."""
        records, keys = [], []
        rows = frame.to_dict("records")
        for row in rows:
            records.append(self.extractor.process_packet(row))
            keys.append(self.extractor.last_flow_key)
        stateful = pd.DataFrame.from_records(records, index=frame.index, columns=FEATURE_NAMES)
        proba = self.model.predict_proba(self._matrix(frame, stateful))
        labels = decide(proba, self.threshold)
        return [self._result(p, int(l), r, k, f) for p, l, r, k, f in zip(proba, labels, rows, keys, records)]
