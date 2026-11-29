"""Track every document's life and find the ones that went quiet.

Storage is up to you: the tracker works on any iterable of records, so it
fits a database query, a list in memory or a CSV export.
"""
from __future__ import annotations

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum


class State(str, Enum):
    CREATED = "created"
    QUEUED = "queued"
    SENDING = "sending"
    SENT = "sent"
    DELIVERED = "delivered"  # transport receipt (for AS2, a positive MDN)
    REJECTED_BY_TRANSPORT = "rejected_by_transport"  # MDN processed/error
    ACKNOWLEDGED = "acknowledged"  # 997 accepted
    REJECTED = "rejected"  # 997 rejected
    CONFIRMED = "confirmed"  # 855 received
    SHIPPED = "shipped"  # 856 received
    INVOICED = "invoiced"  # 810 received
    FAILED = "failed"


ALLOWED = {
    State.CREATED: {State.QUEUED, State.FAILED},
    State.QUEUED: {State.SENDING, State.FAILED},
    State.SENDING: {State.SENT, State.FAILED, State.QUEUED},
    State.SENT: {State.DELIVERED, State.REJECTED_BY_TRANSPORT, State.ACKNOWLEDGED, State.REJECTED, State.FAILED},
    State.DELIVERED: {State.ACKNOWLEDGED, State.REJECTED, State.CONFIRMED},
    State.ACKNOWLEDGED: {State.CONFIRMED, State.SHIPPED, State.INVOICED},
    State.CONFIRMED: {State.SHIPPED, State.INVOICED},
    State.SHIPPED: {State.SHIPPED, State.INVOICED},
    State.REJECTED_BY_TRANSPORT: {State.QUEUED},
    State.REJECTED: {State.QUEUED},
    State.FAILED: {State.QUEUED},
    State.INVOICED: set(),
}


class TransitionError(ValueError):
    pass


@dataclass
class PurchaseOrderRecord:
    po_number: str
    partner: str
    state: State = State.CREATED
    history: list[tuple[datetime, State, str]] = field(default_factory=list)
    acknowledged_at: datetime | None = None

    def move(self, new: State, at: datetime, note: str = "") -> None:
        if new not in ALLOWED[self.state]:
            raise TransitionError(f"{self.po_number}: cannot go from {self.state.value} to {new.value}")
        self.state = new
        self.history.append((at, new, note))
        if new == State.ACKNOWLEDGED:
            self.acknowledged_at = at


def mdn_state(mdn_disposition: str) -> State:
    """A transport receipt can carry a rejection. 'processed/error' or any
    failure modifier means the partner refused the message."""
    disposition = mdn_disposition.lower().split(";")[-1].strip()
    status = disposition.split(":")[0].replace(" ", "")
    return State.DELIVERED if status in ("processed", "processed/warning") else State.REJECTED_BY_TRANSPORT


def missing_shipments(records: Iterable[PurchaseOrderRecord], *, now: datetime,
                      after: timedelta = timedelta(days=2)) -> list[PurchaseOrderRecord]:
    """Orders the supplier acknowledged but never shipped within ``after``."""
    waiting = (State.ACKNOWLEDGED, State.CONFIRMED)
    return [r for r in records if r.state in waiting and r.acknowledged_at and now - r.acknowledged_at > after]


def dedupe_key(partner: str, isa13: str, set_id: str, st02: str, body: str = "") -> str:
    """A stable key for an inbound document. Store it with a unique index and a
    resent copy is ignored instead of processed twice."""
    raw = "|".join([partner, isa13.lstrip("0"), set_id, st02, hashlib.sha256(body.encode()).hexdigest()[:16]])
    return hashlib.sha256(raw.encode()).hexdigest()
