
import pytest
from conftest import BUYER, NOW, SUPPLIER

from x12kit import PluginError, Segment, build, read, registry, transaction_set
from x12kit.registry import Registry
from x12kit.sets import TransactionSet


def test_builtins_are_registered():
    assert {"810", "850", "855", "856", "997"} <= set(registry.names("sets"))
    assert "folder" in registry.names("transports")


def test_custom_set_plugin_round_trips(store):
    @transaction_set("846")
    class Inventory846(TransactionSet):
        set_id, functional_id = "846", "IB"

        def build(self, doc):
            return [Segment("BIA", ["00", "MM", doc["ref"], "20260529"])] + [
                Segment("LIN", ["", "VP", sku]) for sku in doc["skus"]]

        def read(self, txn):
            return {"ref": txn.find("BIA").get(3), "skus": [s.get(3) for s in txn.find_all("LIN")]}

    try:
        raw = build("846", {"ref": "INV1", "skus": ["A", "B"]}, sender=SUPPLIER, receiver=BUYER, store=store, now=NOW)
        assert "GS*IB*" in raw
        (_, doc), = read(raw)
        assert doc == {"ref": "INV1", "skus": ["A", "B"]}
    finally:
        registry._items["sets"].pop("846", None)


def test_duplicate_registration_is_refused():
    r = Registry()
    r.register("sets", "x", object)
    with pytest.raises(PluginError, match="already"):
        r.register("sets", "x", int)
    r.register("sets", "x", int, replace=True)
    assert r._items["sets"]["x"] is int


def test_unknown_plugin_names_the_known_ones():
    with pytest.raises(PluginError, match="Known: .*850"):
        registry.get("sets", "999")


def test_unknown_kind_is_refused():
    with pytest.raises(PluginError):
        Registry().register("widgets", "x", object)


def test_entry_points_are_loaded(monkeypatch):
    class EP:
        name = "860"

        def load(self):
            return "PO-change-plugin"

    import sys
    mod = sys.modules["x12kit.registry"]
    monkeypatch.setattr(mod, "entry_points", lambda group: [EP()] if group == "x12kit.sets" else [])
    r = Registry()
    assert r.get("sets", "860") == "PO-change-plugin"


def test_broken_entry_point_says_which(monkeypatch):
    class EP:
        name = "broken"

        def load(self):
            raise ImportError("no module")

    import sys
    mod = sys.modules["x12kit.registry"]
    monkeypatch.setattr(mod, "entry_points", lambda group: [EP()] if group == "x12kit.transports" else [])
    with pytest.raises(PluginError, match="broken"):
        Registry().get("transports", "folder")


def test_folder_transport_writes_atomically(tmp_path):
    folder = registry.get("transports", "folder")(tmp_path)
    receipt = folder.send(b"ISA...", partner="supplier-a", filename="po.edi")
    assert receipt.delivered and (tmp_path / "supplier-a/outbox/po.edi").read_bytes() == b"ISA..."
    assert not list(tmp_path.rglob("*.part"))
