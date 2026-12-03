"""
Karışık trafik senaryosu üretici (G2).

Eğitimde kullanılmayan büyük dosyadan (DNN-EdgeIIoT-dataset.csv; eğitimle aynı test ortamı) normal trafik akışı alır ve
arasına 14 saldırı türünden gerçek saldırı ATAKLARI yerleştirir. Atak sürerken
normal trafik de akmaya devam eder (paketler iç içe geçer). Her atak, kendi
kaydından ARDIŞIK paketlerden oluşur; böylece bağlantılar anlamlı kalır.

Eğitim dosyasında (ML-EdgeIIoT-dataset.csv) birebir bulunan satırlar "in_training"
olarak işaretlenir: senaryoda kullanılabilirler (demo), ama ölçümlerde hariç tutulurlar.

Çalıştırma:  python scenario.py            (varsayılanlar ~35 dk'lık senaryo)
Çıktı      :  ml/data/edge_iiotset/scenario_mixed.csv  (değerlendirme senaryosu, tohum 42)
Ayar       :  python scenario.py --seed 7 --out ../data/edge_iiotset/scenario_tune.csv
              (olay kuralı yalnızca bu ikinci senaryoda ayarlanır; bkz. incident_eval.py)
Son test   :  python scenario.py --seed 20261204 --out ../data/edge_iiotset/scenario_final.csv \\
                --exclude-from ../data/edge_iiotset/scenario_mixed.csv ../data/edge_iiotset/scenario_tune.csv \\
                ../data/edge_iiotset/scenario_holdout.csv
              (önceki üç senaryoyla HİÇ ortak satırı olmayan senaryo; bkz. incident_eval.py --final)
"""

import argparse
import hashlib
import time
from pathlib import Path

import numpy as np
import pandas as pd

from edge_mapping import CLASSES
from mixing import interleave  # eğitimdeki karışık dizilerle aynı birleştirme
from train import DATA_PATH as ML_PATH, ML_DIR

DNN_PATH = ML_DIR / "data" / "edge_iiotset" / "DNN-EdgeIIoT-dataset.csv"
OUT_PATH = ML_DIR / "data" / "edge_iiotset" / "scenario_mixed.csv"
ATTACKS = [c for c in CLASSES if c != "Normal"]


def row_hashes(frame: pd.DataFrame) -> np.ndarray:
    joined = frame.astype(str).agg("\x1f".join, axis=1)
    return joined.map(lambda s: hashlib.md5(s.encode("utf-8")).hexdigest()).values


def block_ranges() -> dict:
    """DNN dosyasında her tür ardışık tek bir bloktur (doğrulandı); blok sınırlarını bulur."""
    labels = pd.read_csv(DNN_PATH, usecols=["Attack_type"], dtype=str)["Attack_type"]
    change = labels.ne(labels.shift()).cumsum()
    ranges = {}
    for _, g in labels.groupby(change):
        name = g.iloc[0]
        if name in ranges:
            raise ValueError(f"{name} birden fazla blokta; senaryo varsayımı bozuldu.")
        ranges[name] = (int(g.index[0]), int(g.index[-1]) + 1)
    return ranges


MIN_FREE_BURST = 30   # dışlama yüzünden kısaltılan atağın en az uzunluğu
FREE_TRIES = 500


def plan(ranges: dict, rng: np.random.Generator, bursts_per_type: int, burst_len: tuple,
         normal_total: int, normal_seg: tuple, blocked: np.ndarray | None = None) -> tuple[list, list, list]:
    """
    Hangi satır aralıklarının kullanılacağını seçer. blocked verilirse (DNN satırı başına True/False)
    seçilen aralıklar bu satırlara hiç dokunmaz; önceki senaryolarla ortak satır kalmaz.
    Dönüş: (ataklar, normal parçalar, yerleştirilemeyen ataklar).
    """
    free_prefix = None
    if blocked is not None:
        free_prefix = np.concatenate([[0], np.cumsum(blocked)])  # aralıktaki engelli satır sayısı O(1)

    def is_free(s: int, e: int) -> bool:
        return free_prefix is None or free_prefix[e] - free_prefix[s] == 0

    def pick(lo: int, hi_start: int, length: int):
        for _ in range(FREE_TRIES if free_prefix is not None else 1):
            s = int(rng.integers(lo, max(hi_start, lo + 1)))
            if is_free(s, s + length):
                return s
        return None

    bursts, skipped = [], []
    for attack in ATTACKS:
        start, end = ranges[attack]
        size = end - start
        n = bursts_per_type
        lengths = rng.integers(burst_len[0], burst_len[1] + 1, n)
        lengths = np.minimum(lengths, max(size // n - 1, 10))
        slots = np.linspace(start, end, n + 1).astype(int)  # bloğu n dilime böl, her dilimden bir atak
        for i, length in enumerate(lengths):
            length = int(length)
            s = pick(slots[i], slots[i + 1] - length, length)
            while s is None and length > MIN_FREE_BURST:  # boş yer yoksa kısalt
                length = max(MIN_FREE_BURST, length // 2)
                s = pick(slots[i], slots[i + 1] - length, length)
            if s is None:
                skipped.append({"type": attack, "slot": i})
                continue
            bursts.append({"type": attack, "start": s, "end": s + length})
    normals = []
    n_start, n_end = ranges["Normal"]
    taken = 0
    while taken < normal_total:
        length = int(rng.integers(normal_seg[0], normal_seg[1] + 1))
        s = pick(n_start, n_end - length, length)
        if s is None:
            raise ValueError("Önceki senaryolarla çakışmayan normal trafik bulunamadı.")
        normals.append({"start": s, "end": s + length})
        taken += length
    return bursts, normals, skipped


def read_ranges(ranges: list[dict]) -> dict:
    wanted = np.zeros(0, dtype=np.int64)
    for r in ranges:
        wanted = np.concatenate([wanted, np.arange(r["start"], r["end"])])
    wanted_set = set(wanted.tolist())
    parts = []
    for chunk in pd.read_csv(DNN_PATH, dtype=str, keep_default_na=False, chunksize=200_000):
        mask = chunk.index.isin(wanted_set)
        if mask.any():
            parts.append(chunk[mask])
    frame = pd.concat(parts)
    return {r_id: frame.loc[r["start"]:r["end"] - 1] for r_id, r in enumerate(ranges)}


def main() -> None:
    ap = argparse.ArgumentParser(description="AEGIS karışık trafik senaryosu")
    ap.add_argument("--bursts-per-type", type=int, default=4)
    ap.add_argument("--burst-min", type=int, default=60)
    ap.add_argument("--burst-max", type=int, default=250)
    ap.add_argument("--normal-total", type=int, default=30_000)
    ap.add_argument("--rate", type=float, default=20.0, help="paket/saniye (simülasyon zamanı)")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=OUT_PATH,
                    help="çıktı dosyası (ör. olay kuralı ayarı için farklı tohumlu ikinci senaryo)")
    ap.add_argument("--exclude-from", type=Path, nargs="*", default=[],
                    help="bu senaryo dosyalarındaki DNN satırları (source_row) hiç kullanılmaz")
    args = ap.parse_args()
    rng = np.random.default_rng(args.seed)
    started = time.time()

    ranges = block_ranges()
    blocked = None
    if args.exclude_from:
        total_rows = max(e for _, e in ranges.values())
        blocked = np.zeros(total_rows, dtype=bool)
        for path in args.exclude_from:
            blocked[pd.read_csv(path, usecols=["source_row"])["source_row"].astype(int).values] = True
        print(f"Dışlanan DNN satırı: {int(blocked.sum()):,} ({len(args.exclude_from)} senaryodan)")
    bursts, normals, skipped = plan(ranges, rng, args.bursts_per_type, (args.burst_min, args.burst_max),
                                    args.normal_total, (400, 1500), blocked)
    if skipped:
        print(f"UYARI: önceki senaryolar yüzünden yer kalmadığı için yerleştirilemeyen atak: "
              f"{pd.Series([s['type'] for s in skipped]).value_counts().to_dict()}")
    print(f"{len(bursts)} saldırı atağı, {len(normals)} normal parça seçildi; satırlar okunuyor...")
    burst_rows = read_ranges(bursts)
    normal_rows = read_ranges(normals)

    normal_stream = pd.concat(list(normal_rows.values()))
    order = rng.permutation(len(bursts))
    # Atak sırasında normal trafik de akar (atak paketlerinin yarısı kadar). Sakin aralık, bu
    # eşzamanlı trafikten ARTAN normal paketlerden hesaplanır. (Düzeltme 2026-11-25: eskiden
    # eşzamanlı trafik hesaba katılmıyordu; normal trafik sona doğru tükeniyor ve son 7 atak
    # arada hiç sakin trafik olmadan art arda geliyordu.)
    concurrent_sizes = [int(len(burst_rows[b_idx]) * 0.5) for b_idx in order]
    calm_total = len(normal_stream) - sum(concurrent_sizes)
    gap = calm_total // (len(bursts) + 1)
    if gap <= 0:
        raise ValueError("Normal trafik, ataklar arasına sakin aralık bırakmaya yetmiyor; --normal-total'i artırın.")

    pieces, cursor = [], 0
    for seq, (b_idx, concurrent_n) in enumerate(zip(order, concurrent_sizes)):
        b = bursts[b_idx]
        calm = normal_stream.iloc[cursor:cursor + gap].assign(segment="normal", burst_id=-1, burst_type="")
        cursor += gap
        pieces.append(calm)
        attack = burst_rows[b_idx].assign(segment="attack", burst_id=seq, burst_type=b["type"])
        concurrent = normal_stream.iloc[cursor:cursor + concurrent_n].assign(segment="attack_window", burst_id=seq,
                                                                             burst_type=b["type"])
        cursor += concurrent_n
        pieces.append(interleave(attack, concurrent, rng))
    pieces.append(normal_stream.iloc[cursor:].assign(segment="normal", burst_id=-1, burst_type=""))

    scenario = pd.concat(pieces, ignore_index=False)
    # Denetim: her atağın öncesinde sakin trafik olmalı (ataklar birbirine yapışmamalı)
    seg = scenario["segment"].values
    block_start = np.where(np.r_[True, scenario["burst_id"].values[1:] != scenario["burst_id"].values[:-1]])[0]
    stuck = [s for s in block_start if seg[s] != "normal" and (s == 0 or seg[s - 1] != "normal")]
    if stuck:
        raise AssertionError(f"{len(stuck)} atak öncesinde sakin trafik olmadan art arda geliyor.")
    scenario["source_row"] = scenario.index
    scenario = scenario.reset_index(drop=True)
    scenario["seq"] = np.arange(len(scenario))
    scenario["sim_time"] = (scenario["seq"] / args.rate).round(3)

    print("Eğitim dosyasıyla çakışma kontrolü...")
    ml_hashes = set(row_hashes(pd.read_csv(ML_PATH, dtype=str, keep_default_na=False)))
    original_cols = [c for c in scenario.columns if c not in
                     ("segment", "burst_id", "burst_type", "source_row", "seq", "sim_time")]
    scenario["in_training"] = [h in ml_hashes for h in row_hashes(scenario[original_cols])]

    scenario.to_csv(args.out, index=False)
    att = scenario[scenario.segment == "attack"]
    print(f"\nSenaryo: {len(scenario):,} paket, {scenario.sim_time.max() / 60:.1f} dk (simülasyon zamanı)")
    print(f"  normal: {int((scenario.Attack_type == 'Normal').sum()):,} | saldırı: {len(att):,} "
          f"| eğitimde bulunan satır: {int(scenario.in_training.sum()):,}")
    print("  tür başına atak/paket:", att.groupby("Attack_type").agg(atak=("burst_id", "nunique"),
                                                                      paket=("seq", "size")).to_dict("index"))
    print(f"Kaydedildi: {args.out} ({time.time() - started:.0f} sn)")


if __name__ == "__main__":
    main()
