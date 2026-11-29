"""Match an inbound reply to the purchase order it answers.

Replies sometimes arrive without a clear sender or with a changed reference.
The resolver tries, in order: our own ISA/GS control number echoed back,
the PO number, then the supplier of the item. Each try is reported so a
person can see why a match was made. A match by item supplier alone is a
candidate, not a decision.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass
class Candidate:
    po_number: str
    partner: str
    sent_control_number: str = ""
    vendor_parts: tuple[str, ...] = ()


@dataclass
class Match:
    po_number: str | None
    method: str  # control_number, po_number, item_supplier, none
    confident: bool
    tried: list[str]


def resolve(*, control_number: str = "", po_number: str = "", vendor_parts: Iterable[str] = (),
            candidates: Iterable[Candidate]) -> Match:
    pool = list(candidates)
    tried: list[str] = []
    if control_number:
        tried.append("control_number")
        hits = [c for c in pool if c.sent_control_number and c.sent_control_number.lstrip("0") == control_number.lstrip("0")]
        if len(hits) == 1:
            return Match(hits[0].po_number, "control_number", True, tried)
    if po_number:
        tried.append("po_number")
        base = po_number.split("-")[0]
        hits = [c for c in pool if c.po_number == po_number] or [c for c in pool if c.po_number.split("-")[0] == base]
        if len(hits) == 1:
            return Match(hits[0].po_number, "po_number", True, tried)
    parts = set(vendor_parts)
    if parts:
        tried.append("item_supplier")
        hits = [c for c in pool if parts & set(c.vendor_parts)]
        if len(hits) == 1:
            return Match(hits[0].po_number, "item_supplier", False, tried)
    return Match(None, "none", False, tried)
