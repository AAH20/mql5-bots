# Testing — the canonical command

**Run this, and only this:**

```
make test
# which is exactly:
env -u PYTHONPATH /usr/bin/python3 -m pytest
```

Both parts are load-bearing. Neither is a convenience.

## Why `env -u PYTHONPATH`

The Hermes session exports a `PYTHONPATH` pointing at a **Python 3.14** site-packages:

```
PYTHONPATH=/Users/ahmedhassan/.hermes/installs/<id>/environments/<id>/venv/lib/python3.14/site-packages
```

`/usr/bin/python3` is **3.9.6**. With that `PYTHONPATH` inherited, pytest does not merely misbehave — it **crashes at startup**:

```
ImportError: cannot import name 'TypeAlias' from 'typing'
```

A crash at collection looks like a broken repo. It is not. It is an environment leak, and stripping `PYTHONPATH` fixes it exactly.

## Why `/usr/bin/python3` and not the repo venv

`.venv/bin/python` is **3.12.14**. `pytest.ini` sets `filterwarnings = error`, so under 3.12 a `utcfromtimestamp` `DeprecationWarning` is **promoted to a failure** — producing `7 failed, 2297 passed` on a tree that is actually green. One further failure is `matplotlib` not being installed on this disk-constrained host.

Those 7 are **not defects of this tree**. Quoting them as failures is as wrong as quoting a crashed run as zero.

## Why not `-o addopts=""`

`-o addopts=""` is occasionally used to reveal a suppressed summary line. It also **discards** `filterwarnings = error` and `--strict-markers`, i.e. it runs a **weaker gate** than the repo's own. Use it to diagnose; never quote its number as the bar.

`pytest.ini` already warns about this class of mistake:

```
# NOTE: deliberately no `-q`. Quiet mode suppresses pytest's summary line, so the pass
# count is never printed and anything reading it sees zero. Do not add it.
```

## The three invocations, measured

| invocation | result | meaning |
|---|---|---|
| `/usr/bin/python3 -m pytest` | **crash** — `ImportError: TypeAlias` | poisoned `PYTHONPATH` |
| `env -u PYTHONPATH /usr/bin/python3 -m pytest` | **2304 passed, 6 skipped, 1 xfailed** | ✅ **the bar** |
| `env -u PYTHONPATH .venv/bin/python -m pytest` | 7 failed, 2297 passed | 3.12 deprecations promoted |

**A green bar that depends on which interpreter you happen to invoke is not a green bar.** This file exists so there is one command, one number, and no ambiguity about either.

## Skips and the xfail are deliberate

- **6 skipped** — gated real-compile / ONNX tests (`MQL5_E2E_REAL_COMPILE`, `MQL5_COMPILE_TESTS`, `onnxruntime` absent). They are opt-in, not broken.
- **1 xfailed, `strict=True`** — the sizing-duplication gap in `tests/test_chassis_contract.py`. `strict=True` means it **fails the moment the gap closes**, so the marker cannot be forgotten.
