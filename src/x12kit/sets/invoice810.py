from __future__ import annotations

from decimal import Decimal

from ..core import Segment, Transaction
from ..errors import ValidationError
from ..models import Invoice, InvoiceLine
from ..registry import transaction_set
from ..uom import to_x12_uom
from .base import TransactionSet, dec, num


@transaction_set("810")
class Invoice810(TransactionSet):
    set_id = "810"
    functional_id = "IN"

    def build(self, inv: Invoice) -> list[Segment]:
        total = inv.total if inv.total is not None else inv.computed_total
        segs = [Segment("BIG", [inv.date, inv.invoice_number, "", inv.po_number])]
        for line in inv.lines:
            segs.append(Segment("IT1", [line.line, num(line.quantity), to_x12_uom(line.uom),
                                        num(line.unit_price), "", "VP", line.vendor_part]))
        cents = (total * 100).quantize(Decimal(1))
        segs += [Segment("TDS", [str(cents)]), Segment("CTT", [str(len(inv.lines))])]
        return segs

    def read(self, txn: Transaction, *, check_total: bool = True) -> Invoice:
        big = self.require(txn, "BIG")
        lines = []
        for seg in txn.find_all("IT1"):
            ids = dict(zip(seg.elements[5::2], seg.elements[6::2]))
            lines.append(InvoiceLine(line=seg.get(1), quantity=dec(seg.get(2), "IT102"), uom=seg.get(3),
                                     unit_price=dec(seg.get(4), "IT104"), vendor_part=ids.get("VP", "")))
        tds = self.require(txn, "TDS")
        total = dec(tds.get(1), "TDS01") / 100  # TDS01 has two implied decimals
        inv = Invoice(invoice_number=big.get(2), date=big.get(1), po_number=big.get(4), lines=lines, total=total)
        if check_total and lines and inv.computed_total.quantize(Decimal("0.01")) != total.quantize(Decimal("0.01")):
            raise ValidationError(f"Invoice {inv.invoice_number}: TDS total {total} does not match the lines {inv.computed_total}")
        return inv
