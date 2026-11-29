"""Folder transport: writes each interchange to a directory. Useful for
tests, for SFTP drop folders synced by another tool, and as a template for
your own transport plugin."""
from __future__ import annotations

import uuid
from pathlib import Path

from ..registry import transport
from ..transport import Receipt


@transport("folder")
class FolderTransport:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def send(self, payload: bytes, *, partner: str, filename: str = "") -> Receipt:
        folder = self.root / partner / "outbox"
        folder.mkdir(parents=True, exist_ok=True)
        message_id = uuid.uuid4().hex
        path = folder / (filename or f"{message_id}.edi")
        tmp = path.with_suffix(path.suffix + ".part")
        tmp.write_bytes(payload)
        tmp.rename(path)  # readers never see half a file
        return Receipt(message_id=message_id, delivered=True, detail=str(path))
