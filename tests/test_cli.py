import json

from conftest import BUYER, NOW, SUPPLIER

from x12kit import build
from x12kit.cli import main


def write(tmp_path, po, store, **kw):
    p = tmp_path / "po.edi"
    p.write_text(build("850", po, sender=BUYER, receiver=SUPPLIER, store=store, now=NOW, **kw))
    return str(p)


def test_parse_prints_json(tmp_path, po, store, capsys):
    assert main(["parse", write(tmp_path, po, store)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out[0]["set"] == "850" and out[0]["document"]["po_number"] == "58213-0"
    assert out[0]["document"]["lines"][0]["quantity"] == "40"


def test_validate_ok_and_error(tmp_path, po, store, capsys):
    path = write(tmp_path, po, store)
    assert main(["validate", path]) == 0
    bad = tmp_path / "bad.edi"
    bad.write_text(open(path).read().replace("CTT*2", "CTT*5"))
    assert main(["validate", str(bad)]) == 1
    assert "CTT01" in capsys.readouterr().err


def test_ack_prints_997(tmp_path, po, store, capsys):
    assert main(["ack", write(tmp_path, po, store), "--me", "SUPPLIER", "--partner", "DISTRIBUTOR"]) == 0
    assert "ST*997*" in capsys.readouterr().out


def test_plugins_lists_sets(capsys):
    assert main(["plugins"]) == 0
    assert "850" in capsys.readouterr().out
