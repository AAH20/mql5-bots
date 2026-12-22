"""Tamper-evident provenance: real hashlib digests of real bytes."""
from __future__ import annotations
import hashlib
from dataclasses import dataclass
from typing import Any


def sha256_bytes(data: bytes) -> str:
    """The real digest. Never a fabricated or constant value."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass(frozen=True)
class Provenance:
    spec_sha256: str
    input_sha256: str
    source_commit: str
    created_utc: str

    def verify(self, spec_bytes: bytes, input_bytes: bytes) -> bool:
        """True only when BOTH digests match. One mutated byte fails it."""
        return (sha256_bytes(spec_bytes) == self.spec_sha256
                and sha256_bytes(input_bytes) == self.input_sha256)
