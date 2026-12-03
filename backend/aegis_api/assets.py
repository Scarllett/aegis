"""
Liman varlık eşlemesi (sürüm 3): olay hedefi (IP + port) -> kurgusal "Örnek Liman" varlığı.

Tek kaynak shared/port_assets.json dosyasıdır (frontend de aynı dosyayı okur):
  * "assets"          varlık kataloğu (ad, bölge, kritiklik)
  * "edge_endpoints"  Edge-IIoTset test ortamındaki adres kuralları; SIRAYLA ilk eşleşen kural
                      kullanılır. "ports": "*" o IP'nin tüm portları; "ip": "network" IP'siz trafik.
Eşleşme yoksa varlık None olur (bilinmeyen iç adres): olay yine açılır, analist görür.
Dosya okunamazsa backend çalışmaya devam eder.
"""

import json
import logging
from typing import Optional

from .config import PORT_ASSETS_PATH

logger = logging.getLogger("aegis.assets")

CRITICALITY_LEVELS = ["low", "medium", "high", "critical"]


def _load() -> tuple[dict[str, dict], list[dict]]:
    try:
        data = json.loads(PORT_ASSETS_PATH.read_text(encoding="utf-8"))
        assets = {a["id"]: a for a in data["assets"]}
        rules = data.get("edge_endpoints", [])
        for rule in rules:
            if rule["asset"] not in assets:
                raise ValueError(f"edge_endpoints içinde bilinmeyen varlık: {rule['asset']}")
            if rule["ports"] != "*" and not isinstance(rule["ports"], list):
                raise ValueError("edge_endpoints 'ports' alanı '*' ya da liste olmalı.")
        return assets, rules
    except Exception as exc:
        logger.warning("Varlık eşlemesi okunamadı (%s): %s", PORT_ASSETS_PATH, exc)
        return {}, []


ASSET_BY_ID, ENDPOINT_RULES = _load()


def asset_for_endpoint(ip: Optional[str], port: Optional[str]) -> Optional[str]:
    """Olay hedefi için varlık kimliği; ip olay motorunun hedefidir ('network' dahil)."""
    for rule in ENDPOINT_RULES:
        if rule["ip"] == ip and (rule["ports"] == "*" or (port is not None and str(port) in rule["ports"])):
            return rule["asset"]
    return None


def endpoint_role(ip: Optional[str], port: Optional[str]) -> Optional[str]:
    for rule in ENDPOINT_RULES:
        if rule["ip"] == ip and (rule["ports"] == "*" or (port is not None and str(port) in rule["ports"])):
            return rule.get("role")
    return None


def asset_info(asset_id: Optional[str]) -> Optional[dict]:
    """Olay kaydına eklenecek varlık bilgisi (yalnızca katalogdaki sabit alanlar)."""
    asset = ASSET_BY_ID.get(asset_id) if asset_id else None
    if asset is None:
        return None
    return {k: asset[k] for k in ("id", "name", "short", "zone", "criticality")}
