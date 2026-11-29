"""Transport protocol. A transport moves raw interchanges between partners."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


@dataclass
class Receipt:
    """What the transport knows after a send."""

    message_id: str
    delivered: bool
    detail: str = ""
    headers: dict[str, str] = field(default_factory=dict)


@runtime_checkable
class Transport(Protocol):
    def send(self, payload: bytes, *, partner: str, filename: str = "") -> Receipt: ...
