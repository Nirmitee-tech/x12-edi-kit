"""Core X12 model: delimiters, segments, envelopes, parse and serialize.

The ISA segment is fixed width (106 characters), so the element separator,
repetition separator, component separator and segment terminator can be read
from it before anything else is parsed.
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .errors import EnvelopeError, ParseError

ISA_LENGTH = 106


@dataclass(frozen=True)
class Delimiters:
    element: str = "*"
    component: str = ">"
    repetition: str = "^"
    segment: str = "~"

    @classmethod
    def from_isa(cls, raw: str) -> Delimiters:
        if len(raw) < ISA_LENGTH or not raw.startswith("ISA"):
            raise ParseError("Interchange must start with a 106-character ISA segment")
        element = raw[3]
        if element in (" ", "\r", "\n"):
            raise ParseError(f"ISA element separator cannot be whitespace ({element!r})")
        component = raw[104]
        segment = raw[105]
        if len({element, component, segment}) != 3:
            raise ParseError(
                f"ISA delimiters must be distinct (element={element!r}, component={component!r}, segment={segment!r})"
            )
        parts = raw[:ISA_LENGTH].split(element)
        if len(parts) != 17:
            raise ParseError(f"ISA must have 16 elements, found {len(parts) - 1}")
        repetition = parts[11] if parts[12] >= "00402" and len(parts[11]) == 1 else "^"
        return cls(element=element, component=component, repetition=repetition, segment=segment)


@dataclass
class Segment:
    tag: str
    elements: list[str] = field(default_factory=list)

    def get(self, position: int, default: str = "") -> str:
        """Element by its 1-based X12 position (BEG03 is get(3))."""
        if 1 <= position <= len(self.elements):
            return self.elements[position - 1]
        return default

    def components(self, position: int, delimiters: Delimiters) -> list[str]:
        return self.get(position).split(delimiters.component)

    def render(self, d: Delimiters) -> str:
        values = list(self.elements)
        while values and values[-1] == "":
            values.pop()
        return d.element.join([self.tag, *values]) + d.segment

    def __repr__(self) -> str:
        return f"Segment({self.tag}*{'*'.join(self.elements)})"


@dataclass
class Transaction:
    """One ST..SE transaction set."""

    set_id: str
    control_number: str
    segments: list[Segment] = field(default_factory=list)

    def find(self, tag: str) -> Segment | None:
        return next((s for s in self.segments if s.tag == tag), None)

    def find_all(self, tag: str) -> list[Segment]:
        return [s for s in self.segments if s.tag == tag]


@dataclass
class FunctionalGroup:
    functional_id: str
    sender: str
    receiver: str
    date: str
    time: str
    control_number: str
    version: str
    transactions: list[Transaction] = field(default_factory=list)


@dataclass
class Interchange:
    sender_qualifier: str
    sender_id: str
    receiver_qualifier: str
    receiver_id: str
    date: str
    time: str
    control_number: str
    version: str = "00401"
    usage: str = "P"
    ack_requested: str = "0"
    delimiters: Delimiters = field(default_factory=Delimiters)
    groups: list[FunctionalGroup] = field(default_factory=list)

    @property
    def is_test(self) -> bool:
        return self.usage == "T"

    def transactions(self) -> Iterator[tuple[FunctionalGroup, Transaction]]:
        for group in self.groups:
            for txn in group.transactions:
                yield group, txn


def split_segments(raw: str, d: Delimiters) -> list[Segment]:
    out: list[Segment] = []
    for chunk in raw.split(d.segment):
        chunk = chunk.strip("\r\n ")
        if not chunk:
            continue
        parts = chunk.split(d.element)
        out.append(Segment(parts[0], parts[1:]))
    return out


def parse(raw: str | bytes, *, strict: bool = True) -> Interchange:
    """Parse one interchange. With strict=True, envelope counts and control
    numbers must agree (IEA01, IEA02, GE01, GE02, SE01, SE02)."""
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    raw = raw.lstrip("﻿\r\n ")
    d = Delimiters.from_isa(raw)
    segments = split_segments(raw, d)
    isa = segments[0]
    ic = Interchange(
        sender_qualifier=isa.get(5), sender_id=isa.get(6).strip(),
        receiver_qualifier=isa.get(7), receiver_id=isa.get(8).strip(),
        date=isa.get(9), time=isa.get(10), version=isa.get(12),
        control_number=isa.get(13), ack_requested=isa.get(14), usage=isa.get(15),
        delimiters=d,
    )
    group: FunctionalGroup | None = None
    txn: Transaction | None = None
    closed = False
    for seg in segments[1:]:
        if seg.tag == "GS":
            if group is not None:
                raise EnvelopeError("GS found before the previous GE")
            group = FunctionalGroup(seg.get(1), seg.get(2), seg.get(3), seg.get(4), seg.get(5), seg.get(6), seg.get(8))
        elif seg.tag == "ST":
            if group is None:
                raise EnvelopeError("ST found outside a functional group")
            if txn is not None:
                raise EnvelopeError(f"ST {seg.get(2)} found before SE of {txn.control_number}")
            txn = Transaction(seg.get(1), seg.get(2), [seg])
        elif seg.tag == "SE":
            if txn is None:
                raise EnvelopeError("SE found without ST")
            txn.segments.append(seg)
            if strict:
                if seg.get(2) != txn.control_number:
                    raise EnvelopeError(f"SE02 {seg.get(2)} does not match ST02 {txn.control_number}")
                if seg.get(1) != str(len(txn.segments)):
                    raise EnvelopeError(f"SE01 says {seg.get(1)} segments, transaction has {len(txn.segments)}")
            assert group is not None
            group.transactions.append(txn)
            txn = None
        elif seg.tag == "GE":
            if group is None:
                raise EnvelopeError("GE found without GS")
            if strict:
                if seg.get(2) != group.control_number:
                    raise EnvelopeError(f"GE02 {seg.get(2)} does not match GS06 {group.control_number}")
                if seg.get(1) != str(len(group.transactions)):
                    raise EnvelopeError(f"GE01 says {seg.get(1)} transactions, group has {len(group.transactions)}")
            ic.groups.append(group)
            group = None
        elif seg.tag == "IEA":
            if strict:
                if seg.get(2) != ic.control_number:
                    raise EnvelopeError(f"IEA02 {seg.get(2)} does not match ISA13 {ic.control_number}")
                if seg.get(1) != str(len(ic.groups)):
                    raise EnvelopeError(f"IEA01 says {seg.get(1)} groups, interchange has {len(ic.groups)}")
            closed = True
        else:
            if txn is None:
                raise EnvelopeError(f"Segment {seg.tag} found outside a transaction")
            txn.segments.append(seg)
    if txn is not None or group is not None or (strict and not closed):
        raise EnvelopeError("Interchange ended before every ST, GS and ISA was closed")
    return ic


def _pad(value: str, width: int) -> str:
    return value[:width].ljust(width)


def render(ic: Interchange) -> str:
    """Serialize an interchange, recomputing every count."""
    d = ic.delimiters
    rep = d.repetition if ic.version >= "00402" else "U"
    isa = d.element.join([
        "ISA", "00", " " * 10, "00", " " * 10,
        _pad(ic.sender_qualifier, 2), _pad(ic.sender_id, 15),
        _pad(ic.receiver_qualifier, 2), _pad(ic.receiver_id, 15),
        ic.date, ic.time, rep, ic.version, ic.control_number.zfill(9),
        ic.ack_requested, ic.usage, d.component,
    ]) + d.segment
    out = [isa]
    for g in ic.groups:
        out.append(Segment("GS", [g.functional_id, g.sender, g.receiver, g.date, g.time, g.control_number, "X", g.version]).render(d))
        for t in g.transactions:
            body = [s for s in t.segments if s.tag not in ("ST", "SE")]
            out.append(Segment("ST", [t.set_id, t.control_number]).render(d))
            out.extend(s.render(d) for s in body)
            out.append(Segment("SE", [str(len(body) + 2), t.control_number]).render(d))
        out.append(Segment("GE", [str(len(g.transactions)), g.control_number]).render(d))
    out.append(Segment("IEA", [str(len(ic.groups)), ic.control_number.zfill(9)]).render(d))
    return "".join(out)


def stamp(now: datetime | None = None) -> tuple[str, str, str]:
    """(ISA date YYMMDD, GS date CCYYMMDD, time HHMM)."""
    now = now or datetime.now(timezone.utc)
    return now.strftime("%y%m%d"), now.strftime("%Y%m%d"), now.strftime("%H%M")
