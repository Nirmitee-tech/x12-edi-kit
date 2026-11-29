"""Control numbers for ISA13, GS06 and ST02.

Each trading partner gets its own sequence. Stores are plugins: anything that
implements ControlNumberStore works, so a database, Redis or a file can be
used. Two stores ship with x12kit: in memory and SQLite.
"""
from __future__ import annotations

import sqlite3
import threading
from typing import Protocol, runtime_checkable

KINDS = ("isa", "gs", "st")
MAX = {"isa": 999_999_999, "gs": 999_999_999, "st": 9_999}


@runtime_checkable
class ControlNumberStore(Protocol):
    def next(self, partner: str, kind: str) -> int:
        """Return the next number for this partner and kind, starting at 1."""


def _check(kind: str) -> None:
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}, got {kind!r}")


class MemoryStore:
    """Thread-safe store for tests and short-lived jobs."""

    def __init__(self) -> None:
        self._values: dict[tuple[str, str], int] = {}
        self._lock = threading.Lock()

    def next(self, partner: str, kind: str) -> int:
        _check(kind)
        with self._lock:
            value = self._values.get((partner, kind), 0) + 1
            if value > MAX[kind]:
                value = 1
            self._values[(partner, kind)] = value
            return value


class SQLiteStore:
    """Durable store. One row per partner and kind, updated in a transaction."""

    def __init__(self, path: str = ":memory:") -> None:
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._lock = threading.Lock()
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS x12_control (partner TEXT, kind TEXT, value INTEGER, PRIMARY KEY (partner, kind))"
        )

    def next(self, partner: str, kind: str) -> int:
        _check(kind)
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("BEGIN IMMEDIATE")
            row = cur.execute("SELECT value FROM x12_control WHERE partner=? AND kind=?", (partner, kind)).fetchone()
            value = (row[0] if row else 0) + 1
            if value > MAX[kind]:
                value = 1
            cur.execute("INSERT OR REPLACE INTO x12_control VALUES (?,?,?)", (partner, kind, value))
            cur.execute("COMMIT")
            return value


def isa_number(store: ControlNumberStore, partner: str) -> str:
    return str(store.next(partner, "isa")).zfill(9)


def gs_number(store: ControlNumberStore, partner: str) -> str:
    return str(store.next(partner, "gs"))


def st_number(store: ControlNumberStore, partner: str) -> str:
    return str(store.next(partner, "st")).zfill(4)
