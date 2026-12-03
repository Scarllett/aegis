"""
Bellek içi trafik sayaçları (sürüm 3).

Paketler tek tek SAKLANMAZ: saniyede onlarca paket gelir ve analist paketleri değil
olayları inceler. Burada yalnızca sayaçlar ve zaman çizelgesi tutulur; olaylar
olay motorunda (G3.2) oluşur.

Tüm metotlar asyncio olay döngüsü içinden (tek thread) çağrılır; kilit gerekmez.
Backend yeniden başlatıldığında veriler sıfırlanır.
"""

from collections import Counter, OrderedDict
from datetime import datetime, timedelta, timezone

from .config import ATTACK_CLASSES, ATTACK_FAMILIES, TIMELINE_MINUTES, TYPE_TO_FAMILY
from .schemas import EdgePacket, utc_now_iso


REPORT_STATUSES = ["pending", "processing", "ready", "failed", "skipped"]


def empty_report() -> dict:
    return {"status": "pending", "summary": None, "steps": [], "actions": [], "rejected_actions": [],
            "format_ok": None, "content": None, "model": None, "rag_source": None, "rag_documents": [],
            "allowed_actions": [], "error": None, "started_at": None, "completed_at": None, "duration_ms": None}


class IncidentStore:
    """Olay kayıtları (incident_view.incident_record) ve raporları. Eskiden yeniye sıralı."""

    def __init__(self, max_incidents: int = 1000) -> None:
        self.max_incidents = max_incidents
        self._items: "OrderedDict[str, dict]" = OrderedDict()

    def upsert(self, record: dict) -> dict:
        """Olay motoru her güncellemede yeni kayıt üretir; rapor alanı korunur."""
        old = self._items.get(record["id"])
        record = {**record, "report": old["report"] if old else empty_report()}
        self._items[record["id"]] = record
        while len(self._items) > self.max_incidents:
            self._items.popitem(last=False)
        return record

    def get(self, incident_id: str) -> "dict | None":
        return self._items.get(incident_id)

    def update_report(self, incident_id: str, **fields) -> "dict | None":
        record = self._items.get(incident_id)
        if record is None:
            return None
        record["report"].update(fields)
        return record

    def all(self) -> list[dict]:
        return list(self._items.values())

    def list(self, *, status=None, family=None, severity=None, asset=None, limit=50, offset=0) -> tuple[int, list]:
        matched = [r for r in reversed(self._items.values())  # en yeni önce
                   if (status is None or r["status"] == status)
                   and (family is None or r["family"] == family)
                   and (severity is None or r["severity"] == severity)
                   and (asset is None or (r["asset"] or {}).get("id") == asset)]
        return len(matched), matched[offset: offset + limit]

    def stats(self) -> dict:
        items = self._items.values()
        return {
            "total": len(self._items),
            "open": sum(r["status"] == "open" for r in items),
            "by_family": dict(Counter(r["family"] for r in items)),
            "by_severity": dict(Counter(r["severity"] for r in items)),
            "by_asset": dict(Counter((r["asset"] or {}).get("id", "bilinmiyor") for r in items)),
            "reports": dict(Counter(r["report"]["status"] for r in items)),
        }


def _minute_key(moment: datetime) -> str:
    return moment.replace(second=0, microsecond=0).isoformat()


class TrafficStats:
    def __init__(self) -> None:
        self.total = 0
        self.normal = 0
        self.attack = 0
        self.by_type: Counter = Counter()
        self.by_family: Counter = Counter()
        # Simülasyonda gerçek etiket bilinir: canlı akıştaki doğruluk (paket düzeyi)
        self.evaluated = 0
        self.correct_type = 0
        self.correct_family = 0
        self.false_alarms = 0      # gerçek Normal, tahmin saldırı
        self.true_normal = 0       # gerçek Normal sayısı
        self.model_versions: Counter = Counter()
        self._timeline: "OrderedDict[str, dict]" = OrderedDict()
        self.started_at = utc_now_iso()

    def record(self, packet: EdgePacket) -> None:
        self.total += 1
        if packet.is_attack:
            self.attack += 1
            self.by_type[packet.prediction] += 1
            self.by_family[packet.family] += 1
        else:
            self.normal += 1
        if packet.model_version:
            self.model_versions[packet.model_version] += 1

        truth = packet.actual_label
        if truth is not None:
            self.evaluated += 1
            self.correct_type += int(truth == packet.prediction)
            self.correct_family += int(TYPE_TO_FAMILY[truth] == packet.family)
            if truth == "Normal":
                self.true_normal += 1
                self.false_alarms += int(packet.is_attack)

        key = _minute_key(datetime.now(timezone.utc))
        bucket = self._timeline.setdefault(key, {"normal": 0, "attack": 0})
        bucket["attack" if packet.is_attack else "normal"] += 1
        while len(self._timeline) > TIMELINE_MINUTES:
            self._timeline.popitem(last=False)

    def snapshot(self) -> dict:
        now = datetime.now(timezone.utc)
        timeline = []
        for i in range(TIMELINE_MINUTES - 1, -1, -1):
            key = _minute_key(now - timedelta(minutes=i))
            timeline.append({"minute": key, **self._timeline.get(key, {"normal": 0, "attack": 0})})

        def ratio(a: int, b: int):
            return round(a / b, 4) if b else None

        return {
            "started_at": self.started_at,
            "packets": {"total": self.total, "normal": self.normal, "attack": self.attack},
            "by_type": {c: self.by_type.get(c, 0) for c in ATTACK_CLASSES},
            "by_family": {f: self.by_family.get(f, 0) for f in ATTACK_FAMILIES},
            # Gerçek etiket veri setinden gelir; model tahmini DEĞİLDİR.
            "live_accuracy": {
                "evaluated": self.evaluated,
                "type": ratio(self.correct_type, self.evaluated),
                "family": ratio(self.correct_family, self.evaluated),
                "false_alarm_rate": ratio(self.false_alarms, self.true_normal),
            },
            "model_versions": dict(self.model_versions),
            "timeline": timeline,
        }
