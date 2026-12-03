"""
Olay kuralı ayarı ve değerlendirmesi (G3.2).

Üç senaryo kullanılır:
  AYAR          scenario_tune.csv    (tohum 7)   -> kural yalnızca burada seçilir
  KAPALI TEST   scenario_holdout.csv (tohum 99)  -> RAPORLANAN sonuç; kural burada seçilmez
  GÖRÜLMÜŞ      scenario_mixed.csv   (tohum 42)  -> ek bilgi; aşağıdaki geçmiş yüzünden "temiz" değil
(hepsi ml/data/edge_iiotset/ altında; üretim: python scenario.py --seed N --out ...)

Tasarım geçmişi (dürüstlük notu): scenario_mixed.csv sonuçları üç tasarım için görüldü
  1) hedef = varış adresi (saldırganı da hedef sayıyordu, hatalı),
  2) hedef = envanterdeki korunan taraf (ardışık ataklar tek olayda birleşti),
  3) (hedef, karşı taraf) çifti (şu anki).
Tasarım değişikliğine kısmen bu sonuçlara bakılarak karar verildiği için son tasarım ayrı bir
senaryoda (scenario_holdout.csv) ölçülür. Bu senaryo da tamamen bağımsız DEĞİLDİR: ilk ölçümden
sonra incelendi, scenario.py'deki aralık hatası düzeltilip yeniden üretildi ve yeniden ölçüldü;
ayrıca scenario_mixed.csv ile kaynak satırı paylaşır (incident_evaluation.json: shared_source_rows).

Ölçütler (her olay için, paketlerin veri seti etiketine göre)
  * Yanlış olay: paketlerinin yarısından azı gerçekten saldırı olan olay.
  * Bir atak "tespit edildi" = ailesi doğru olan bir olayın ANA atağıdır (olaydaki paketlerin en
    çoğu o ataktan). Başka bir olaya karışıp ana atak olamayan atak ayrıca tespit sayılmaz;
    böylece birçok atağı tek olayda birleştiren kural ödüllendirilmez.
  * Yalnızca bağımsız ataklar (paketlerinin çoğu eğitim dosyasında OLMAYAN) tespitte sayılır.
  * Gecikme: atağın ilk paketinden olayın açıldığı pakete kadar geçen paket sayısı.

ÖNCEDEN BELİRLENEN SEÇİM KURALI (sonuçlar görülmeden yazıldı, 2026-11-25)
  1. Ayar senaryosunda saatte en fazla 6 yanlış olay (yarım saatlik senaryoda <= 3).
  2. Bunlar arasında en çok atağı tespit eden kural.
  3. Eşitlikte: daha az yanlış olay/saat, sonra daha kısa medyan gecikme, sonra daha basit kural
     (daha az şart: kanıt "none" < "any" < "content", güven eşiği küçük olan).
  Hiçbir kural 1'i sağlamazsa: yanlış olay/saati en düşük olan seçilir ve bu açıkça raporlanır.

Çalıştırma:  python incident_eval.py              (ayar + değerlendirme)
Çıktı      :  ml/models/edge/incident_rule.json, ml/models/edge/incident_evaluation.json
"""

import itertools
import json
import time
from collections import Counter

import joblib
import numpy as np
import pandas as pd

from edge_mapping import TYPE_TO_FAMILY
from incidents import IncidentEngine, IncidentRule
from predict import EdgePredictor
from scenario import OUT_PATH as EVAL_PATH
from simulator import load_scenario
from train import MODEL_DIR

TUNE_PATH = EVAL_PATH.with_name("scenario_tune.csv")
HOLDOUT_PATH = EVAL_PATH.with_name("scenario_holdout.csv")
RULE_PATH = MODEL_DIR / "incident_rule.json"
REPORT_PATH = MODEL_DIR / "incident_evaluation.json"
MAX_FALSE_PER_HOUR = 6.0

GRID = {
    "min_packets": [3, 5, 10, 20],
    "evidence": ["none", "any", "content"],
    "min_confidence": [0.0, 0.6, 0.8],
    "warmup": [0.0, 60.0, 120.0],
    "idle_close": [15.0, 30.0, 60.0],
    "window": [30.0, 60.0],
}
EVIDENCE_ORDER = {"none": 0, "any": 1, "content": 2}


def predictions(path):
    """Senaryoyu bir kez modelden geçirir; model sürümüne göre önbelleğe alır."""
    df = load_scenario(path, None)
    predictor = EdgePredictor()
    cache = path.with_suffix(f".preds-{predictor.version}.pkl")
    if cache.exists():
        return df, joblib.load(cache)
    preds = []
    for start in range(0, len(df), 5000):
        preds.extend(predictor.predict_frame(df.iloc[start:start + 5000]))
    joblib.dump(preds, cache)
    return df, preds


def run(df, preds, rule: IncidentRule) -> dict:
    engine = IncidentEngine(rule)
    assigned = np.full(len(df), -1, dtype=np.int64)   # paket -> olay sırası
    opened_at = {}
    ids = {}
    times = df["sim_time"].values
    for i, (p, t) in enumerate(zip(preds, times)):
        for kind, inc in engine.process(p, t):
            if kind in ("opened", "updated") and inc.last_seen == t:
                idx = ids.setdefault(inc.id, len(ids))
                assigned[i] = idx
                if kind == "opened":
                    opened_at[idx] = i
    engine.finish(times[-1])

    truth = df["Attack_type"].values
    burst = df["burst_id"].values
    segment = df["segment"].values
    seq = df["seq"].values
    attack_rows = segment == "attack"
    bursts = df[attack_rows].groupby("burst_id").agg(type=("burst_type", "first"), start=("seq", "min"),
                                                       share=("in_training", "mean"))
    independent = set(bursts.index[bursts.share < 0.5])

    incidents = []
    member = np.where(assigned >= 0)[0]
    groups = pd.Series(member).groupby(assigned[member]).apply(lambda s: s.values) if len(member) else {}
    for idx in range(len(ids)):
        rows = groups[idx]
        fam = Counter(preds[r]["family"] for r in rows).most_common(1)[0][0]
        is_true = truth[rows] != "Normal"
        true_rows = rows[is_true & attack_rows[rows]]
        main_burst = Counter(burst[true_rows]).most_common(1)[0][0] if len(true_rows) else None
        true_family = TYPE_TO_FAMILY[bursts.loc[main_burst, "type"]] if main_burst is not None else None
        incidents.append({"packets": len(rows), "attack_share": float(is_true.mean()), "family": fam,
                          "main_burst": main_burst, "family_ok": fam == true_family,
                          "open_seq": int(seq[opened_at[idx]]),
                          "bursts_inside": int(len(set(burst[true_rows])))})

    false = [x for x in incidents if x["attack_share"] < 0.5]
    hours = (times[-1] - times[0]) / 3600
    detected, delays = {}, []
    for x in incidents:
        b = x["main_burst"]
        if x["attack_share"] >= 0.5 and x["family_ok"] and b in independent and b not in detected:
            detected[b] = x
            delays.append(x["open_seq"] - int(bursts.loc[b, "start"]))
    per_type = {t: f"{sum(b in detected for b in g.index if b in independent)}/{sum(b in independent for b in g.index)}"
                for t, g in bursts.groupby("type")}
    true_inc = [x for x in incidents if x["attack_share"] >= 0.5]
    return {
        "rule": rule.to_dict(),
        "incidents": len(incidents), "false_incidents": len(false),
        "false_per_hour": round(len(false) / hours, 2),
        "independent_bursts": len(independent), "detected_bursts": len(detected),
        "median_delay_packets": float(np.median(delays)) if delays else None,
        "true_incidents_family_ok": round(np.mean([x["family_ok"] for x in true_inc]), 4) if true_inc else None,
        "mean_bursts_per_true_incident": round(np.mean([x["bursts_inside"] for x in true_inc]), 2) if true_inc else None,
        "per_type_detected": per_type,
    }


def choose(results: list[dict]) -> tuple[dict, str]:
    def simplicity(r):
        return (EVIDENCE_ORDER[r["rule"]["evidence"]], r["rule"]["min_confidence"])
    ok = [r for r in results if r["false_per_hour"] <= MAX_FALSE_PER_HOUR]
    if ok:
        best = min(ok, key=lambda r: (-r["detected_bursts"], r["false_per_hour"],
                                      r["median_delay_packets"] if r["median_delay_packets"] is not None else 1e9,
                                      simplicity(r)))
        return best, f"saatte <= {MAX_FALSE_PER_HOUR} yanlış olay olanlar arasında en çok atağı tespit eden"
    best = min(results, key=lambda r: (r["false_per_hour"], -r["detected_bursts"]))
    return best, f"HİÇBİR KURAL saatte <= {MAX_FALSE_PER_HOUR} yanlış olayı sağlamadı; yanlış olayı en düşük olan"


def main() -> None:
    started = time.time()
    tune_df, tune_preds = predictions(TUNE_PATH)
    shared = len(set(tune_df["source_row"]) & set(load_scenario(EVAL_PATH, None)["source_row"]))
    print(f"Ayar senaryosu: {len(tune_df):,} paket (değerlendirme senaryosuyla ortak kaynak satırı: {shared:,})")

    keys = list(GRID)
    results = []
    for values in itertools.product(*GRID.values()):
        results.append(run(tune_df, tune_preds, IncidentRule(**dict(zip(keys, values)))))
    print(f"{len(results)} kural denendi ({time.time() - started:.0f} sn)")
    best, reason = choose(results)
    rule = IncidentRule(**best["rule"])
    print(f"SEÇİLEN ({reason}): {rule.to_dict()}")
    print(f"  ayar: yanlış olay/saat {best['false_per_hour']} | atak {best['detected_bursts']}/{best['independent_bursts']} "
          f"| medyan gecikme {best['median_delay_packets']}")

    # Karşılaştırma için G2'deki eski kurala en yakın hâl (ısınmasız, kanıtsız, N=3, 60 sn)
    baseline = IncidentRule(window=60, min_packets=3, evidence="none", min_confidence=0.0, warmup=0, idle_close=60)
    hold_df, hold_preds = predictions(HOLDOUT_PATH)
    eval_df, eval_preds = predictions(EVAL_PATH)
    overlap = {name: len(set(hold_df["source_row"]) & set(other["source_row"]))
               for name, other in (("tune", tune_df), ("mixed", eval_df))}
    print(f"Kapalı test senaryosu: {len(hold_df):,} paket (ortak kaynak satırı: ayar {overlap['tune']:,}, "
          f"görülmüş {overlap['mixed']:,})")
    final = run(hold_df, hold_preds, rule)
    base = run(hold_df, hold_preds, baseline)
    seen = run(eval_df, eval_preds, rule)
    for name, r in (("KAPALI TEST (seçilen kural)", final), ("KAPALI TEST (ısınmasız temel kural)", base),
                    ("GÖRÜLMÜŞ senaryo (seçilen kural; temiz değil)", seen)):
        print(f"{name}: olay {r['incidents']} | yanlış olay/saat {r['false_per_hour']} | "
              f"atak {r['detected_bursts']}/{r['independent_bursts']} | medyan gecikme {r['median_delay_packets']} | "
              f"aile doğru {r['true_incidents_family_ok']} | olay başına atak {r['mean_bursts_per_true_incident']}")
        print("   tür bazında:", r["per_type_detected"])

    RULE_PATH.write_text(json.dumps({"rule": rule.to_dict(), "reason": reason, "chosen_on": TUNE_PATH.name,
                                     "model_version": EdgePredictor().version}, indent=2, ensure_ascii=False),
                         encoding="utf-8")
    top = sorted(results, key=lambda r: (-r["detected_bursts"], r["false_per_hour"]))
    REPORT_PATH.write_text(json.dumps({
        "selection_rule": f"ayarda yanlış olay/saat <= {MAX_FALSE_PER_HOUR}, sonra en çok tespit",
        "grouping": "(hedef, karşı taraf); hedef envanterdeki korunan taraf",
        "tune_scenario": TUNE_PATH.name, "holdout_scenario": HOLDOUT_PATH.name, "seen_scenario": EVAL_PATH.name,
        "shared_source_rows": {"tune_vs_seen": shared, "holdout_vs_tune": overlap["tune"],
                               "holdout_vs_seen": overlap["mixed"]},
        "chosen": best, "reason": reason, "holdout": final, "holdout_baseline": base,
        "seen_scenario_not_clean": seen,
        "pareto_tune": [r for r in top if r["false_per_hour"] <= 30][:40],
    }, indent=2, ensure_ascii=False, default=float), encoding="utf-8")
    print(f"Kaydedildi: {RULE_PATH.name}, {REPORT_PATH.name} ({time.time() - started:.0f} sn)")


if __name__ == "__main__":
    main()
