from __future__ import annotations

from ..core import Segment, Transaction
from ..errors import ValidationError
from ..models import AckLine, POAcknowledgment
from ..registry import transaction_set
from ..uom import to_x12_uom
from .base import TransactionSet, dec, num

LINE_STATUS = {
    "IA": "accepted", "IB": "backordered", "IC": "accepted with changes", "ID": "deleted",
    "IF": "on hold", "IH": "on hold, incomplete", "IP": "price changed", "IQ": "quantity changed",
    "IR": "rejected", "IS": "substituted", "R2": "rejected, invalid item",
}


@transaction_set("855")
class POAck855(TransactionSet):
    set_id = "855"
    functional_id = "PR"

    def build(self, ack: POAcknowledgment) -> list[Segment]:
        segs = [Segment("BAK", ["00", ack.ack_type, ack.po_number, ack.date])]
        for line in ack.lines:
            if line.status not in LINE_STATUS:
                raise ValidationError(f"Unknown ACK01 status {line.status!r}")
            segs.append(Segment("PO1", [line.line, "", "", "", "", "VP", line.vendor_part]))
            el = [line.status, num(line.quantity), to_x12_uom(line.uom)]
            if line.date:
                el += ["068", line.date]
            segs.append(Segment("ACK", el))
        segs.append(Segment("CTT", [str(len(ack.lines))]))
        return segs

    def read(self, txn: Transaction) -> POAcknowledgment:
        bak = self.require(txn, "BAK")
        lines: list[AckLine] = []
        current: tuple[str, str] | None = None
        for seg in txn.segments:
            if seg.tag == "PO1":
                ids = dict(zip(seg.elements[5::2], seg.elements[6::2]))
                current = (seg.get(1), ids.get("VP", ""))
            elif seg.tag == "ACK":
                if current is None:
                    raise ValidationError("ACK segment found before any PO1 line")
                status = seg.get(1)
                if status not in LINE_STATUS:
                    raise ValidationError(f"Unknown ACK01 status {status!r} on line {current[0]}")
                lines.append(AckLine(line=current[0], vendor_part=current[1], status=status,
                                     quantity=dec(seg.get(2) or "0", "ACK02"), uom=seg.get(3),
                                     date=seg.get(5) if seg.get(4) else ""))
        return POAcknowledgment(po_number=bak.get(3), date=bak.get(4), ack_type=bak.get(2), lines=lines)
