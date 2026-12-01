from decimal import Decimal

import pytest
from conftest import BUYER, NOW, SUPPLIER, drop_segment

from x12kit import AckLine, Invoice, InvoiceLine, POAcknowledgment, ShipLine, ShipNotice, ValidationError, build, read


def one(raw):
    (txn, doc), = read(raw)
    return doc


def ack():
    return POAcknowledgment("58213-0", "20260529", "AC", [
        AckLine("1", "IA", Decimal(40), "BX", "GLV-NIT-M-100"),
        AckLine("2", "IB", Decimal(15), "PK", "GZ-4X4-12P", "20261204"),
    ])


def test_855_round_trip(store):
    back = one(build("855", ack(), sender=SUPPLIER, receiver=BUYER, store=store, now=NOW))
    assert back.po_number == "58213-0" and back.ack_type == "AC"
    assert [(l.line, l.status, l.date) for l in back.lines] == [("1", "IA", ""), ("2", "IB", "20261204")]
    assert back.lines[1].vendor_part == "GZ-4X4-12P"


def test_855_unknown_status_is_refused_on_build(store):
    bad = POAcknowledgment("1", "20260529", lines=[AckLine("1", "ZZ", Decimal(1), "EA")])
    with pytest.raises(ValidationError, match="ACK01"):
        build("855", bad, sender=SUPPLIER, receiver=BUYER, store=store)


def test_855_unknown_status_is_refused_on_read(store):
    raw = build("855", ack(), sender=SUPPLIER, receiver=BUYER, store=store, now=NOW).replace("ACK*IA", "ACK*Q9")
    with pytest.raises(ValidationError, match="Q9"):
        read(raw)


def test_855_ack_before_line_is_refused():
    from x12kit import parse
    from x12kit.sets import POAck855
    raw = ("ISA*00*          *00*          *ZZ*SUPPLIER       *ZZ*DISTRIBUTOR    *260529*2314*U*00401*000000001*0*P*>~"
           "GS*PR*SUPPLIER*DISTRIBUTOR*20260529*2314*1*X*004010~ST*855*0001~BAK*00*AC*1*20260529~ACK*IA*1*EA~SE*4*0001~"
           "GE*1*1~IEA*1*000000001~")
    with pytest.raises(ValidationError, match="before any PO1"):
        POAck855().read(parse(raw).groups[0].transactions[0])


def asn():
    return ShipNotice("SHP7731", "20260530", "58213-0", "CARRIER", ["773122084100", "773122084101"],
                      [ShipLine("1", "GLV-NIT-M-100", Decimal(40), "BX")])


def test_856_round_trip(store):
    back = one(build("856", asn(), sender=SUPPLIER, receiver=BUYER, store=store, now=NOW))
    assert back.shipment_id == "SHP7731" and back.po_number == "58213-0" and back.carrier == "CARRIER"
    assert back.tracking_numbers == ["773122084100", "773122084101"]
    assert back.lines[0].quantity == Decimal(40) and back.lines[0].vendor_part == "GLV-NIT-M-100"


def test_856_hierarchy_must_point_backwards(store):
    raw = build("856", asn(), sender=SUPPLIER, receiver=BUYER, store=store, now=NOW).replace("HL*2*1*O", "HL*2*9*O")
    with pytest.raises(ValidationError, match="HL 2"):
        read(raw)


def test_856_without_prf_is_refused(store):
    raw = drop_segment(build("856", asn(), sender=SUPPLIER, receiver=BUYER, store=store, now=NOW), "PRF*")
    with pytest.raises(ValidationError, match="PRF"):
        read(raw)


def test_856_duplicate_or_empty_hl_id_is_refused(store):
    dup = build("856", asn(), sender=SUPPLIER, receiver=BUYER, store=store, now=NOW).replace("HL*3*2*I", "HL*2*1*I")
    with pytest.raises(ValidationError, match="Duplicate HL01"):
        read(dup)
    empty = build("856", asn(), sender=SUPPLIER, receiver=BUYER, store=store, now=NOW).replace("HL*3*2*I", "HL**2*I")
    with pytest.raises(ValidationError, match="missing its HL01"):
        read(empty)


def test_856_orphan_lin_or_sn1_is_refused(store):
    no_sn1 = drop_segment(build("856", asn(), sender=SUPPLIER, receiver=BUYER, store=store, now=NOW), "SN1*")
    with pytest.raises(ValidationError, match="matching SN1"):
        read(no_sn1)
    no_lin = drop_segment(build("856", asn(), sender=SUPPLIER, receiver=BUYER, store=store, now=NOW), "LIN*")
    with pytest.raises(ValidationError, match="before any LIN"):
        read(no_lin)


def invoice(total=None):
    return Invoice("INV-88412", "20260601", "58213-0",
                   [InvoiceLine("1", Decimal(40), "BX", Decimal("7.45"), "GLV-NIT-M-100")], total)


def test_810_round_trip_and_tds_in_cents(store):
    raw = build("810", invoice(), sender=SUPPLIER, receiver=BUYER, store=store, now=NOW)
    assert "TDS*29800~" in raw
    back = one(raw)
    assert back.invoice_number == "INV-88412" and back.total == Decimal(298) and back.po_number == "58213-0"


def test_810_total_that_disagrees_with_lines_is_caught(store):
    raw = build("810", invoice(Decimal(300)), sender=SUPPLIER, receiver=BUYER, store=store, now=NOW)
    with pytest.raises(ValidationError, match="does not match"):
        read(raw)


def test_810_check_can_be_turned_off(store):
    from x12kit import parse
    from x12kit.sets import Invoice810
    raw = build("810", invoice(Decimal(300)), sender=SUPPLIER, receiver=BUYER, store=store, now=NOW)
    txn = parse(raw).groups[0].transactions[0]
    assert Invoice810().read(txn, check_total=False).total == Decimal(300)
