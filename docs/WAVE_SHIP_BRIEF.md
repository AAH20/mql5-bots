# WAVE_SHIP — from a built product to an uploadable one

## What the skills changed about this plan

**`apex-project-manager` §5b** — rank candidate work by **time to first invoice**, not technical merit. The 14 bots are settled; further modelling is a long-cycle investment with no customer at the end. Packaging is the fastest path to a first sale.

**`swarm-grounding` §3a-quater** — a gate that depends on a fact about the **principal** cannot be researched; it must be **asked**. A verified MQL5 seller account, KYC, and a moderation pass are facts only the user holds. They are asked, not assumed.

**`swarm-grounding` §2** — no fabricated revenue, CAC, LTV or retention. With zero customers those are **uncomputable**, and the honest deliverable is the product, not a projection.

## The measured bottleneck (this turn)

| thing | state |
|---|---|
| 5 × `.ex5` binaries | **exist** — compile side complete |
| `docs/demo/*.png` demo renders | **exist** |
| a distributable bundle (`dist/`, `release/`) | **DOES NOT EXIST** |
| paste-ready listing text | **no** — the listings are markdown prose |
| moderation pre-flight against MQL5's own rules | **no** |

**The product is built and cannot be uploaded.** That is the whole gap, and it is packaging, not engineering.

## Units

| id | deliverable |
|---|---|
| **S1** | **The upload bundle, one directory per product.** A `dist/<Product>/` containing: the compiled `.ex5`, the source `.mq5` (MQL5 Market requires source for some categories — verify which), the demo/screenshot asset, a `listing.txt` that is the **exact text to paste into each marketplace field** (name, short description, full description), a `changelog.md`, and a `version.txt`. Each bundle must be **self-contained and uploadable with no editing**. |
| **S2** | **The moderation pre-flight.** Read MQL5 Market's actual published rules (§IV listing requirements, §VII payment) and check **every** bundle against them, citing the rule. Produce a pass/fail per product per rule, with the §IV.3 claim check (§IV.3 forbids superlatives and profit hints) and the screenshot/logo rules. Where a rule cannot be satisfied by packaging, say so plainly. |
| **S3** | **Verdict** — what is uploadable, what is blocked, and the exact remaining human steps. |

## Iron rules

- **No performance claim anywhere in a bundle.** §IV.3 makes an aggressive listing a **removal**, not a bold choice.
- **`None` = NOT MEASURED, never 0.**
- **Do not fabricate a marketplace requirement** — cite the rule or state that you could not find one.
- **The demo asset shows a position in the RED, not a winner.** A demo that shows only winners is weaker evidence, not stronger.
- **Never claim a moderation pass.** Only MetaQuotes can pass moderation. The pre-flight is a self-check, and must be labelled as one.
- **Do not invent revenue, CAC, LTV, retention, or unit economics.** Zero customers makes them uncomputable.
- `make test` is the canonical gate (`env -u PYTHONPATH /usr/bin/python3 -m pytest`); suite green at **2307 passed, 6 skipped, 1 xfailed**. Background any full-suite run — a foreground call can exceed the tool timeout and kill the unit.
- **Record path MANDATORY:** `out/wave_ship/<ID>.json`.

## Owned paths

- S1: `dist/**`, `out/wave_ship/S1.json`
- S2: `docs/MODERATION_PREFLIGHT.md`, `out/wave_ship/S2.json`
- S3: `docs/WAVE_SHIP_VERDICT.md`, `out/wave_ship/S3.json`
