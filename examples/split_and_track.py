"""Split a customer order across suppliers, send EDI to the ones that support it,
and find purchase orders that were acknowledged but never shipped."""
from datetime import datetime, timedelta
from decimal import Decimal

from x12kit import MemoryStore, OrderLine, PurchaseOrder, TradingPartner, build, placement, split_order
from x12kit.tracker import PurchaseOrderRecord, State, missing_shipments

order = PurchaseOrder("12205", "20260529", [
    OrderLine("1", Decimal("40"), "BX", Decimal("7.45"), "GLV-NIT-M-100", supplier="supplier-a"),
    OrderLine("2", Decimal("2"), "CA", Decimal("38.75"), "EXAM-PAPER-18", supplier="supplier-b"),
])
edi_suppliers = {"supplier-a"}
store = MemoryStore()
subs = split_order(order, is_edi_supplier=lambda s: s in edi_suppliers)
print("placement:", placement(subs))
records = []
for sub in subs:
    if sub.via_edi:
        raw = build("850", sub.po, sender=TradingPartner("DISTRIBUTOR"), receiver=TradingPartner(sub.supplier.upper()), store=store)
        print(raw.replace("~", "~\n"))
        r = PurchaseOrderRecord(sub.po.po_number, sub.supplier)
        for state in (State.QUEUED, State.SENDING, State.SENT, State.ACKNOWLEDGED):
            r.move(state, datetime(2026, 5, 29, 9))
        records.append(r)
    else:
        print(f"{sub.po.po_number}: manual path for {sub.supplier}")
for late in missing_shipments(records, now=datetime(2026, 5, 29, 9) + timedelta(days=3)):
    print("ALERT: acknowledged, no ship notice:", late.po_number)
