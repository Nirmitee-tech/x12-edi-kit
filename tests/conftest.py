import os
import re
import sys
from datetime import datetime
from decimal import Decimal

import pytest

# pyas2lib uses oscrypto. On macOS oscrypto defaults to the Security framework,
# which refuses some CMS operations. Point it at OpenSSL when one is installed.
if sys.platform == "darwin":
    for prefix in ("/opt/homebrew/opt/openssl@3/lib", "/usr/local/opt/openssl@3/lib"):
        if os.path.exists(f"{prefix}/libcrypto.dylib"):
            try:
                import oscrypto
                oscrypto.use_openssl(f"{prefix}/libcrypto.dylib", f"{prefix}/libssl.dylib")
            except Exception:
                pass
            break

from x12kit import MemoryStore, OrderLine, Party, PurchaseOrder, TradingPartner

NOW = datetime(2026, 5, 29, 23, 14)
BUYER = TradingPartner("DISTRIBUTOR", "ZZ")
SUPPLIER = TradingPartner("SUPPLIER", "ZZ")


@pytest.fixture
def store():
    return MemoryStore()


@pytest.fixture
def po():
    return PurchaseOrder(
        po_number="58213-0", date="20260529", order_type="DS",
        parties=[Party("ST", "Lakeside Family Clinic", "92", "LFC01", ["12 Main St"], "Springfield", "IL", "62701", "US")],
        lines=[
            OrderLine("1", Decimal(40), "BX", Decimal("7.45"), "GLV-NIT-M-100", "BP-1", "Nitrile exam gloves M", "supplier-a"),
            OrderLine("2", Decimal(15), "PK", Decimal("9.20"), "GZ-4X4-12P", description="Gauze 4x4", supplier="supplier-a"),
        ],
    )


def drop_segment(raw, prefix):
    """Remove the first segment starting with prefix and fix SE01."""
    start = raw.index(prefix)
    end = raw.index("~", start) + 1
    raw = raw[:start] + raw[end:]
    return re.sub(r"SE\*(\d+)\*", lambda m: f"SE*{int(m.group(1)) - 1}*", raw, count=1)
