import threading

import pytest

from x12kit import MemoryStore, SQLiteStore
from x12kit.control import ControlNumberStore, isa_number, st_number


@pytest.mark.parametrize("make", [MemoryStore, SQLiteStore])
def test_numbers_are_per_partner_and_kind(make):
    s = make()
    assert [s.next("a", "isa"), s.next("a", "isa"), s.next("b", "isa"), s.next("a", "st")] == [1, 2, 1, 1]


@pytest.mark.parametrize("make", [MemoryStore, SQLiteStore])
def test_isa_wraps_after_nine_digits(make):
    s = make()
    if isinstance(s, MemoryStore):
        s._values[("a", "isa")] = 999_999_999
    else:
        s._conn.execute("INSERT INTO x12_control VALUES ('a','isa',999999999)")
    assert s.next("a", "isa") == 1


def test_formatting():
    s = MemoryStore()
    assert isa_number(s, "p") == "000000001" and st_number(s, "p") == "0001"


def test_unknown_kind_is_refused():
    with pytest.raises(ValueError):
        MemoryStore().next("a", "bogus")


def test_sqlite_survives_reopen(tmp_path):
    path = str(tmp_path / "cn.db")
    SQLiteStore(path).next("a", "gs")
    assert SQLiteStore(path).next("a", "gs") == 2


@pytest.mark.parametrize("make", [MemoryStore, SQLiteStore])
def test_no_duplicates_under_threads(make):
    s = make()
    seen, lock = [], threading.Lock()

    def work():
        for _ in range(200):
            v = s.next("p", "st")
            with lock:
                seen.append(v)

    threads = [threading.Thread(target=work) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(seen) == len(set(seen)) == 1600


def test_stores_satisfy_protocol():
    assert isinstance(MemoryStore(), ControlNumberStore) and isinstance(SQLiteStore(), ControlNumberStore)
