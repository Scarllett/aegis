"""
Tüm backend testlerini tek komutla çalıştırır ve özet verir.

Çalıştırma (proje kökünden veya backend/ klasöründen):
    python backend/tests/run_all.py          birim + uçtan uca testler (Ollama gerekmez)
    python backend/tests/run_all.py --llm    + gerçek Llama 3 denemesi (yerel Ollama gerekir)

Önkoşullar: python backend/veritabani_kur.py (ChromaDB) ve ml/edge altındaki senaryolar ile
tahmin önbellekleri (python ml/edge/scenario.py ... ; python ml/edge/incident_eval.py).
Her test dosyası ayrı bir süreçte çalışır (backend uygulaması her testte temiz başlar).
"""

import subprocess
import sys
import time
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
BACKEND = TESTS_DIR.parent
TESTS = [
    ("test_packets.py", "Paket biçimi ve /api/alert (G3.1)"),
    ("test_incidents.py", "Olay motoru kuralları (G3.2)"),
    ("test_assets.py", "Varlık eşlemesi (G3.3)"),
    ("test_severity.py", "Önem seviyesi (G3.4)"),
    ("test_rag.py", "Bilgi tabanı ve getirme (G3.5)"),
    ("test_llm.py", "Prompt, rapor çözümleme, worker (G3.6)"),
    ("test_api_incidents.py", "Uçtan uca: paket -> olay -> rapor -> API/WebSocket (G3.7)"),
]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # Windows konsolunda Türkçe karakterler
    with_llm = "--llm" in sys.argv
    results = []
    for name, title in TESTS:
        args = [sys.executable, "-X", "utf8", str(TESTS_DIR / name)]
        if with_llm and name == "test_llm.py":
            args.append("--llm")
        started = time.time()
        proc = subprocess.run(args, cwd=BACKEND, capture_output=True, text=True, encoding="utf-8", errors="replace")
        ok = proc.returncode == 0 and "TÜM TESTLER GEÇTİ" in proc.stdout
        results.append((name, title, ok, time.time() - started))
        print(f"{'GEÇTİ ' if ok else 'KALDI '} {name:24s} {title} ({time.time() - started:.0f} sn)")
        if not ok:
            tail = (proc.stdout + proc.stderr).strip().splitlines()[-15:]
            print("    " + "\n    ".join(tail))
    passed = sum(r[2] for r in results)
    print(f"\n{passed}/{len(results)} test dosyası geçti" + (" (gerçek Llama 3 dahil)" if with_llm else ""))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
