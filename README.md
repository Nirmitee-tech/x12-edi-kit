# x12-edi-kit: X12 EDI for Python, with plugins

**x12-edi-kit** is an open-source Python library for building, parsing and validating **X12 EDI** documents: **EDI 850** purchase orders, **EDI 855** purchase order acknowledgments, **EDI 856** advance ship notices, **EDI 810** invoices and **EDI 997** functional acknowledgments. It also ships an **AS2** transport, per-partner control numbers, order splitting for drop ship, and a tracker that finds orders a supplier acknowledged but never shipped.

Every piece is a plugin. You can add a transaction set (for example 846 inventory or 860 PO change), a control-number store or a transport (SFTP, VAN, API) without forking the library.

[![tests](https://github.com/Nirmitee-tech/x12-edi-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/Nirmitee-tech/x12-edi-kit/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.10%20to%203.13-blue)
![license](https://img.shields.io/badge/license-Apache--2.0-green)
![deps](https://img.shields.io/badge/core%20dependencies-0-brightgreen)

```bash
pip install x12-edi-kit           # core, no dependencies
pip install "x12-edi-kit[as2]"    # adds the AS2 transport (pyas2lib)
```

## Why this exists

We built direct supplier EDI for a US medical supply distributor and moved it off a third-party middleware. The middleware delivered orders, but nobody could see retries, receipts or errors, an order with items from two suppliers had no clean path, and a supplier that went quiet was found by the customer first.

This library is a clean-room rewrite of the patterns that made the direct connection reliable. It contains no client code and no client data. Read the story in the [medical supply EDI integration case study](https://nirmitee.io/case-study/medical-supply-edi-integration-middleware-to-direct-as2/).

## What it does

| Need | x12-edi-kit |
|---|---|
| Write an EDI 850 purchase order | `build("850", PurchaseOrder(...))` with ISA, GS and ST envelopes and counts done for you |
| Read 855, 856, 810 and 997 replies | `read(raw)` returns plain Python dataclasses |
| Send a 997 for what you received | `acknowledge(raw)` accepts good sets and rejects broken ones with a reason |
| Control numbers per trading partner | `MemoryStore`, `SQLiteStore`, or your own store plugin |
| Split one order across suppliers | `split_order(po)` gives sub-POs `12205-0`, `12205-1` in a stable order |
| Know when a supplier went quiet | `missing_shipments(records, now=...)` finds 997 or 855 with no 856 |
| Never process the same reply twice | `dedupe_key(...)` for a unique index |
| Match a reply with an unclear sender | `resolve(...)` tries control number, PO number, then item supplier, and says which |
| Send and receive over AS2 | signed and encrypted both ways, SHA-256, unsigned inbound refused by default |
| Debug an AS2 cutover | `inspect_mime(decrypted)` says whether the partner signed, and how |

## Quick start

```python
from decimal import Decimal
from x12kit import OrderLine, PurchaseOrder, SQLiteStore, TradingPartner, build, read, acknowledge

me = TradingPartner("DISTRIBUTOR")
supplier = TradingPartner("SUPPLIER")
store = SQLiteStore("control-numbers.db")

po = PurchaseOrder(
    po_number="58213-0", date="20260529", order_type="DS",
    lines=[OrderLine("1", Decimal("40"), "BX", Decimal("7.45"), "GLV-NIT-M-100", description="Nitrile exam gloves M")],
)
edi_850 = build("850", po, sender=me, receiver=supplier, store=store)

# later, when the supplier answers
for txn, doc in read(reply_text):
    print(txn.set_id, doc)

# and confirm what you received
edi_997 = acknowledge(reply_text, sender=me, receiver=supplier, store=store)
```

Output of `build` (one segment per line for reading):

```text
ISA*00*          *00*          *ZZ*DISTRIBUTOR    *ZZ*SUPPLIER       *260529*2314*U*00401*000000001*1*P*>~
GS*PO*DISTRIBUTOR*SUPPLIER*20260529*2314*1*X*004010~
ST*850*0001~
BEG*00*DS*58213-0**20260529~
PO1*1*40*BX*7.45**VP*GLV-NIT-M-100~
PID*F****Nitrile exam gloves M~
CTT*1~
SE*6*0001~
GE*1*1~
IEA*1*000000001~
```

## Command line

```bash
x12kit validate order.edi                       # envelopes, counts and set rules
x12kit parse reply.edi                          # every transaction as JSON
x12kit ack reply.edi --me DISTRIBUTOR --partner SUPPLIER   # the 997 to send back
x12kit plugins                                  # what is registered
```

## Plugins

Register in code:

```python
from x12kit import Segment, transaction_set
from x12kit.sets import TransactionSet

@transaction_set("846")
class Inventory846(TransactionSet):
    set_id, functional_id = "846", "IB"
    def build(self, doc): return [Segment("BIA", ["00", "MM", doc["ref"], doc["date"]])]
    def read(self, txn): return {"ref": txn.find("BIA").get(3)}
```

Or ship a package and declare an entry point, and x12-edi-kit finds it on install:

```toml
[project.entry-points."x12kit.sets"]
"860" = "my_pkg.po_change:PurchaseOrderChange860"

[project.entry-points."x12kit.stores"]
postgres = "my_pkg.stores:PostgresStore"

[project.entry-points."x12kit.transports"]
sftp = "my_pkg.sftp:SFTPTransport"
```

A store needs one method, `next(partner, kind) -> int`. A transport needs one, `send(payload, partner=..., filename=...) -> Receipt`.

## Order tracking and the alerts that matter

```python
from x12kit.tracker import PurchaseOrderRecord, State, mdn_state, missing_shipments

record.move(State.SENT, now)
record.move(mdn_state("automatic-action/MDN-sent-automatically; processed/error: authentication-failed"), now)
# -> REJECTED_BY_TRANSPORT. A delivery receipt can carry a rejection; "sent" is not "delivered".

late = missing_shipments(all_open_orders, now=now, after=timedelta(days=2))
```

## AS2

```python
from x12kit.plugins.as2 import AS2Identity, AS2Partner, AS2Transport

as2 = AS2Transport(
    AS2Identity("DISTRIBUTOR", key_pem=open("me.pem", "rb").read()),
    {"supplier": AS2Partner("SUPPLIER", "https://supplier.example/as2", cert_pem=open("supplier.cer", "rb").read())},
)
receipt = as2.send(edi_850.encode(), partner="supplier", filename="po-58213-0.edi")
```

Lessons from a real cutover, built in:

* Partner gateways trust one exact certificate per channel. Updating their test channel does not update production.
* Refuse unsigned inbound messages. Accepting them makes a stubborn error go away and lets anyone post a forged order.
* Log what was inside the decrypted message (`inspect_mime`). One line settles "we are signing" versus "no signature found".

## Tested

107 tests cover envelopes and delimiters, every count check, each transaction set round trip, a golden 850 file, unit-of-measure refusal, 997 partial acceptance, thread-safe control numbers, plugin loading, order splitting, the state machine, MDN rejections, reply matching, the CLI, and a full signed and encrypted AS2 exchange with throwaway certificates. CI runs on Python 3.10 to 3.13.

```bash
pip install -e ".[dev,as2]" && pytest
```

## Scope and limits

* Version 004010 (and 00501 envelopes) for the order-side sets. Healthcare claim sets (837, 835, 270/271, 278) are not included; see [x12-fhir-mapper](https://github.com/Nirmitee-tech/x12-fhir-mapper) and [clearinghouse-simulator](https://github.com/Nirmitee-tech/clearinghouse-simulator).
* The built-in sets cover the segments most partners use. Every trading partner has an implementation guide; add a plugin or subclass a set for partner-specific segments.
* Not certified against any partner. Run a test round with each partner before production.

## Built by Nirmitee.io

Nirmitee builds healthcare and supply-chain integrations: [X12 EDI integration services](https://nirmitee.io/healthcare-interoperability/x12-edi-healthcare-integration-services/), [payer and clearinghouse integration](https://nirmitee.io/healthcare-interoperability/payer-clearinghouse-integration/) and [healthcare interoperability](https://nirmitee.io/healthcare-interoperability/). Need help moving off EDI middleware? [Book a 30-minute call](https://cal.com/nirmitee.io/30min).

Licensed under Apache-2.0.
