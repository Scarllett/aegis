"""
AEGIS — Edge-IIoTset trafik simülatörü (G2).

İki mod:
  --dry-run  Senaryoyu backend'e göndermeden modelden geçirir ve ÖLÇER:
             paket düzeyi metrikler + olay motoru (incidents.py, kural incident_rule.json).
             Yalnızca eğitimde bulunmayan satırlar paket ölçümüne girer.
  (varsayılan) Canlı mod: paketleri --rate hızında backend'e gönderir.
             Olay motoru zamanı paketin VARIŞ anından alır; kuru çalıştırmayla aynı
             davranış için senaryo hızıyla (20 paket/sn) çalıştırın: --rate 20

Önce senaryo üretin:  python scenario.py
Kuru çalıştırma    :  python simulator.py --dry-run
Canlı              :  python simulator.py --rate 20 --limit 2000
"""

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from edge_mapping import AUTHORS_DROP, LABEL_COLUMNS, TYPE_TO_FAMILY
from incidents import IncidentRule
from predict import EdgePredictor
from scenario import OUT_PATH as SCENARIO_PATH
from train import MODEL_DIR

API_URL = "http://127.0.0.1:8000/api/alert"
SCENARIO_COLUMNS = ["segment", "burst_id", "burst_type", "source_row", "seq", "sim_time", "in_training"]
RULE_PATH = MODEL_DIR / "incident_rule.json"
RETRY_DELAYS = (1, 2, 4, 8)


# ------------------------------------------------------------------ ortak

def load_scenario(path: Path, limit: int | None) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Senaryo yok: {path}. Önce 'python scenario.py' çalıştırın.")
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df["sim_time"] = df["sim_time"].astype(float)
    df["burst_id"] = df["burst_id"].astype(int)
    df["seq"] = df["seq"].astype(int)  # metin kalırsa min/max alfabetik olur
    df["in_training"] = df["in_training"].map({"True": True, "False": False})
    return df.head(limit) if limit else df


def packet_fields(row: dict) -> dict:
    """Backend'e ve panele gidecek düz paket alanları (kimlik/zaman/ham içerik hariç)."""
    skip = set(AUTHORS_DROP) | set(LABEL_COLUMNS) | set(SCENARIO_COLUMNS)
    fields = {}
    for key, value in row.items():
        if key in skip:
            continue
        s = str(value).strip()
        try:
            fields[key] = float(s)
        except ValueError:
            fields[key] = s[:64]
    return fields


# ------------------------------------------------------------------ kuru çalıştırma

def load_rule() -> IncidentRule:
    """incident_eval.py'nin ayar senaryosunda seçtiği kural; yoksa varsayılan."""
    if RULE_PATH.exists():
        return IncidentRule(**json.loads(RULE_PATH.read_text(encoding="utf-8"))["rule"])
    print("UYARI: incident_rule.json yok (python incident_eval.py); varsayılan olay kuralı kullanılıyor.")
    return IncidentRule()


def dry_run(df: pd.DataFrame, report_path: Path) -> None:
    from incident_eval import run as incident_run  # döngüsel içe aktarmayı önlemek için burada
    rule = load_rule()
    predictor = EdgePredictor()
    started = time.time()
    preds = []
    for start in range(0, len(df), 5000):
        preds.extend(predictor.predict_frame(df.iloc[start:start + 5000]))
        print(f"  tahmin: {min(start + 5000, len(df)):,}/{len(df):,} ({time.time() - started:.0f} sn)")

    pred_type = np.array([p["prediction"] for p in preds])
    pred_family = np.array([p["family"] for p in preds])
    true_type = df["Attack_type"].values
    true_family = np.array([TYPE_TO_FAMILY[t] for t in true_type])
    keep = ~df["in_training"].values
    normal = keep & (true_type == "Normal")
    attack = keep & (true_type != "Normal")

    per_type = {}
    for t in sorted(set(true_type[attack])):
        m = attack & (true_type == t)
        per_type[t] = {
            "packets": int(m.sum()),
            "detected": round(float(np.mean(pred_type[m] != "Normal")), 4),
            "correct_type": round(float(np.mean(pred_type[m] == t)), 4),
            "correct_family": round(float(np.mean(pred_family[m] == TYPE_TO_FAMILY[t])), 4),
        }
    report = {
        "scenario": str(SCENARIO_PATH.name), "packets": int(len(df)), "scored_packets": int(keep.sum()),
        "sim_minutes": round(df["sim_time"].max() / 60, 1),
        "packet_level": {
            "false_alarm_rate": round(float(np.mean(pred_type[normal] != "Normal")), 4),
            "attack_detection": round(float(np.mean(pred_type[attack] != "Normal")), 4),
            "correct_type_on_attacks": round(float(np.mean(pred_type[attack] == true_type[attack])), 4),
            "correct_family_on_attacks": round(float(np.mean(pred_family[attack] == true_family[attack])), 4),
            "per_type": per_type,
        },
        "incident_rule": rule.to_dict(),
        "incidents": incident_run(df, preds, rule),
        "prediction_seconds": round(time.time() - started, 1),
    }
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    pl = report["packet_level"]
    print(f"\nPaket düzeyi (bağımsız {report['scored_packets']:,} paket): yanlış alarm %{100*pl['false_alarm_rate']:.1f} | "
          f"tespit %{100*pl['attack_detection']:.1f} | doğru tür %{100*pl['correct_type_on_attacks']:.1f} | "
          f"doğru aile %{100*pl['correct_family_on_attacks']:.1f}")
    print("Tür bazında (tespit / doğru tür / doğru aile):")
    for t, v in per_type.items():
        print(f"  {t:22s} {v['packets']:>6} paket  %{100*v['detected']:5.1f} / %{100*v['correct_type']:5.1f} / %{100*v['correct_family']:5.1f}")
    inc = report["incidents"]
    print(f"\nOlay motoru (kural: {rule.to_dict()}):")
    print(f"  olay {inc['incidents']} | yanlış olay/saat {inc['false_per_hour']} | "
          f"atak tespiti {inc['detected_bursts']}/{inc['independent_bursts']} | medyan gecikme {inc['median_delay_packets']} paket")
    print("  tür bazında:", inc["per_type_detected"])
    print(f"\nRapor: {report_path}")


# ------------------------------------------------------------------ canlı mod

def send_with_retry(url: str, payload: dict):
    for attempt, delay in enumerate((0, *RETRY_DELAYS)):
        if delay:
            print(f"  ↻ {delay} sn sonra yeniden deneniyor ({attempt}/{len(RETRY_DELAYS)})...")
            time.sleep(delay)
        try:
            response = requests.post(url, json=payload, timeout=10)
        except requests.RequestException as error:
            print("  Bağlantı hatası:", error.__class__.__name__)
            continue
        if response.status_code >= 500:
            continue
        return response
    return None


def live(df: pd.DataFrame, url: str, rate: float) -> None:
    predictor = EdgePredictor()
    print(f"Canlı simülasyon: {len(df):,} paket, {rate} paket/sn -> {url}")
    warned = False
    for row in df.to_dict("records"):
        started = time.time()
        pred = predictor.predict_packet(row)
        payload = {
            "features": packet_fields(row),
            "prediction": pred["prediction"], "family": pred["family"],
            "confidence": pred["confidence"], "probabilities": pred["probabilities"],
            "actual_label": row["Attack_type"], "model_version": pred["model_version"],
            "context": pred["context"], "flow_id": pred["flow_id"], "evidence": pred["evidence"],
        }
        response = send_with_retry(url, payload)
        if response is None:
            print("Backend'e ulaşılamadı, simülasyon durduruluyor.")
            break
        if response.status_code == 422 and not warned:
            print("UYARI: Backend paketi reddetti (422):", response.text[:200])
            warned = True
        if pred["is_attack"]:
            print(f"[{row['sim_time']:>8}s] {pred['prediction']:<22} ({pred['family_label']}) "
                  f"güven {pred['confidence']:.2f} | gerçek {row['Attack_type']} | HTTP {response.status_code}")
        time.sleep(max(0.0, 1 / rate - (time.time() - started)))
    print("Simülasyon tamamlandı.")


def main() -> None:
    ap = argparse.ArgumentParser(description="AEGIS Edge-IIoTset simülatörü")
    ap.add_argument("--dry-run", action="store_true", help="backend'e göndermeden ölç")
    ap.add_argument("--scenario", type=Path, default=SCENARIO_PATH)
    ap.add_argument("--limit", type=int, default=0, help="ilk N paket (0 = tümü)")
    ap.add_argument("--rate", type=float, default=10.0, help="canlı modda paket/saniye")
    ap.add_argument("--url", default=API_URL)
    ap.add_argument("--report", type=Path, default=MODEL_DIR / "scenario_evaluation.json")
    args = ap.parse_args()
    df = load_scenario(args.scenario, args.limit or None)
    if args.dry_run:
        dry_run(df, args.report)
    else:
        live(df, args.url, args.rate)


if __name__ == "__main__":
    main()
