import pytest

from x12kit import EnvelopeError, ParseError, parse, render
from x12kit.core import Delimiters, Segment

ISA = "ISA*00*          *00*          *ZZ*DISTRIBUTOR    *ZZ*SUPPLIER       *260529*2314*U*00401*000000412*0*T*>~"


def body(*segs):
    return ISA + "GS*PO*DISTRIBUTOR*SUPPLIER*20260529*2314*412*X*004010~" + "".join(segs) + "GE*1*412~IEA*1*000000412~"


GOOD = body("ST*850*0001~BEG*00*SA*1**20260529~PO1*1*1*EA*1**VP*X~CTT*1~SE*5*0001~")


def test_isa_is_106_chars():
    assert len(ISA) == 106


def test_delimiters_from_isa():
    d = Delimiters.from_isa(GOOD)
    assert (d.element, d.component, d.segment) == ("*", ">", "~")


def test_custom_delimiters_are_read_from_isa():
    raw = GOOD.replace("*", "|").replace("~", "\n").replace("|>\n", "|:\n", 1)
    ic = parse(raw)
    assert ic.delimiters.element == "|" and ic.delimiters.segment == "\n" and ic.delimiters.component == ":"
    assert ic.groups[0].transactions[0].set_id == "850"


def test_parse_reads_envelope():
    ic = parse(GOOD)
    assert ic.sender_id == "DISTRIBUTOR" and ic.receiver_id == "SUPPLIER"
    assert ic.control_number == "000000412" and ic.is_test
    g = ic.groups[0]
    assert g.functional_id == "PO" and g.control_number == "412" and g.version == "004010"


def test_bytes_and_bom_and_newlines_are_accepted():
    raw = ("﻿" + GOOD.replace("~", "~\r\n")).encode()
    assert parse(raw).groups[0].transactions[0].control_number == "0001"


def test_short_isa_is_refused():
    with pytest.raises(ParseError):
        parse("ISA*00*short~")


def test_not_isa_is_refused():
    with pytest.raises(ParseError):
        parse("GS*PO" + " " * 120)


@pytest.mark.parametrize("bad,msg", [
    (GOOD.replace("SE*5*0001", "SE*4*0001"), "SE01"),
    (GOOD.replace("SE*5*0001", "SE*5*0002"), "SE02"),
    (GOOD.replace("GE*1*412", "GE*2*412"), "GE01"),
    (GOOD.replace("GE*1*412", "GE*1*413"), "GE02"),
    (GOOD.replace("IEA*1*000000412", "IEA*1*000000413"), "IEA02"),
    (GOOD.replace("IEA*1*", "IEA*2*"), "IEA01"),
])
def test_count_and_control_mismatches_are_caught(bad, msg):
    with pytest.raises(EnvelopeError, match=msg):
        parse(bad)


def test_lenient_mode_skips_count_checks():
    bad = GOOD.replace("SE*5*0001", "SE*9*0001")
    assert parse(bad, strict=False).groups[0].transactions[0].segments[-1].tag == "SE"


def test_missing_iea_is_caught():
    with pytest.raises(EnvelopeError):
        parse(GOOD.replace("IEA*1*000000412~", ""))


def test_segment_outside_transaction_is_caught():
    with pytest.raises(EnvelopeError, match="outside"):
        parse(body("BEG*00~"))


def test_nested_st_is_caught():
    with pytest.raises(EnvelopeError, match="before SE"):
        parse(body("ST*850*0001~ST*850*0002~"))


def test_render_recomputes_counts():
    ic = parse(GOOD)
    ic.groups[0].transactions[0].segments.insert(2, Segment("PID", ["F", "", "", "", "note"]))
    out = render(ic)
    assert "SE*6*0001~" in out
    assert parse(out).groups[0].transactions[0].find("PID").get(5) == "note"


def test_render_round_trip_is_stable():
    assert render(parse(GOOD)) == GOOD


def test_trailing_empty_elements_are_dropped():
    assert Segment("N1", ["ST", "Clinic", "", ""]).render(Delimiters()) == "N1*ST*Clinic~"


def test_segment_get_uses_one_based_positions():
    s = Segment("BEG", ["00", "SA", "58213"])
    assert s.get(3) == "58213" and s.get(9, "x") == "x"


def test_components():
    s = Segment("SV1", ["HC>99213"])
    assert s.components(1, Delimiters()) == ["HC", "99213"]


def test_version_00501_reads_repetition_separator():
    raw = GOOD.replace("*U*00401*", "*^*00501*")
    assert parse(raw).delimiters.repetition == "^"


def test_colliding_isa_delimiters_are_refused():
    colliding_component = GOOD[:104] + "*" + GOOD[105:]
    with pytest.raises(ParseError, match="distinct"):
        parse(colliding_component)
    colliding_segment = GOOD[:105] + "*" + GOOD[106:]
    with pytest.raises(ParseError, match="distinct"):
        parse(colliding_segment)
