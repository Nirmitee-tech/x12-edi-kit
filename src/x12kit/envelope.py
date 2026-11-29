"""Wrap documents in ISA/GS/ST envelopes and read them back."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from . import sets as _builtin  # noqa: F401  registers the built-in sets
from .control import ControlNumberStore, MemoryStore, gs_number, isa_number, st_number
from .core import Delimiters, FunctionalGroup, Interchange, Transaction, parse, render, stamp
from .registry import registry


@dataclass(frozen=True)
class TradingPartner:
    """Who is on each end of an interchange."""

    id: str
    qualifier: str = "ZZ"
    gs_id: str = ""  # GS02/GS03 application code, defaults to id

    @property
    def app_id(self) -> str:
        return self.gs_id or self.id


def build(set_id: str, docs: Any | Iterable[Any], *, sender: TradingPartner, receiver: TradingPartner,
          store: ControlNumberStore | None = None, test: bool = False, version: str = "00401",
          gs_version: str = "004010", delimiters: Delimiters | None = None, now: datetime | None = None,
          ack_requested: bool = True) -> str:
    """Build one interchange holding one group with one transaction per document."""
    handler = registry.get("sets", set_id)()
    store = store or MemoryStore()
    if not isinstance(docs, (list, tuple)):
        docs = [docs]
    isa_date, gs_date, time = stamp(now)
    group = FunctionalGroup(handler.functional_id, sender.app_id, receiver.app_id, gs_date, time,
                            gs_number(store, receiver.id), gs_version)
    for doc in docs:
        group.transactions.append(Transaction(set_id, st_number(store, receiver.id), handler.build(doc)))
    ic = Interchange(sender.qualifier, sender.id, receiver.qualifier, receiver.id, isa_date, time,
                     isa_number(store, receiver.id), version=version, usage="T" if test else "P",
                     ack_requested="1" if ack_requested else "0", delimiters=delimiters or Delimiters(),
                     groups=[group])
    return render(ic)


def read(raw: str | bytes, *, strict: bool = True) -> list[tuple[Transaction, Any]]:
    """Parse an interchange and turn every transaction into its document."""
    ic = parse(raw, strict=strict)
    out = []
    for _, txn in ic.transactions():
        handler = registry.get("sets", txn.set_id)()
        out.append((txn, handler.read(txn)))
    return out


def acknowledge(raw: str | bytes, *, sender: TradingPartner, receiver: TradingPartner,
                store: ControlNumberStore | None = None, now: datetime | None = None) -> str:
    """Build the 997 for an interchange we received. Sets that fail to read are rejected."""
    from .errors import X12Error
    from .sets.fa997 import FunctionalAck997

    ic: Interchange = parse(raw)
    rejected: dict[str, list[str]] = {}
    for _, txn in ic.transactions():
        try:
            registry.get("sets", txn.set_id)().read(txn)
        except X12Error as exc:
            rejected[txn.control_number] = [str(exc)[:60]]
    acks = FunctionalAck997.for_interchange(ic, rejected)
    return build("997", acks, sender=sender, receiver=receiver, store=store, test=ic.is_test,
                 now=now, ack_requested=False, delimiters=ic.delimiters)
