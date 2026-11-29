"""Command line: x12kit parse | ack | validate | plugins."""
from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from decimal import Decimal
from pathlib import Path

from . import __version__
from .envelope import TradingPartner, acknowledge, read
from .errors import X12Error
from .registry import registry


def _jsonable(obj):
    if dataclasses.is_dataclass(obj):
        return {k: _jsonable(v) for k, v in dataclasses.asdict(obj).items()}
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, Decimal):
        return str(obj)
    return obj


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="x12kit", description="Read, check and acknowledge X12 EDI files.")
    ap.add_argument("--version", action="version", version=f"x12kit {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("parse", help="print every transaction as JSON")
    p.add_argument("file")
    v = sub.add_parser("validate", help="check envelopes and sets, exit 1 on the first problem")
    v.add_argument("file")
    a = sub.add_parser("ack", help="print the 997 for a file you received")
    a.add_argument("file")
    a.add_argument("--me", required=True, help="your ISA id")
    a.add_argument("--partner", required=True, help="their ISA id")
    sub.add_parser("plugins", help="list registered plugins")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "plugins":
            for kind in ("sets", "stores", "transports"):
                print(f"{kind}: {', '.join(registry.names(kind))}")
            return 0
        raw = Path(args.file).read_bytes()
        if args.cmd == "parse":
            docs = [{"set": t.set_id, "control_number": t.control_number, "document": _jsonable(d)} for t, d in read(raw)]
            print(json.dumps(docs, indent=2))
        elif args.cmd == "validate":
            n = len(read(raw))
            print(f"OK: {n} transaction set(s)")
        elif args.cmd == "ack":
            print(acknowledge(raw, sender=TradingPartner(args.me), receiver=TradingPartner(args.partner)))
        return 0
    except X12Error as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
