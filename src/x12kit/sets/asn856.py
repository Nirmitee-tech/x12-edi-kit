from __future__ import annotations

from ..core import Segment, Transaction
from ..errors import ValidationError
from ..models import ShipLine, ShipNotice
from ..registry import transaction_set
from ..uom import to_x12_uom
from .base import TransactionSet, dec, num


@transaction_set("856")
class ShipNotice856(TransactionSet):
    """Ship notice with the common S (shipment), O (order), I (item) hierarchy."""

    set_id = "856"
    functional_id = "SH"

    def build(self, asn: ShipNotice) -> list[Segment]:
        segs = [Segment("BSN", ["00", asn.shipment_id, asn.date, "0000"]), Segment("HL", ["1", "", "S"])]
        if asn.carrier:
            segs.append(Segment("TD5", ["", "2", asn.carrier]))
        segs.extend(Segment("REF", ["CN", t]) for t in asn.tracking_numbers)
        segs += [Segment("HL", ["2", "1", "O"]), Segment("PRF", [asn.po_number])]
        for i, line in enumerate(asn.lines, start=3):
            segs.append(Segment("HL", [str(i), "2", "I"]))
            segs.append(Segment("LIN", [line.line, "VP", line.vendor_part]))
            segs.append(Segment("SN1", ["", num(line.quantity), to_x12_uom(line.uom)]))
        segs.append(Segment("CTT", [str(len(asn.lines))]))
        return segs

    def read(self, txn: Transaction) -> ShipNotice:
        bsn = self.require(txn, "BSN")
        prf = self.require(txn, "PRF")
        hl_ids: set[str] = set()
        for seg in txn.find_all("HL"):
            hl_id = seg.get(1).strip()
            parent_id = seg.get(2).strip()
            if not hl_id:
                raise ValidationError("HL segment is missing its HL01 identifier")
            if hl_id in hl_ids:
                raise ValidationError(f"Duplicate HL01 identifier {hl_id!r}; each HL loop must have a unique ID")
            if parent_id and parent_id not in hl_ids:
                raise ValidationError(f"HL {hl_id} points to parent {parent_id}, which comes later or does not exist")
            hl_ids.add(hl_id)
        td5 = txn.find("TD5")
        lines: list[ShipLine] = []
        lin = None
        for seg in txn.segments:
            if seg.tag == "LIN":
                if lin is not None:
                    raise ValidationError(f"LIN line {lin.get(1)!r} has no matching SN1 shipped-quantity segment")
                lin = seg
            elif seg.tag == "SN1":
                if lin is None:
                    raise ValidationError("SN1 segment appeared before any LIN item segment")
                ids = dict(zip(lin.elements[1::2], lin.elements[2::2]))
                lines.append(ShipLine(line=lin.get(1), vendor_part=ids.get("VP", ""),
                                      quantity=dec(seg.get(2), "SN102"), uom=seg.get(3)))
                lin = None
        if lin is not None:
            raise ValidationError(f"LIN line {lin.get(1)!r} has no matching SN1 shipped-quantity segment")
        return ShipNotice(
            shipment_id=bsn.get(2), date=bsn.get(3), po_number=prf.get(1),
            carrier=td5.get(3) if td5 else "",
            tracking_numbers=[s.get(2) for s in txn.find_all("REF") if s.get(1) in ("CN", "2I")],
            lines=lines,
        )
