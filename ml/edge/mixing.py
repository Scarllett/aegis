"""
Karışık trafik dizileri (G2 düzeltmesi).

Neden: Durum takipli özellikler (bağlantı ve pencere sayaçları) gerçek ağda saldırı ve normal
trafik İÇ İÇE akarken hesaplanır. Ayrı kayıtlarla eğitilen model, bir saldırıdan sonra aynı
sunucuya giden masum paketlerin "kirli" sayaçlarını hiç görmemişti ve onları saldırı sanıyordu.

Bu modül bir veri bölümünün (eğitim / doğrulama / test) KENDİ satırlarından karışık bir dizi kurar:
  * her saldırı türünün satırları ardışık ataklara bölünür (bağlantılar anlamlı kalır),
  * ataklar rastgele sırayla normal trafiğin arasına yerleştirilir,
  * atak sürerken normal trafik de akar (iki akış iç içe geçer, kendi sıraları korunur).
Ayarlar GENİŞ ARALIKTA rastgeledir; değerlendirme senaryosunun ayarlarına göre seçilmemiştir.
"""

import numpy as np
import pandas as pd

BURST_LEN = (30, 400)        # atak uzunluğu (paket)
CONCURRENCY = (0.0, 1.0)     # atak sırasında, atak paketi başına eşzamanlı normal paket oranı
MAX_CONCURRENT_SHARE = 0.5   # normal paketlerin en çok yarısı ataklarla iç içe kullanılır


def interleave(attack: pd.DataFrame, concurrent: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """İki akışı rastgele iç içe geçirir; her akışın KENDİ içindeki sırası korunur."""
    total = len(attack) + len(concurrent)
    slots = np.zeros(total, dtype=bool)
    slots[rng.choice(total, size=len(attack), replace=False)] = True
    order = np.empty(total, dtype=np.int64)
    order[slots] = np.arange(len(attack))                       # saldırı paketleri sırayla
    order[~slots] = len(attack) + np.arange(len(concurrent))    # normal paketler sırayla
    return pd.concat([attack, concurrent]).iloc[order]


def mixed_stream(part: pd.DataFrame, rng: np.random.Generator, label_column: str = "Attack_type") -> pd.DataFrame:
    """
    'part' içindeki HER satırı tam bir kez kullanan karışık dizi döndürür (indeks korunur).
    'part' satırlarının her tür içinde kayıt sırasında olduğu varsayılır.
    """
    normal = part[part[label_column] == "Normal"]
    bursts = []
    for _, g in part[part[label_column] != "Normal"].groupby(label_column, sort=False):
        pos = 0
        while pos < len(g):
            length = int(rng.integers(BURST_LEN[0], BURST_LEN[1] + 1))
            bursts.append(g.iloc[pos:pos + length])
            pos += length
    bursts = [bursts[i] for i in rng.permutation(len(bursts))]

    wanted = np.array([int(len(b) * rng.uniform(*CONCURRENCY)) for b in bursts])
    budget = int(len(normal) * MAX_CONCURRENT_SHARE)
    if wanted.sum() > budget:  # normal trafik yetmezse oranlar orantılı küçültülür
        wanted = np.floor(wanted * budget / wanted.sum()).astype(int)
    calm_total = len(normal) - int(wanted.sum())
    gaps = np.diff(np.linspace(0, calm_total, len(bursts) + 2).astype(int))

    pieces, cursor = [], 0
    for burst, n_conc, gap in zip(bursts, wanted, gaps[:-1]):
        pieces.append(normal.iloc[cursor:cursor + gap])
        cursor += gap
        pieces.append(interleave(burst, normal.iloc[cursor:cursor + n_conc], rng))
        cursor += n_conc
    pieces.append(normal.iloc[cursor:])
    out = pd.concat(pieces)
    if len(out) != len(part) or not out.index.is_unique:
        raise AssertionError("Karışık dizi her satırı tam bir kez içermeli.")
    return out
