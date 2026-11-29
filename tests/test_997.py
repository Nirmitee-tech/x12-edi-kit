from conftest import BUYER, NOW, SUPPLIER

from x12kit import FunctionalAck, SetResult, acknowledge, build, parse, read


def test_997_round_trip(store):
    fa = FunctionalAck("PO", "412", "A", [SetResult("850", "0001", "A")])
    (txn, back), = read(build("997", fa, sender=SUPPLIER, receiver=BUYER, store=store, now=NOW))
    assert back.group_control_number == "412" and back.status == "A"
    assert back.sets[0].control_number == "0001" and back.received == 1 and back.accepted == 1


def test_acknowledge_accepts_good_sets(po, store):
    raw = build("850", po, sender=BUYER, receiver=SUPPLIER, store=store, now=NOW)
    ack = acknowledge(raw, sender=SUPPLIER, receiver=BUYER, now=NOW)
    (_, fa), = read(ack)
    gs06 = parse(raw).groups[0].control_number
    assert fa.status == "A" and fa.group_control_number == gs06 and fa.sets[0].status == "A"
    assert parse(ack).ack_requested == "0"  # never ask for an ack of an ack


def test_acknowledge_rejects_a_bad_set_and_partly_accepts(po, store):
    from decimal import Decimal

    from x12kit import OrderLine, PurchaseOrder
    other = PurchaseOrder("2", "20260529", [OrderLine("1", Decimal(1), "EA", Decimal(1), "X")])
    raw = build("850", [po, other], sender=BUYER, receiver=SUPPLIER, store=store, now=NOW).replace("CTT*1~", "CTT*7~")
    (_, fa), = read(acknowledge(raw, sender=SUPPLIER, receiver=BUYER, now=NOW))
    assert fa.status == "P"
    assert [s.status for s in fa.sets] == ["A", "R"]
    assert fa.received == 2 and fa.accepted == 1 and "CTT01" in fa.sets[1].errors[0]


def test_ack_keeps_test_flag(po, store):
    raw = build("850", po, sender=BUYER, receiver=SUPPLIER, store=store, now=NOW, test=True)
    assert parse(acknowledge(raw, sender=SUPPLIER, receiver=BUYER, now=NOW)).is_test


def test_997_rejection_reads_errors(store):
    fa = FunctionalAck("PO", "9", "R", [SetResult("850", "0003", "R", ["PO1*2*7"])])
    (_, back), = read(build("997", fa, sender=SUPPLIER, receiver=BUYER, store=store, now=NOW))
    assert back.status == "R" and back.sets[0].errors == ["PO1*2*7"] and back.accepted == 0
