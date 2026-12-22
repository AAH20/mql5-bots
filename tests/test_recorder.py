"""
TDD contract for the Depth-of-Market recorder.

DOM is broadcast-only (MQL5 Programming for Traders §6.2.1, p1136): the terminal pushes book
updates and you persist what arrives — you never request a specific depth. The recorder is
therefore an append-only, newline-delimited JSON log: each snapshot is exactly one JSON object
on one line, earlier lines are never rewritten, and a line that will not parse is a loud error
naming its line number rather than a silently skipped gap in the book history.

Written before the implementation.
"""
from __future__ import annotations

import json

import pytest

from mql5bots.dom.recorder import (DomRecorder, DomRecorderError, DomSnapshot,
                                   read_snapshots)

# A valid record, hand-written so the corrupt-line test does not depend on the writer.
GOOD_LINE = '{"timestamp_ms":1,"symbol":"EURUSD","bids":[[1.1,2.0]],"asks":[[1.2,3.0]]}'


def _snap(ts, symbol="EURUSD", bids=None, asks=None):
    return DomSnapshot(
        timestamp_ms=ts,
        symbol=symbol,
        bids=bids if bids is not None else [(1.10000, 2.0), (1.09990, 5.0)],
        asks=asks if asks is not None else [(1.10010, 1.5), (1.10020, 4.0)],
    )


def test_append_then_read_round_trips_exactly(tmp_path):
    path = tmp_path / "book.jsonl"
    rec = DomRecorder(path)
    snap = _snap(1_760_000_000_123)
    rec.append(snap)
    rec.flush()
    assert read_snapshots(path) == [snap]


def test_write_order_is_preserved(tmp_path):
    path = tmp_path / "book.jsonl"
    rec = DomRecorder(path)
    stamps = [1_760_000_000_000, 1_760_000_000_250, 1_760_000_000_500]
    for ts in stamps:
        rec.append(_snap(ts))
    rec.flush()
    assert [s.timestamp_ms for s in read_snapshots(path)] == stamps


def test_appending_never_rewrites_earlier_records(tmp_path):
    path = tmp_path / "book.jsonl"
    rec = DomRecorder(path)
    rec.append(_snap(1_760_000_000_000))
    rec.flush()
    before = path.read_bytes()
    rec.append(_snap(1_760_000_000_250))
    rec.flush()
    after = path.read_bytes()
    assert after.startswith(before), "appending must not rewrite earlier bytes"
    assert len(after) > len(before)


def test_a_corrupt_line_raises_naming_the_line_number(tmp_path):
    path = tmp_path / "book.jsonl"
    path.write_text(GOOD_LINE + "\n" + "{not json}\n" + GOOD_LINE + "\n", encoding="utf-8")
    with pytest.raises(DomRecorderError) as exc:
        read_snapshots(path)
    assert "line 2" in str(exc.value).lower(), "error must name the offending line"


def test_a_structurally_wrong_line_also_raises(tmp_path):
    path = tmp_path / "book.jsonl"
    path.write_text('{"timestamp_ms":1,"symbol":"EURUSD"}\n', encoding="utf-8")
    with pytest.raises(DomRecorderError) as exc:
        read_snapshots(path)
    assert "line 1" in str(exc.value).lower()


def test_a_blank_line_is_malformed_not_silently_skipped(tmp_path):
    path = tmp_path / "book.jsonl"
    path.write_text(GOOD_LINE + "\n\n", encoding="utf-8")
    with pytest.raises(DomRecorderError) as exc:
        read_snapshots(path)
    assert "line 2" in str(exc.value).lower()


def test_count_matches_what_was_appended(tmp_path):
    path = tmp_path / "book.jsonl"
    rec = DomRecorder(path)
    assert rec.count() == 0
    for i in range(5):
        rec.append(_snap(1_760_000_000_000 + i))
    assert rec.count() == 5
    rec.flush()
    assert len(read_snapshots(path)) == rec.count()


def test_timestamps_are_stored_as_integer_milliseconds(tmp_path):
    path = tmp_path / "book.jsonl"
    rec = DomRecorder(path)
    rec.append(_snap(1_760_000_000_123))
    rec.flush()
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    obj = json.loads(lines[0])
    assert isinstance(obj["timestamp_ms"], int) and not isinstance(obj["timestamp_ms"], bool)
    assert obj["timestamp_ms"] == 1_760_000_000_123
    assert isinstance(read_snapshots(path)[0].timestamp_ms, int)


def test_the_file_is_one_json_object_per_line(tmp_path):
    path = tmp_path / "book.jsonl"
    rec = DomRecorder(path)
    for i in range(3):
        rec.append(_snap(1_760_000_000_000 + i))
    rec.flush()
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3
    for line in lines:
        obj = json.loads(line)                       # every line parses on its own
        assert set(obj) == {"timestamp_ms", "symbol", "bids", "asks"}


def test_reopening_appends_without_clobbering_existing_records(tmp_path):
    path = tmp_path / "book.jsonl"
    first = DomRecorder(path)
    first.append(_snap(1))
    first.flush()
    first.close()
    second = DomRecorder(path)
    second.append(_snap(2))
    second.flush()
    second.close()
    assert [s.timestamp_ms for s in read_snapshots(path)] == [1, 2]


def test_levels_survive_the_round_trip(tmp_path):
    path = tmp_path / "book.jsonl"
    rec = DomRecorder(path)
    rec.append(_snap(7, bids=[(1.10000, 2.0), (1.09990, 5.0)], asks=[(1.10010, 1.5)]))
    rec.flush()
    got = read_snapshots(path)[0]
    assert list(got.bids) == [(1.10000, 2.0), (1.09990, 5.0)]
    assert list(got.asks) == [(1.10010, 1.5)]


def test_reading_an_absent_file_returns_nothing(tmp_path):
    assert read_snapshots(tmp_path / "never-written.jsonl") == []
