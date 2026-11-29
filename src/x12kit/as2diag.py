"""Explain what is inside an AS2 payload after decryption.

During a cutover the usual errors ("must be signed", "authentication failed")
do not say what the partner actually sent. ``inspect_mime`` reads the
decrypted MIME and names the structure, so one log line can settle whether
the partner signed the message and how.
"""
from __future__ import annotations

from dataclasses import dataclass
from email import message_from_bytes
from email.policy import compat32


@dataclass
class PayloadReport:
    content_type: str
    smime_type: str
    signed: str  # "detached", "opaque", "none"
    micalg: str
    inner_content_type: str

    def explain(self) -> str:
        if self.signed == "detached":
            return f"Signed with a detached signature (micalg={self.micalg or 'not given'}). Content: {self.inner_content_type}."
        if self.signed == "opaque":
            return "Signed as opaque pkcs7-mime signed-data. Many AS2 stacks expect detached multipart/signed instead."
        return (f"No signature wrapper. The partner sent {self.content_type} unsigned. "
                "If you require signed messages, ask the partner to enable signing (SHA-256, detached).")


def inspect_mime(decrypted: bytes) -> PayloadReport:
    msg = message_from_bytes(decrypted, policy=compat32)
    ctype = (msg.get_content_type() or "").lower()
    smime = (msg.get_param("smime-type") or "").lower() if msg.get_param("smime-type") else ""
    if ctype == "multipart/signed":
        parts = msg.get_payload()
        inner = parts[0].get_content_type() if isinstance(parts, list) and parts else ""
        return PayloadReport(ctype, smime, "detached", str(msg.get_param("micalg") or ""), inner)
    if ctype in ("application/pkcs7-mime", "application/x-pkcs7-mime") and smime == "signed-data":
        return PayloadReport(ctype, smime, "opaque", "", "")
    return PayloadReport(ctype, smime, "none", "", ctype)


def mic_is_strong(micalg: str) -> bool:
    return micalg.lower().replace("-", "") in ("sha256", "sha384", "sha512")
