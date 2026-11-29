from __future__ import annotations

from ..core import Interchange, Segment, Transaction
from ..errors import ValidationError
from ..models import FunctionalAck, SetResult
from ..registry import transaction_set
from .base import TransactionSet

STATUS = {"A": "accepted", "E": "accepted with errors", "P": "partly accepted", "R": "rejected", "M": "rejected, MAC failed", "W": "rejected, security", "X": "rejected, cannot analyze"}


@transaction_set("997")
class FunctionalAck997(TransactionSet):
    set_id = "997"
    functional_id = "FA"

    def build(self, fa: FunctionalAck) -> list[Segment]:
        segs = [Segment("AK1", [fa.functional_id, fa.group_control_number])]
        for s in fa.sets:
            segs.append(Segment("AK2", [s.set_id, s.control_number]))
            segs.extend(Segment("AK3", [e]) for e in s.errors)
            segs.append(Segment("AK5", [s.status]))
        received = fa.received or len(fa.sets)
        accepted = fa.accepted or sum(1 for s in fa.sets if s.status in ("A", "E"))
        segs.append(Segment("AK9", [fa.status, str(received), str(received), str(accepted)]))
        return segs

    def read(self, txn: Transaction) -> FunctionalAck:
        ak1 = self.require(txn, "AK1")
        ak9 = self.require(txn, "AK9")
        if ak9.get(1) not in STATUS:
            raise ValidationError(f"Unknown AK901 status {ak9.get(1)!r}")
        sets: list[SetResult] = []
        for seg in txn.segments:
            if seg.tag == "AK2":
                sets.append(SetResult(seg.get(1), seg.get(2), ""))
            elif seg.tag in ("AK3", "AK4") and sets:
                sets[-1].errors.append("*".join(seg.elements))
            elif seg.tag == "AK5" and sets:
                sets[-1].status = seg.get(1)
        return FunctionalAck(functional_id=ak1.get(1), group_control_number=ak1.get(2), status=ak9.get(1),
                             sets=sets, received=int(ak9.get(2) or 0), accepted=int(ak9.get(4) or 0))

    @staticmethod
    def for_interchange(ic: Interchange, rejected: dict[str, list[str]] | None = None) -> list[FunctionalAck]:
        """Build one 997 per group received. ``rejected`` maps ST02 to error notes."""
        rejected = rejected or {}
        acks = []
        for g in ic.groups:
            results = [SetResult(t.set_id, t.control_number, "R" if t.control_number in rejected else "A",
                                 rejected.get(t.control_number, [])) for t in g.transactions]
            ok = sum(1 for r in results if r.status == "A")
            status = "A" if ok == len(results) else "R" if ok == 0 else "P"
            acks.append(FunctionalAck(g.functional_id, g.control_number, status, results, len(results), ok))
        return acks
