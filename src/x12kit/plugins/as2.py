"""AS2 transport on top of pyas2lib (install with ``pip install x12-edi-kit[as2]``).

Defaults are strict on purpose: messages are signed and encrypted both ways,
SHA-256 is used for the signature, and unsigned inbound messages are refused.
Relaxing ``require_signed_inbound`` would make a stubborn partner error go
away and would also let anyone post a forged order.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..as2diag import PayloadReport
from ..errors import PluginError, SecurityError
from ..registry import transport
from ..transport import Receipt

try:  # optional dependency
    import pyas2lib as _as2
except ImportError:  # pragma: no cover - exercised when the extra is missing
    _as2 = None


def _need() -> None:
    if _as2 is None:
        raise PluginError("The AS2 transport needs pyas2lib. Install with: pip install 'x12-edi-kit[as2]'")


@dataclass
class AS2Identity:
    as2_name: str
    key_pem: bytes  # private key + certificate, PEM
    key_password: str | None = None


@dataclass
class AS2Partner:
    as2_name: str
    url: str
    cert_pem: bytes
    sign: bool = True
    encrypt: bool = True
    mdn_mode: str = "SYNC"
    digest_alg: str = "sha256"
    enc_alg: str = "aes_256_cbc"
    require_signed_inbound: bool = True


@transport("as2")
class AS2Transport:
    def __init__(self, me: AS2Identity, partners: dict[str, AS2Partner],
                 post: Callable[[str, dict[str, str], bytes], tuple[int, dict[str, str], bytes]] | None = None) -> None:
        _need()
        self.me = me
        self.partners = partners
        self._post = post or self._http_post

    # pyas2lib objects -------------------------------------------------
    def _org(self):
        return _as2.Organization(as2_name=self.me.as2_name, sign_key=self.me.key_pem,
                                 sign_key_pass=self.me.key_password, decrypt_key=self.me.key_pem,
                                 decrypt_key_pass=self.me.key_password, mdn_url=None)

    def _partner(self, p: AS2Partner):
        return _as2.Partner(as2_name=p.as2_name, verify_cert=p.cert_pem, encrypt_cert=p.cert_pem,
                            sign=p.sign, encrypt=p.encrypt, enc_alg=p.enc_alg, digest_alg=p.digest_alg, mdn_mode=p.mdn_mode,
                            mdn_digest_alg=p.digest_alg, validate_certs=False)

    @staticmethod
    def _http_post(url: str, headers: dict[str, str], body: bytes):
        import urllib.request
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, dict(resp.headers), resp.read()

    # sending ----------------------------------------------------------
    def build(self, payload: bytes, *, partner: str, filename: str = "order.edi"):
        p = self.partners[partner]
        msg = _as2.Message(self._org(), self._partner(p))
        msg.build(payload, filename=filename, content_type="application/edi-x12")
        return msg

    def send(self, payload: bytes, *, partner: str, filename: str = "order.edi") -> Receipt:
        msg = self.build(payload, partner=partner, filename=filename)
        p = self.partners[partner]
        status, headers, body = self._post(p.url, dict(msg.headers), msg.content)
        if status >= 400:
            return Receipt(msg.message_id, False, f"HTTP {status}")
        if p.mdn_mode != "SYNC":
            return Receipt(msg.message_id, True, "sent, waiting for async MDN")
        mdn = _as2.Mdn()
        status_text, detail = mdn.parse(_raw(headers, body), find_message_cb=lambda mid, rid: msg)
        # pyas2lib reports 'processed' or 'processed/error'; a delivery
        # receipt can still carry a rejection.
        ok = str(status_text).lower() == "processed"
        return Receipt(msg.message_id, ok, f"{status_text} {detail or ''}".strip(), headers)

    # receiving --------------------------------------------------------
    def receive(self, headers: dict[str, str], body: bytes) -> tuple[bytes, bytes, dict[str, str]]:
        """Parse an inbound AS2 POST. Returns (edi_payload, mdn_body, mdn_headers).
        Raises SecurityError for unsigned input when signing is required."""
        msg = _as2.Message()
        status, exc, mdn = msg.parse(
            _raw(headers, body),
            find_org_cb=lambda name: self._org() if name == self.me.as2_name else None,
            find_partner_cb=lambda name: self._partner(self._by_name(name)),
        )
        partner = self._by_name(msg.sender.as2_name) if msg.sender else None
        if status != "processed":
            raise SecurityError(f"AS2 message refused: {status}: {exc}")
        if partner and partner.require_signed_inbound and not msg.signed:
            raise SecurityError("Partner sent an unsigned message. Signing is required.")
        return msg.content, (mdn.content if mdn else b""), (dict(mdn.headers) if mdn else {})

    def _by_name(self, name: str) -> AS2Partner:
        for p in self.partners.values():
            if p.as2_name == name:
                return p
        raise SecurityError(f"Unknown AS2 partner {name!r}")


def _raw(headers: dict[str, str], body: bytes) -> bytes:
    head = "".join(f"{k}: {v}\r\n" for k, v in headers.items()).encode()
    return head + b"\r\n" + body


__all__ = ["AS2Identity", "AS2Partner", "AS2Transport", "PayloadReport"]
