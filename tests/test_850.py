from decimal import Decimal

import pytest
from conftest import BUYER, NOW, SUPPLIER, drop_segment

from x12kit import OrderLine, PurchaseOrder, ValidationError, build, parse, read


def test_850_round_trip(po, store):
    raw = build("850", po, sender=BUYER, receiver=SUPPLIER, store=store, now=NOW)
    (txn, back), = read(raw)
    assert txn.set_id == "850"
    assert back.po_number == "58213-0" and back.order_type == "DS" and back.date == "20260529"
    assert [l.vendor_part for l in back.lines] == ["GLV-NIT-M-100", "GZ-4X4-12P"]
    assert back.lines[0].quantity == Decimal(40) and back.lines[0].unit_price == Decimal("7.45")
    assert back.lines[0].buyer_part == "BP-1" and back.lines[0].description == "Nitrile exam gloves M"
    assert back.parties[0].name == "Lakeside Family Clinic" and back.parties[0].postal_code == "62701"


def test_850_golden_file(po, store):
    raw = build("850", po, sender=BUYER, receiver=SUPPLIER, store=store, now=NOW, test=True)
    expected = open(__file__.replace("test_850.py", "fixtures/golden_850.edi")).read().strip()
    assert raw == expected


def test_850_envelope_numbers_and_group(po, store):
    raw = build("850", po, sender=BUYER, receiver=SUPPLIER, store=store, now=NOW)
    ic = parse(raw)
    assert ic.control_number == "000000001" and ic.groups[0].functional_id == "PO"
    assert ic.groups[0].transactions[0].control_number == "0001" and ic.usage == "P" and ic.ack_requested == "1"


def test_several_pos_in_one_interchange(po, store):
    other = PurchaseOrder("58214-0", "20260529", [OrderLine("1", Decimal(1), "EA", Decimal(2), "X")])
    ic = parse(build("850", [po, other], sender=BUYER, receiver=SUPPLIER, store=store, now=NOW))
    assert [t.control_number for t in ic.groups[0].transactions] == ["0001", "0002"]


def test_numbers_are_written_without_trailing_zeros(store):
    po = PurchaseOrder("1", "20260529", [OrderLine("1", Decimal("100.0"), "EA", Decimal("7.40"), "X")])
    raw = build("850", po, sender=BUYER, receiver=SUPPLIER, store=store, now=NOW)
    assert "PO1*1*100*EA*7.4**VP*X~" in raw


def test_empty_po_is_refused(store):
    with pytest.raises(ValidationError, match="no lines"):
        build("850", PurchaseOrder("1", "20260529", []), sender=BUYER, receiver=SUPPLIER, store=store)


def test_zero_quantity_is_refused(store):
    po = PurchaseOrder("1", "20260529", [OrderLine("1", Decimal(0), "EA", Decimal(1), "X")])
    with pytest.raises(ValidationError, match="quantity"):
        build("850", po, sender=BUYER, receiver=SUPPLIER, store=store)


def test_unknown_unit_is_refused_not_guessed(store):
    po = PurchaseOrder("1", "20260529", [OrderLine("1", Decimal(1), "SLEEVE", Decimal(1), "X")])
    with pytest.raises(ValidationError, match="SLEEVE"):
        build("850", po, sender=BUYER, receiver=SUPPLIER, store=store)


def test_unit_aliases_are_mapped(store):
    po = PurchaseOrder("1", "20260529", [OrderLine("1", Decimal(1), "case", Decimal(1), "X")])
    assert "*CA*" in build("850", po, sender=BUYER, receiver=SUPPLIER, store=store, now=NOW)


def test_ctt_mismatch_is_caught(po, store):
    raw = build("850", po, sender=BUYER, receiver=SUPPLIER, store=store, now=NOW).replace("CTT*2", "CTT*3")
    with pytest.raises(ValidationError, match="CTT01"):
        read(raw)


def test_bad_quantity_is_caught(po, store):
    raw = build("850", po, sender=BUYER, receiver=SUPPLIER, store=store, now=NOW).replace("PO1*1*40*", "PO1*1*forty*")
    with pytest.raises(ValidationError, match="PO102"):
        read(raw)


def test_missing_beg_is_caught(po, store):
    raw = drop_segment(build("850", po, sender=BUYER, receiver=SUPPLIER, store=store, now=NOW), "BEG*")
    with pytest.raises(ValidationError, match="BEG"):
        read(raw)


def test_non_usd_currency_adds_cur(store):
    po = PurchaseOrder("1", "20260529", [OrderLine("1", Decimal(1), "EA", Decimal(1), "X")], currency="CAD")
    assert "CUR*BY*CAD~" in build("850", po, sender=BUYER, receiver=SUPPLIER, store=store, now=NOW)
