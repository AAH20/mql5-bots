"""
Depth-of-Market recorder — append-only, newline-delimited JSON book history.

Depth of Market is BROADCAST-ONLY. Per MQL5 Programming for Traders §6.2.1 (p1136) the terminal
pushes book updates and you react to what arrives via `OnBookEvent`; you cannot request a depth
or a specific level, and updates for one symbol are not interleaved with another's. A recorder
can therefore do exactly one honest thing: persist every snapshot as it is broadcast, in the
order it arrives, without ever rewriting history.

That dictates the format. One snapshot is one JSON object on one line (JSON Lines / .jsonl):
appends only ever append, reading back returns records in write order, and a line that will not
parse is a loud :class:`DomRecorderError` naming its line number — never a silently skipped gap,
which would quietly corrupt any book-history analysis downstream.

Hermetic and stdlib-only (json, pathlib, os); it does not import the fleet's strategy layer.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

__all__ = ["DomRecorderError", "DomSnapshot", "DomRecorder", "read_snapshots"]

PathLike = Union[str, "os.PathLike[str]"]
# A book level is a (price, volume) pair, best price first.
Level = Tuple[float, float]


class DomRecorderError(ValueError):
    """A recorded line is not a valid snapshot. Names the file and the 1-based line number."""


def _normalise_levels(levels: Sequence[Sequence[float]], field: str) -> Tuple[Level, ...]:
    """Coerce an iterable of 2-element levels into a tuple of (float, float) tuples."""
    out: List[Level] = []
    for i, level in enumerate(levels):
        try:
            price, volume = level                      # exactly two components
        except (TypeError, ValueError):
            raise ValueError("%s[%d] is not a (price, volume) pair: %r" % (field, i, level))
        out.append((float(price), float(volume)))
    return tuple(out)


@dataclass(frozen=True)
class DomSnapshot:
    """One broadcast book snapshot.

    `timestamp_ms` is integer milliseconds (never a float, never a string). `bids` and `asks`
    are ordered sequences of ``(price, volume)`` levels, best price first.
    """

    timestamp_ms: int
    symbol: str
    bids: Tuple[Level, ...]
    asks: Tuple[Level, ...]

    def __post_init__(self) -> None:
        if isinstance(self.timestamp_ms, bool) or not isinstance(self.timestamp_ms, int):
            raise ValueError("timestamp_ms must be an int of milliseconds, got %r"
                             % (self.timestamp_ms,))
        if not isinstance(self.symbol, str) or not self.symbol:
            raise ValueError("symbol must be a non-empty str, got %r" % (self.symbol,))
        object.__setattr__(self, "bids", _normalise_levels(self.bids, "bids"))
        object.__setattr__(self, "asks", _normalise_levels(self.asks, "asks"))

    # ------------------------------------------------------------------ serialisation

    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp_ms": int(self.timestamp_ms),
            "symbol": self.symbol,
            "bids": [[p, v] for p, v in self.bids],
            "asks": [[p, v] for p, v in self.asks],
        }

    @classmethod
    def from_dict(cls, obj: Any) -> "DomSnapshot":
        """Rebuild a snapshot from a parsed JSON object. Raises on a wrong shape."""
        if not isinstance(obj, dict):
            raise ValueError("snapshot must be a JSON object, got %r" % (type(obj).__name__,))
        missing = [k for k in ("timestamp_ms", "symbol", "bids", "asks") if k not in obj]
        if missing:
            raise ValueError("snapshot is missing field(s): %s" % ", ".join(missing))
        return cls(timestamp_ms=obj["timestamp_ms"], symbol=obj["symbol"],
                   bids=obj["bids"], asks=obj["asks"])


class DomRecorder:
    """Append broadcast snapshots to `path` as newline-delimited JSON.

    The file is opened in append mode on first write, so an existing history is never rewritten
    and reopening a path extends it. :meth:`flush` makes buffered records durable.
    """

    def __init__(self, path: PathLike) -> None:
        self.path = Path(path)
        self._fh: Optional[Any] = None
        self._count = 0

    # ------------------------------------------------------------------ write

    def append(self, snapshot: DomSnapshot) -> int:
        """Append one snapshot as a single JSON line. Returns the new record count."""
        if not isinstance(snapshot, DomSnapshot):
            raise TypeError("append expects a DomSnapshot, got %r" % (type(snapshot).__name__,))
        if self._fh is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            # "a" guarantees every write lands at end-of-file: earlier records are untouched.
            self._fh = self.path.open("a", encoding="utf-8")
        line = json.dumps(snapshot.to_dict(), separators=(",", ":"), ensure_ascii=False)
        self._fh.write(line + "\n")
        self._count += 1
        return self._count

    def flush(self) -> int:
        """Flush buffered records to the OS and fsync to disk. Returns the record count."""
        if self._fh is not None:
            self._fh.flush()
            os.fsync(self._fh.fileno())
        return self._count

    def count(self) -> int:
        """Number of snapshots appended through this recorder."""
        return self._count

    def close(self) -> None:
        if self._fh is not None:
            self._fh.flush()
            self._fh.close()
            self._fh = None

    def __enter__(self) -> "DomRecorder":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def __del__(self) -> None:
        # The public API is append/flush/count — a caller is not required to know about close().
        # Close defensively so a forgotten handle never leaks a ResourceWarning at GC.
        try:
            self.close()
        except Exception:                              # pragma: no cover - interpreter shutdown
            pass


def read_snapshots(path: PathLike) -> List[DomSnapshot]:
    """Read a recorder's file back in write order.

    A line that is not a valid snapshot raises :class:`DomRecorderError` naming its 1-based line
    number; it is never silently skipped. A path that does not exist yields an empty list.
    """
    p = Path(path)
    if not p.exists():
        return []
    out: List[DomSnapshot] = []
    with p.open("r", encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, start=1):
            text = raw.strip()
            try:
                obj = json.loads(text)
                out.append(DomSnapshot.from_dict(obj))
            except (ValueError, TypeError) as exc:
                raise DomRecorderError(
                    "malformed snapshot on line %d of %s: %s" % (lineno, p, exc)) from exc
    return out
