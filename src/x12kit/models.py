"""Plain documents for the order-side transaction sets. No X12 inside."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass
class Party:
    """N1 loop: ST ship-to, BT bill-to, VN vendor, SF ship-from."""

    role: str
    name: str
    id_qualifier: str = ""
    id: str = ""
    address: list[str] = field(default_factory=list)
    city: str = ""
    state: str = ""
    postal_code: str = ""
    country: str = ""


@dataclass
class OrderLine:
    line: str
    quantity: Decimal
    uom: str
    unit_price: Decimal
    vendor_part: str
    buyer_part: str = ""
    description: str = ""
    supplier: str = ""  # used by the order splitter, not sent


@dataclass
class PurchaseOrder:
    po_number: str
    date: str  # CCYYMMDD
    lines: list[OrderLine]
    purpose: str = "00"  # 00 original, 01 cancel, 05 replace
    order_type: str = "SA"  # SA stand-alone, DS drop ship
    parties: list[Party] = field(default_factory=list)
    currency: str = "USD"


@dataclass
class AckLine:
    line: str
    status: str  # IA accepted, IB backordered, IR rejected, IC changed, ...
    quantity: Decimal
    uom: str
    vendor_part: str = ""
    date: str = ""  # promised or backorder date, CCYYMMDD


@dataclass
class POAcknowledgment:
    po_number: str
    date: str
    ack_type: str = "AC"  # AC with detail and change, AD with detail no change, RJ rejected
    lines: list[AckLine] = field(default_factory=list)


@dataclass
class ShipLine:
    line: str
    vendor_part: str
    quantity: Decimal
    uom: str


@dataclass
class ShipNotice:
    shipment_id: str
    date: str
    po_number: str
    carrier: str = ""
    tracking_numbers: list[str] = field(default_factory=list)
    lines: list[ShipLine] = field(default_factory=list)


@dataclass
class InvoiceLine:
    line: str
    quantity: Decimal
    uom: str
    unit_price: Decimal
    vendor_part: str


@dataclass
class Invoice:
    invoice_number: str
    date: str
    po_number: str
    lines: list[InvoiceLine]
    total: Decimal | None = None  # computed when None

    @property
    def computed_total(self) -> Decimal:
        return sum((l.quantity * l.unit_price for l in self.lines), Decimal(0))


@dataclass
class SetResult:
    """One answer inside a 997: AK2 and AK5."""

    set_id: str
    control_number: str
    status: str  # A accepted, E accepted with errors, R rejected
    errors: list[str] = field(default_factory=list)


@dataclass
class FunctionalAck:
    functional_id: str
    group_control_number: str
    status: str  # AK9: A, E, P partly, R
    sets: list[SetResult] = field(default_factory=list)
    received: int = 0
    accepted: int = 0
