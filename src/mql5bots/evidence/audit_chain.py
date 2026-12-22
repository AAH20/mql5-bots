"""Tamper-evident hash-chained audit log. Real hash linking, not a fabricated digest."""
from __future__ import annotations
import hashlib
import json
from dataclasses import dataclass
from typing import Any, Dict, List

# sha256 of the empty string: the genesis link.
_GENESIS = hashlib.sha256(b"").hexdigest()


@dataclass(frozen=True)
class AuditEntry:
    index: int
    payload: Any
    prev_hash: str
    entry_hash: str


def _entry_hash(index: int, payload: Any, prev_hash: str) -> str:
    blob = json.dumps({"i": index, "p": payload, "h": prev_hash},
                      sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class AuditChain:
    def __init__(self) -> None:
        self._entries: List[AuditEntry] = []

    def append(self, payload: Any) -> AuditEntry:
        index = len(self._entries)
        prev = self._entries[-1].entry_hash if self._entries else _GENESIS
        entry = AuditEntry(index, payload, prev, _entry_hash(index, payload, prev))
        self._entries.append(entry)
        return entry

    def verify(self) -> bool:
        """True only if every link is intact, ordered and correctly indexed."""
        prev = _GENESIS
        for i, e in enumerate(self._entries):
            if e.index != i:
                return False
            if e.prev_hash != prev:
                return False
            if e.entry_hash != _entry_hash(i, e.payload, prev):
                return False
            prev = e.entry_hash
        return True

    def __len__(self) -> int:
        return len(self._entries)

    def to_list(self) -> List[Dict[str, Any]]:
        return [{"index": e.index, "payload": e.payload,
                 "prev_hash": e.prev_hash, "entry_hash": e.entry_hash}
                for e in self._entries]

    @classmethod
    def from_list(cls, entries: List[Dict[str, Any]]) -> "AuditChain":
        c = cls()
        c._entries = [AuditEntry(e["index"], e["payload"], e["prev_hash"], e["entry_hash"])
                      for e in entries]
        return c
