from __future__ import annotations

from ..core import Segment, Transaction
from ..errors import ValidationError
from ..models import OrderLine, Party, PurchaseOrder
from ..registry import transaction_set
from ..uom import to_x12_uom
from .base import TransactionSet, dec, num


def party_segments(p: Party) -> list[Segment]:
    segs = [Segment("N1", [p.role, p.name, p.id_qualifier, p.id])]
    if p.address:
        segs.append(Segment("N3", p.address[:2]))
    if p.city or p.state or p.postal_code:
        segs.append(Segment("N4", [p.city, p.state, p.postal_code, p.country]))
    return segs


def read_parties(segments: list[Segment]) -> list[Party]:
    parties: list[Party] = []
    for seg in segments:
        if seg.tag == "N1":
            parties.append(Party(role=seg.get(1), name=seg.get(2), id_qualifier=seg.get(3), id=seg.get(4)))
        elif seg.tag == "N3" and parties:
            parties[-1].address = [e for e in seg.elements if e]
        elif seg.tag == "N4" and parties:
            p = parties[-1]
            p.city, p.state, p.postal_code, p.country = seg.get(1), seg.get(2), seg.get(3), seg.get(4)
    return parties


@transaction_set("850")
class PurchaseOrder850(TransactionSet):
    set_id = "850"
    functional_id = "PO"

    def build(self, po: PurchaseOrder) -> list[Segment]:
        if not po.lines:
            raise ValidationError(f"PO {po.po_number} has no lines")
        segs = [Segment("BEG", [po.purpose, po.order_type, po.po_number, "", po.date])]
        if po.currency and po.currency != "USD":
            segs.append(Segment("CUR", ["BY", po.currency]))
        for p in po.parties:
            segs.extend(party_segments(p))
        for line in po.lines:
            if line.quantity <= 0:
                raise ValidationError(f"PO {po.po_number} line {line.line}: quantity must be positive")
            el = [line.line, num(line.quantity), to_x12_uom(line.uom), num(line.unit_price), "", "VP", line.vendor_part]
            if line.buyer_part:
                el += ["BP", line.buyer_part]
            segs.append(Segment("PO1", el))
            if line.description:
                segs.append(Segment("PID", ["F", "", "", "", line.description[:80]]))
        segs.append(Segment("CTT", [str(len(po.lines))]))
        return segs

    def read(self, txn: Transaction) -> PurchaseOrder:
        beg = self.require(txn, "BEG")
        lines: list[OrderLine] = []
        for seg in txn.segments:
            if seg.tag == "PO1":
                ids = dict(zip(seg.elements[5::2], seg.elements[6::2]))
                lines.append(OrderLine(
                    line=seg.get(1), quantity=dec(seg.get(2), "PO102"), uom=seg.get(3),
                    unit_price=dec(seg.get(4) or "0", "PO104"),
                    vendor_part=ids.get("VP", ""), buyer_part=ids.get("BP", ""),
                ))
            elif seg.tag == "PID" and lines:
                lines[-1].description = seg.get(5)
        ctt = txn.find("CTT")
        if ctt and ctt.get(1) != str(len(lines)):
            raise ValidationError(f"CTT01 says {ctt.get(1)} lines, 850 has {len(lines)}")
        return PurchaseOrder(po_number=beg.get(3), date=beg.get(5), purpose=beg.get(1), order_type=beg.get(2),
                             lines=lines, parties=read_parties(txn.segments))
