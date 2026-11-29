from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from x12kit import OrderLine, PurchaseOrder, placement, split_order
from x12kit.match import Candidate, resolve
from x12kit.tracker import PurchaseOrderRecord, State, TransitionError, dedupe_key, mdn_state, missing_shipments


def order():
    L = lambda n, s: OrderLine(n, Decimal(1), "EA", Decimal(1), f"P{n}", supplier=s)
    return PurchaseOrder("12205", "20260529", [L("1", "a"), L("2", "b"), L("3", "a"), L("4", "c")])


def test_split_groups_by_supplier_in_first_seen_order():
    subs = split_order(order())
    assert [(s.supplier, s.po.po_number, [l.line for l in s.po.lines]) for s in subs] == [
        ("a", "12205-0", ["1", "3"]), ("b", "12205-1", ["2"]), ("c", "12205-2", ["4"])]


def test_single_supplier_is_always_dash_zero():
    po = order()
    po.lines = [l for l in po.lines if l.supplier == "a"]
    assert [s.po.po_number for s in split_order(po)] == ["12205-0"]


def test_split_is_deterministic():
    assert [s.po.po_number for s in split_order(order())] == [s.po.po_number for s in split_order(order())]


def test_split_does_not_change_the_original():
    po = order()
    split_order(po)
    assert po.po_number == "12205" and len(po.lines) == 4


def test_line_without_supplier_is_refused():
    po = order()
    po.lines[0].supplier = ""
    with pytest.raises(ValueError, match="no supplier"):
        split_order(po)


def test_placement_flags():
    subs = split_order(order(), is_edi_supplier=lambda s: s in ("a", "b"))
    assert placement(subs) == "EOML"
    assert placement(split_order(order())) == "EO"
    assert placement(split_order(order(), is_edi_supplier=lambda s: False)) == "ML"


T0 = datetime(2026, 5, 29, 9)


def record(state_path):
    r = PurchaseOrderRecord("58213-0", "supplier-a")
    for i, s in enumerate(state_path):
        r.move(s, T0 + timedelta(hours=i))
    return r


def test_happy_path_states():
    r = record([State.QUEUED, State.SENDING, State.SENT, State.DELIVERED, State.ACKNOWLEDGED,
                State.CONFIRMED, State.SHIPPED, State.INVOICED])
    assert r.state == State.INVOICED and len(r.history) == 8


def test_illegal_jump_is_refused():
    with pytest.raises(TransitionError):
        record([State.QUEUED, State.SHIPPED])


def test_invoiced_is_final():
    r = record([State.QUEUED, State.SENDING, State.SENT, State.ACKNOWLEDGED, State.INVOICED])
    with pytest.raises(TransitionError):
        r.move(State.SHIPPED, T0)


def test_partial_shipments_are_allowed():
    record([State.QUEUED, State.SENDING, State.SENT, State.ACKNOWLEDGED, State.SHIPPED, State.SHIPPED])


@pytest.mark.parametrize("text,state", [
    ("automatic-action/MDN-sent-automatically; processed", State.DELIVERED),
    ("processed/warning: duplicate-document", State.DELIVERED),
    ("automatic-action/MDN-sent-automatically; processed/error: authentication-failed", State.REJECTED_BY_TRANSPORT),
    ("processed/error: decryption-failed", State.REJECTED_BY_TRANSPORT),
    ("failed/failure: unsupported format", State.REJECTED_BY_TRANSPORT),
])
def test_a_delivery_receipt_can_carry_a_rejection(text, state):
    assert mdn_state(text) == state


def test_missing_shipments():
    late = record([State.QUEUED, State.SENDING, State.SENT, State.ACKNOWLEDGED])
    fresh = record([State.QUEUED, State.SENDING, State.SENT, State.ACKNOWLEDGED])
    fresh.acknowledged_at = T0 + timedelta(days=3)
    shipped = record([State.QUEUED, State.SENDING, State.SENT, State.ACKNOWLEDGED, State.SHIPPED])
    sent_only = record([State.QUEUED, State.SENDING, State.SENT])
    found = missing_shipments([late, fresh, shipped, sent_only], now=T0 + timedelta(days=4))
    assert found == [late]


def test_dedupe_key_ignores_leading_zeros_but_not_content():
    a = dedupe_key("p", "000000412", "997", "0001", "AK1*PO*412")
    assert a == dedupe_key("p", "412", "997", "0001", "AK1*PO*412")
    assert a != dedupe_key("p", "412", "997", "0001", "AK1*PO*413")
    assert a != dedupe_key("q", "412", "997", "0001", "AK1*PO*412")


CANDS = [Candidate("58213-0", "a", "412", ("GLV",)), Candidate("58213-1", "b", "413", ("GZ",)),
         Candidate("60000-0", "a", "500", ("TAPE",))]


def test_match_by_control_number_first():
    m = resolve(control_number="000000413", po_number="60000-0", candidates=CANDS)
    assert (m.po_number, m.method, m.confident) == ("58213-1", "control_number", True)


def test_match_by_po_number():
    m = resolve(po_number="60000-0", candidates=CANDS)
    assert (m.po_number, m.method) == ("60000-0", "po_number") and m.tried == ["po_number"]


def test_match_by_base_po_when_suffix_is_dropped():
    assert resolve(po_number="60000", candidates=CANDS).po_number == "60000-0"


def test_ambiguous_base_po_falls_through():
    m = resolve(po_number="58213", candidates=CANDS)
    assert m.po_number is None and m.method == "none"


def test_item_supplier_match_is_only_a_candidate():
    m = resolve(vendor_parts=["TAPE"], candidates=CANDS)
    assert m.po_number == "60000-0" and m.method == "item_supplier" and m.confident is False


def test_no_match_reports_what_was_tried():
    m = resolve(control_number="999", po_number="1", vendor_parts=["Z"], candidates=CANDS)
    assert m.po_number is None and m.tried == ["control_number", "po_number", "item_supplier"]
