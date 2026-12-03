"""
AEGIS olay motoru (G3.2): saldırı tahmini alan paketleri OLAYLARA dönüştürür.

Simülatörün kuru çalıştırması (ölçüm) ve backend (canlı) AYNI kodu kullanır; böylece
ölçülen davranış canlıda görülenle aynıdır. Saf Python'dur; zamanı çağıran verir.

Kurallar
  * Gruplama (HEDEF, KARŞI TARAF) çiftine göredir, aileye göre değil: aynı saldırgandan aynı
    varlığa gelen ve farklı ailelerle tahmin edilen paketler aynı olaya eklenir. Olayın ailesi,
    paketlerin çoğunluk oyudur. Karşı taraf iç ağdaysa (özel IP) adresiyle, dış adresse tek
    "external" grubuyla temsil edilir (sahte kaynaklı selde yüzlerce adres tek olayda kalsın).
    Neden yalnız hedef değil: saldırıların neredeyse hepsi aynı sunucuya geliyor; o sunucunun
    normal trafiğindeki yanlış alarmlar olayı açık tutuyor ve ardışık ataklar tek olayda
    birleşiyordu (G3.3 ölçümü: 39 ataktan 3'ü ayrı tespit, olay başına 5,4 atak).
      hedef = KORUNAN taraf. Korunan adresler varlık envanterinden gelir
      (shared/port_assets.json -> edge_endpoints). Sıra: varış adresi korunuyorsa o; değilse
      kaynak korunuyorsa o (sunucudan saldırgana giden yanıt veya kurbanın saldırgana kendisi
      bağlandığı arka kapı); ikisi de envanterde yoksa iç ağdaki (özel IP) taraf; o da yoksa
      "network" (IP'siz trafik). Envanterde olmayan bir makine kurban değil, olsa olsa
      saldırgandır (G3.3 bulgusu: 192.168.0.170 test ortamının saldırgan makinesi).
  * Olay AÇMA: grup için son `window` saniyede, olay açmaya YETKİLİ en az `min_packets`
    saldırı paketi ve (isteğe bağlı) kanıt / güven şartı.
  * Isınma: sistem başladıktan sonraki ilk `warmup` saniyede olay açılmaz; bu sürede ilk kez
    görülen bağlantılar "önceden açık" sayılır ve paketleri hiçbir zaman olay AÇAMAZ
    (açık bir olaya yine eklenebilir). Sebep: model başlangıcını görmediği uzun bağlantıları
    şüpheli buluyor (G3.1 bulgusu: soğuk başlangıçta yanlış alarm %72, ısınınca %1,5).
  * Kapanma: `idle_close` saniye boyunca gruba yeni saldırı paketi gelmezse olay kapanır.
"""

from __future__ import annotations

import ipaddress
import itertools
import json
from collections import Counter, deque
from dataclasses import asdict, dataclass, field
from pathlib import Path

from features import CONTENT_EVIDENCE

ASSETS_PATH = Path(__file__).resolve().parents[2] / "shared" / "port_assets.json"
NETWORK_TARGET = "network"
MAX_SAMPLE_PACKETS = 20


@dataclass(frozen=True)
class IncidentRule:
    window: float = 60.0
    min_packets: int = 5
    evidence: str = "none"          # none | any | content
    min_confidence: float = 0.0     # açmaya yetkili paketin en az güveni
    warmup: float = 60.0
    idle_close: float = 60.0

    def to_dict(self) -> dict:
        return asdict(self)


def _is_private(ip: str | None) -> bool:
    if not ip:
        return False
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return addr.is_private and not addr.is_unspecified and not addr.is_multicast


def protected_ips(path: Path = ASSETS_PATH) -> frozenset:
    """Varlık envanterindeki korunan IP adresleri ('network' hariç)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return frozenset(r["ip"] for r in data.get("edge_endpoints", []) if r["ip"] != NETWORK_TARGET)


def target_of(context: dict, protected: frozenset = frozenset()) -> str:
    dst, src = context.get("dst_ip"), context.get("src_ip")
    for ip in (dst, src):
        if ip in protected:
            return ip
    for ip in (dst, src):
        if _is_private(ip):
            return ip
    return NETWORK_TARGET


EXTERNAL_PEER = "external"


def group_of(context: dict, protected: frozenset = frozenset()) -> tuple[str, str]:
    """Olay grubu: (hedef, karşı taraf). IP'siz trafikte karşı taraf yoktur ("")."""
    target = target_of(context, protected)
    if target == NETWORK_TARGET:
        return target, ""
    src, dst = context.get("src_ip"), context.get("dst_ip")
    peer = dst if src == target else src
    return target, (peer if _is_private(peer) and peer != target else EXTERNAL_PEER)


@dataclass
class Incident:
    id: str
    target: str
    opened_at: float
    last_seen: float
    families: Counter = field(default_factory=Counter)
    types: Counter = field(default_factory=Counter)
    evidence: Counter = field(default_factory=Counter)
    sources: Counter = field(default_factory=Counter)
    ports: Counter = field(default_factory=Counter)
    packets: int = 0
    confidence_sum: float = 0.0
    trigger_packets: int = 0         # olayı açan penceredeki paket sayısı
    samples: list = field(default_factory=list)   # son paketlerin özeti (ham içerik yok)
    status: str = "open"
    closed_at: float | None = None
    peer: str = ""                   # karşı taraf: iç IP, "external" ya da "" (IP'siz)

    @property
    def family(self) -> str:
        return self.families.most_common(1)[0][0]

    @property
    def target_port(self) -> str | None:
        """Hedefte en çok saldırılan port (varlık eşlemesi için)."""
        return self.ports.most_common(1)[0][0] if self.ports else None

    def add(self, p: dict, t: float) -> None:
        self.packets += 1
        self.last_seen = t
        self.families[p["family"]] += 1
        self.types[p["prediction"]] += 1
        self.confidence_sum += p["confidence"]
        for e in p.get("evidence") or ():
            self.evidence[e] += 1
        ctx = p.get("context") or {}
        # Hedefin KENDİ portu (varlık eşlemesi için): paket hedeften dışarı gidiyorsa (yanıt)
        # hedefin portu kaynak portudur; karşı taraf da "kaynak" sayılır.
        outbound = ctx.get("src_ip") == self.target and ctx.get("dst_ip") != self.target
        peer = ctx.get("dst_ip") if outbound else ctx.get("src_ip")
        if peer:
            self.sources[peer] += 1
        port = (ctx.get("src_port") if outbound else ctx.get("dst_port")) or ctx.get("udp_port")
        if port:
            self.ports[port] += 1
        self.samples.append({"t": round(t, 3), "type": p["prediction"], "confidence": p["confidence"],
                             "evidence": list(p.get("evidence") or ()), "src_ip": ctx.get("src_ip"),
                             "dst_port": port})
        del self.samples[:-MAX_SAMPLE_PACKETS]

    def summary(self) -> dict:
        return {
            "id": self.id, "target": self.target, "target_port": self.target_port, "peer": self.peer,
            "status": self.status, "family": self.family,
            "families": dict(self.families), "types": dict(self.types), "evidence": dict(self.evidence),
            "top_sources": dict(self.sources.most_common(5)), "top_ports": dict(self.ports.most_common(5)),
            "packets": self.packets, "trigger_packets": self.trigger_packets,
            "mean_confidence": round(self.confidence_sum / self.packets, 4) if self.packets else None,
            "opened_at": self.opened_at, "last_seen": self.last_seen, "closed_at": self.closed_at,
            "duration": round(self.last_seen - self.opened_at, 3),
        }


class IncidentEngine:
    """
    process(packet, t) her paket için çağrılır (Normal dahil; ısınma süresi için zaman ilerler).
    Dönen liste: ("opened" | "updated" | "closed", Incident) olayları.
    packet: predict.py çıktısı biçiminde sözlük (prediction, family, confidence, context,
            flow_id, evidence). is_attack yoksa prediction != "Normal" kullanılır.
    """

    def __init__(self, rule: IncidentRule | None = None, id_prefix: str = "INC",
                 protected: frozenset | None = None) -> None:
        self.rule = rule or IncidentRule()
        # None: korunan adresler varlık envanterinden okunur (backend ve ölçüm aynı listeyi kullanır)
        self.protected = protected_ips() if protected is None else frozenset(protected)
        self.id_prefix = id_prefix
        self._ids = itertools.count(1)
        self.started_at: float | None = None
        self.preexisting_flows: set = set()
        self.seen_flows: set = set()
        self.recent: dict[tuple, deque] = {}     # (hedef, karşı taraf) -> (t, yetkili mi) penceresi
        self.open: dict[tuple, Incident] = {}
        self.closed: list[Incident] = []

    def _eligible(self, p: dict, preexisting: bool) -> bool:
        r = self.rule
        if preexisting or p["confidence"] < r.min_confidence:
            return False
        ev = set(p.get("evidence") or ())
        if r.evidence == "any":
            return bool(ev)
        if r.evidence == "content":
            return bool(ev & CONTENT_EVIDENCE)
        return True

    def close_idle(self, t: float) -> list:
        events = []
        for target, inc in list(self.open.items()):
            if t - inc.last_seen > self.rule.idle_close:
                inc.status, inc.closed_at = "closed", inc.last_seen
                del self.open[target]
                self.closed.append(inc)
                events.append(("closed", inc))
        return events

    def process(self, p: dict, t: float) -> list:
        r = self.rule
        if self.started_at is None:
            self.started_at = t
        warming = t - self.started_at < r.warmup
        flow = p.get("flow_id")
        if flow is not None and flow not in self.seen_flows:
            self.seen_flows.add(flow)
            if warming:
                self.preexisting_flows.add(flow)

        events = self.close_idle(t)
        is_attack = p.get("is_attack", p["prediction"] != "Normal")
        if not is_attack:
            return events

        key = group_of(p.get("context") or {}, self.protected)
        inc = self.open.get(key)
        if inc is not None:
            inc.add(p, t)
            events.append(("updated", inc))
            return events

        q = self.recent.setdefault(key, deque())
        q.append((t, self._eligible(p, flow in self.preexisting_flows)))
        while q and t - q[0][0] > r.window:
            q.popleft()
        eligible = sum(e for _, e in q)
        if warming or eligible < r.min_packets:
            return events

        inc = Incident(id=f"{self.id_prefix}-{next(self._ids):05d}", target=key[0], peer=key[1],
                       opened_at=t, last_seen=t, trigger_packets=len(q))
        inc.add(p, t)
        self.open[key] = inc
        q.clear()
        events.append(("opened", inc))
        return events

    def finish(self, t: float) -> list:
        """Akış bittiğinde açık olayları kapatır (kuru çalıştırma için)."""
        events = []
        for target, inc in list(self.open.items()):
            inc.status, inc.closed_at = "closed", inc.last_seen
            del self.open[target]
            self.closed.append(inc)
            events.append(("closed", inc))
        return events
