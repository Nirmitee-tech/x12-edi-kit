"""Split one customer order into one purchase order per supplier."""
from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, replace

from .models import OrderLine, PurchaseOrder


@dataclass
class SubOrder:
    supplier: str
    po: PurchaseOrder
    via_edi: bool


def split_order(po: PurchaseOrder, *, supplier_of: Callable[[OrderLine], str] | None = None,
                is_edi_supplier: Callable[[str], bool] = lambda s: True) -> list[SubOrder]:
    """Group lines by supplier. Each group becomes PO number "{po}-{index}" in
    first-seen order, so the same order always splits the same way.
    Suppliers for which ``is_edi_supplier`` is False are marked for the manual path."""
    supplier_of = supplier_of or (lambda line: line.supplier)
    groups: OrderedDict[str, list[OrderLine]] = OrderedDict()
    for line in po.lines:
        key = supplier_of(line)
        if not key:
            raise ValueError(f"Line {line.line} of {po.po_number} has no supplier")
        groups.setdefault(key, []).append(line)
    return [SubOrder(s, replace(po, po_number=f"{po.po_number}-{i}", lines=lines), is_edi_supplier(s))
            for i, (s, lines) in enumerate(groups.items())]


def placement(subs: list[SubOrder]) -> str:
    """EO: every part went by EDI. ML: none did. EOML: mixed."""
    edi = [s.via_edi for s in subs]
    return "EO" if all(edi) else "ML" if not any(edi) else "EOML"
