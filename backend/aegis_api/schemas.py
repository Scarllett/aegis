"""
Giriş verisi şeması (Edge-IIoTset paketi) ve olay zarfı.

Simülatör (ml/edge/simulator.py) her paketi modelden geçirip sonucu buraya gönderir.
Backend modele güvenir ama girdiyi doğrular: tür/aile tutarlılığı, IP ve port biçimi,
alan sayısı ve uzunluğu. Ham paket içeriği (payload, URI) zaten gönderilmez.
"""

import ipaddress
import re
from datetime import datetime, timezone
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from .config import CLASSES, EVIDENCE_LABELS, FAMILY_ORDER, TYPE_TO_FAMILY

MAX_FEATURES = 64
MAX_TEXT_LENGTH = 64
MAX_FLOW_ID_LENGTH = 200
PORT_PATTERN = re.compile(r"^\d{1,5}$")


class PacketContext(BaseModel):
    """Ağ bağlamı: modele girmez; olay gruplama ve varlık eşlemesi için kullanılır."""

    src_ip: Optional[str] = None
    dst_ip: Optional[str] = None
    src_port: Optional[str] = None
    dst_port: Optional[str] = None
    udp_port: Optional[str] = None

    @field_validator("src_ip", "dst_ip")
    @classmethod
    def validate_ip(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        try:
            return str(ipaddress.ip_address(value))
        except ValueError:
            raise ValueError("IP adresi geçerli bir IPv4/IPv6 adresi olmalı.")

    @field_validator("src_port", "dst_port", "udp_port")
    @classmethod
    def validate_port(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        if not PORT_PATTERN.match(value) or int(value) > 65535:
            raise ValueError("Port 0-65535 arasında bir sayı olmalı.")
        return value


class EdgePacket(BaseModel):
    features: dict[str, Any]
    prediction: str
    family: str
    confidence: float = Field(ge=0.0, le=1.0)
    probabilities: Optional[dict[str, float]] = None
    actual_label: Optional[str] = Field(default=None, max_length=MAX_TEXT_LENGTH)
    model_version: Optional[str] = Field(default=None, max_length=MAX_TEXT_LENGTH)
    context: PacketContext = Field(default_factory=PacketContext)
    flow_id: Optional[str] = Field(default=None, max_length=MAX_FLOW_ID_LENGTH)
    # Sabit kanıt etiketleri (ml/edge/features.py: evidence_of); ham içerik değildir.
    evidence: list[str] = Field(default_factory=list, max_length=len(EVIDENCE_LABELS))

    @field_validator("evidence")
    @classmethod
    def validate_evidence(cls, value: list[str]) -> list[str]:
        unknown = set(value) - set(EVIDENCE_LABELS)
        if unknown:
            raise ValueError(f"Bilinmeyen kanıt etiketi; izinli olanlar: {EVIDENCE_LABELS}")
        return list(dict.fromkeys(value))

    @field_validator("features")
    @classmethod
    def validate_features(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(value) > MAX_FEATURES:
            raise ValueError(f"features en fazla {MAX_FEATURES} alan içerebilir.")
        for key, item in value.items():
            if len(key) > MAX_TEXT_LENGTH:
                raise ValueError("features anahtarı çok uzun.")
            if item is not None and not isinstance(item, (str, int, float, bool)):
                raise ValueError(f"features.{key} düz bir değer olmalı (metin veya sayı).")
            if isinstance(item, str) and len(item) > MAX_TEXT_LENGTH:
                raise ValueError(f"features.{key} en fazla {MAX_TEXT_LENGTH} karakter olabilir.")
        return value

    @field_validator("prediction")
    @classmethod
    def validate_prediction(cls, value: str) -> str:
        if value not in CLASSES:
            raise ValueError(
                f"prediction Edge-IIoTset türlerinden biri olmalı: {CLASSES}. "
                "Eski NSL-KDD kategorileri (DoS/Probe/R2L/U2R) artık desteklenmiyor."
            )
        return value

    @field_validator("family")
    @classmethod
    def validate_family(cls, value: str) -> str:
        if value not in FAMILY_ORDER:
            raise ValueError(f"family şunlardan biri olmalı: {FAMILY_ORDER}")
        return value

    @field_validator("actual_label")
    @classmethod
    def validate_actual_label(cls, value: Optional[str]) -> Optional[str]:
        # Gerçek etiket yalnızca simülasyonda bilinir; bilinmeyen değerler yok sayılır.
        return value if value in CLASSES else None

    @field_validator("probabilities")
    @classmethod
    def validate_probabilities(cls, value: Optional[dict[str, float]]) -> Optional[dict[str, float]]:
        if value is not None and not set(value) <= set(CLASSES):
            raise ValueError("probabilities anahtarları Edge-IIoTset türleri olmalı.")
        return value

    @model_validator(mode="after")
    def check_family_matches(self) -> "EdgePacket":
        if TYPE_TO_FAMILY[self.prediction] != self.family:
            raise ValueError(f"{self.prediction} türü {TYPE_TO_FAMILY[self.prediction]} ailesindendir, "
                             f"{self.family} değil.")
        return self

    @property
    def is_attack(self) -> bool:
        return self.prediction != "Normal"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def event(event_type: str, data: Any) -> dict:
    """WebSocket olay zarfı: {"type", "data", "ts"}."""
    return {"type": event_type, "data": data, "ts": utc_now_iso()}
