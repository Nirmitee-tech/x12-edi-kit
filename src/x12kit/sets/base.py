from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any, ClassVar

from ..core import Segment, Transaction
from ..errors import ValidationError


class TransactionSet:
    """A plugin that builds and reads one X12 transaction set.

    Subclasses set ``set_id`` and ``functional_id`` and implement
    ``build`` (document -> segments between ST and SE) and ``read``
    (Transaction -> document).
    """

    set_id: ClassVar[str] = ""
    functional_id: ClassVar[str] = ""

    def build(self, doc: Any) -> list[Segment]:
        raise NotImplementedError

    def read(self, txn: Transaction) -> Any:
        raise NotImplementedError

    @staticmethod
    def require(txn: Transaction, tag: str) -> Segment:
        seg = txn.find(tag)
        if seg is None:
            raise ValidationError(f"{txn.set_id} {txn.control_number} is missing its {tag} segment")
        return seg


def dec(value: str, field: str) -> Decimal:
    try:
        return Decimal(value)
    except (InvalidOperation, TypeError):
        raise ValidationError(f"{field} must be a number, got {value!r}") from None


def num(value: Decimal) -> str:
    """X12 numbers: no trailing zeros, no exponent."""
    text = format(value.normalize(), "f")
    return text
