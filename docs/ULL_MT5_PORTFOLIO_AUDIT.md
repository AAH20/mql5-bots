# ULL / HFT / NP-hard portfolio → MQL5 Market offering audit

Generated: 2026-12-31 (EET) | Grounding: fetched from GitHub at pinned commits listed below and live MQL5 Market pages; local filesystem checked on this host (macOS 27.0.1, arm64, 8 logical CPUs, 8 GB RAM).

> This document is an internal, evidence-first offering audit and build slate. It is NOT an upload kit and does not claim any new MQL5 listing is live. The three products proposed here are now **built and compile cleanly** (`mql5/Apex_ExecutionControlDesk.ex5`, `mql5/Apex_OptimalExecutionScheduler.ex5`, `mql5/Apex_ExecutionQualityAudit.ex5`) but have **no screenshots, no product ids and no upload**. `Panel_Journal` (221537), `Panel_Enforcement` (221540) and `Panel_News` (221541) remain the only live listings from this repo; `Panel_Risk` remains blocked until its live-loss screenshot is captured.

## 1. Scope and method

- User goal: fetch the relevant AAH20 ULL/HFT/quant/NP-hard projects on GitHub and local disk and identify the strongest, highest-priced defensible MT5 Market offerings and listing copy.
- Skills applied: `swarm-grounding` (evidence levels, zero fabrication, exact counts/commits, live-listing facts only) and `parallel-bottleneck-discovery` (hardware-aware, parallel web reads; shallow shortcut for a well-documented domain; bottleneck/NP-hard/time reporting).
- Hardware profile: 8 logical CPUs, 8 GB RAM (the `parallel-bottleneck-discovery` model caps this host at 150 agents and recommends 8–12 concurrent reads). A shallow parallel read was sufficient: 12 web searches in parallel + live HTML fetches of the marketplace category pages and product pages.
- GitHub inventory source: authenticated `gh repo list AAH20 --limit 1000` on 2026-12-31 → **632 repositories** total (including forks and private). The keyword screen returned 237 broad matches; 27 product-relevant repos were pinned and tree-scanned (see inventory below). Broad keyword hits such as recruitment/LLM/generic "kernel" repos were excluded as not relevant to MT5 ULL offerings.
- "Apex HFT" has no repository with that literal name; closest is `hft-microstructure-kernel`. "Apex Quant Whale" maps to `apex-quant-whale-kernel`. "Apex AMM" is `ApexAMM` (a bond RFQ quote-and-hedge kernel, not a DEX AMM).
- Machine-readable evidence: `docs/evidence/ull_mt5_audit_2026-12-31/` — `repos.json`, `tree_metrics.json`, `market_comparables.json`, `local_clones.json`. Re-fetch date: 2026-12-31.

## 2. Repo inventory (fetched metadata + GitHub tree counts)

All commits were fetched at 2026-12-31; `tree files` = blobs at that commit; `py/cpp/rs` = extension counts; `evidence files` = files under `evidence/` (a file count, not proof that runs are valid).

| repo | HEAD | pushed | visibility | license | tree files | py/cpp/rs | evidence files |
|---|---|---|---|---|---:|---:|---:|
| Apex_ULL | 03743ac708 | 2026-12-30 | public | AGPL-3.0 | 331 | 80/62/15 | 30 |
| ApexAMM | 73d00116b5 | 2026-12-30 | public | AGPL-3.0 | 20 | 2/1/0 | 11 |
| apex-quant-whale-kernel | c1b915a16e | 2026-10-01 | public | Apache-2.0 | 23 | 19/0/0 | 0 |
| hft-microstructure-kernel | d4d92726bc | 2026-10-03 | public | Apache-2.0 | 22 | 17/0/0 | 0 |
| Apex_Omega | 2300352a12 | 2026-10-11 | public | MIT | 115 | 101/0/0 | 0 |
| Apex_QuantFabric | cb4b6fba2b | 2026-10-03 | public | Apache-2.0 | 60 | 16/1/0 | 4 |
| Apex_Tick | 766d1b9eae | 2026-10-03 | public | Apache-2.0 | 29 | 7/0/0 | 7 |
| Apex_ContractForge | 9eff31e13e | 2026-10-03 | public | Apache-2.0 | 117 | 15/9/0 | 60 |
| apex-quant | 657e5ce99c | 2026-12-26 | private | AGPL-3.0 | 1139 | 890/0/0 | 0 |
| apex-exec-audit | 35b9765990 | 2026-12-20 | public | none (README asserts AGPL-3.0) | 61 | 49/0/0 | 0 |
| apex-fintech-markets | c0f045b1e5 | 2026-10-03 | public | MIT | 23 | 13/0/0 | 0 |
| apex-compute-energy-futures | e096f6fff4 | 2026-10-23 | public | NOASSERTION | 68 | 46/0/0 | 0 |
| apex-fintech-platform | bf96b0c593 | 2026-10-23 | public | MIT | 329 | 159/0/0 | 0 |
| apex-industrial-solver | b842d33c28 | 2026-10-07 | public | MIT | 22 | 18/0/0 | 0 |
| agentic-np-hard-kernel | ad8e99faa2 | 2026-09-26 | public | Apache-2.0 | 24 | 20/0/0 | 0 |
| graph-rag-np-hard-kernel | 35b1bb93a0 | 2026-09-26 | public | Apache-2.0 | 24 | 20/0/0 | 0 |
| datacenter-np-hard-kernel | 5fcd532c88 | 2026-10-03 | public | Apache-2.0 | 26 | 21/0/0 | 0 |
| geospatial-np-hard-kernel | 22339ffedf | 2026-10-03 | public | Apache-2.0 | 26 | 20/0/0 | 0 |
| consular-np-hard-kernel | 346b92b078 | 2026-10-03 | public | Apache-2.0 | 27 | 20/0/0 | 0 |
| apex-infrastructure-killswitch-kernel | cd93369194 | 2026-10-03 | public | Apache-2.0 | 21 | 17/0/0 | 0 |
| apex-synapse | 4061759066 | 2026-10-11 | public | none | 35 | 28/0/0 | 0 |
| apex-decisioncore | 2ea0333dcf | 2026-10-11 | public | none | 18 | 14/0/0 | 0 |
| acquisition-platform-research | 5015825401 | 2026-10-23 | public | MIT | 388 | 126/0/0 | 0 |
| apex-mcp-gateway-kernel | 8ed813d557 | 2026-10-01 | public | Apache-2.0 | 23 | 19/0/0 | 0 |
| tier1-isp-np-hard-kernel | 5bb4e9d023 | 2026-10-03 | public | Apache-2.0 | 26 | 20/0/0 | 0 |
| spatial-intelligence-3dgs-kernel | d35a911105 | 2026-10-03 | public | Apache-2.0 | 22 | 17/0/0 | 0 |
| Apex_PerfAtlas | 30b87c6cd8 | 2026-10-03 | public | Apache-2.0 | 25 | 6/0/0 | 0 |

### Local copies vs remote

- The working copies relevant to this audit are under `~/Downloads/ull-hft-portfolio/` and `~/Downloads/ApexAMM`; exact paths and heads are in the evidence JSON.
- Fresh/current local clones: `~/Downloads/ApexAMM` (73d00116b5, clean) and `~/Downloads/ull-hft-portfolio/Apex_ULL` (03743ac708, **dirty**: README modified) match the remote heads above. `~/Downloads/ull-hft-portfolio/apex-quant` is stale (d1a7d241… vs remote 657e5ce9…).
- Older/duplicate copies (`~/Downloads/Apex_ULL` at 8591ea6b54, `~/Downloads/a2z-soc-main 2/Apex_ULL` at 40948177ab, `~/Downloads/2000 workflows/projects/apex_exec_audit` dirty and behind) were not used as evidence; remote HEAD trees are authoritative for this report.
- `apex-exec-audit` was freshly cloned to `~/mql5_ull_audit/repos/apex-exec-audit` at 35b9765990; its tests were run with `uv run --python 3.12 --with pytest pytest tests -q`: **43 passed in 2.41s**. README says 20 tests; the current tree collects 43. It has **no LICENSE file** and GitHub reports no license, while README claims AGPL-3.0-or-later; resolve before commercial reuse.

## 3. Measured evidence vs README claims

Evidence grade follows the valuation convention: E1 = reproduced by a command we ran; E2 = executable test/benchmark exists but not rerun here; E3 = README/claim only.

| source | grade here | exact fact |
|---|---|---|
| `Apex_ULL` `evidence/tick-to-order/2026-12-30/run.json` | fetched + internally consistent record | provenance commit `efebdc1862…`, dirty false; 100,000 iterations; p50 **0 ns** (below the 42 ns clock step), p99 **42 ns**, p99.9 **42 ns**, p99.99 **125 ns**, amortised mean **31.51291 ns**, 31,733,026 events/s. Limitations in record: in-memory software path only, no NIC/kernel bypass/tick-to-trade; synthetic 256-record pool; timer/loop overhead included; CPU placement/power uncontrolled. Record commit is the parent of current HEAD, not current HEAD. |
| `ApexAMM` `evidence/2026-12-30/run.json` | fetched + internally consistent record | provenance commit `ec5fda40cd…`, dirty false; 100,000 requests; p50 **41 ns**, p99 **42 ns**, p99.9 **84 ns**, p99.99 **19,709 ns**, amortised mean **65.41042 ns**, 15,288,084 req/s; 98,005 quoted, 1,995 size-reduced; no venue session/protocol/network; synthetic RFQ stream; current HEAD 73d00116b5. |
| `apex-exec-audit` tests | **E1 rerun** | 43 pytest tests passed at 35b9765990 in a fresh clone, 2.41 s; still synthetic demo dataset and no live broker telemetry. |
| `hft-microstructure-kernel`, `apex-quant-whale-kernel`, `Apex_Omega`, NP-hard kernels | E3 for headline metrics | README exposes code/tests but no committed evidence run in their current tree; benchmark numbers (e.g. 471,680 orders/s, 1.10 µs, 220.88 Sharpe) are **claims, not reproduced here**. Do not put those numbers in an MQL5 listing. |
| prior valuation (`~/Downloads/ull-hft-portfolio/valuation/MODEL_V2.md`, 2026-12-21) | context | stated 0 of 570 README claims were E1; value band not measured. Today's two evidence records (Apex_ULL tick-to-order, ApexAMM) improve only those two scoped claims. |

**Evidence boundary that matters commercially:** none of these numbers is a wire, FIX session, broker RTT, tick-to-trade, or MQL5 latency measurement. They are in-memory software-path measurements on an Apple M3 laptop. Native numbers must not be copied into an MQL5 listing.

## 4. MQL5 Market constraint filter

Verified from the `mql5-market-listing` skill/live rules and the previously published control panel flow:

- Only a compiled **`.ex5`** is uploaded; exactly one product file; no `.mq5`, `.dll`, Python, `.so` or C++ source. DLL calls are prohibited; embedded time/account/symbol limits are prohibited.
- No profit guarantee, no backtest-as-live claims, no external links in description, screenshots or `#property link`.
- Minimum paid price **$30 USD**; MQL5 commission **20%**; activations 5–20. No price ceiling is stated in the Rules.
- Products must be materially distinct (Rule IV.7: near-copies considered spam). The new slate below must not be presented as a reworded Panel suite.
- Screenshots must show the actual product on MT5 (no mockups), in English, 1280×720 recommended, <=2 MB.

### What can and cannot cross into MQL5

| source asset | direct MQL5 listing? | reason / usable part |
|---|---|---|
| `Apex_ULL` C++20/Rust/Python components (SPSC/MPMC queues, matching, feeds, UDP) | **No** | Native binary/library and Python runtime cannot ship as an EX5; no DLLs. The **pre-trade check design** (kill switch, price collar, size cap, notional cap, position limit) is portable to pure MQL5. |
| `ApexAMM` C++17 RFQ quote/hedge kernel | **No** | Needs bond RFQ feed/venue session that MT5 does not provide; measured path is native. The collar/size/position-limit checks and quote-and-hedge **decision pattern** inform an execution control product. |
| `hft-microstructure-kernel` (matching/arbitrage/Almgren-Chriss/Avellaneda-Stoikov/KKT SOR) | **No as-is; method-only** | No multi-venue feed/order routing in MT5; matching/arbitrage benchmarks are Python simulations. **Almgren-Chriss execution schedule** is implementable in pure MQL5 for a single broker; VPIN/Avellaneda-Stoikov are portable indicators/calculators but face low-price comparables. |
| `apex-quant-whale-kernel` (dark-pool knapsack, HJB, ETF MIQP, skywave routing, ZK crossing) | **No** | Requires venues/dark pools/low-level data; product name "quant whale" has no MQL5 data substrate. Do not translate marketing output into claims. |
| `apex-exec-audit` | **Yes, by a new MQL5 rewrite** | Read-only history analysis, cost decomposition, CSV/HTML export map to an MQL5 utility; existing Python product remains a separate service. |
| NP-hard kernels (graph/agent/datacenter/industrial/etc.) | **Method-only** | Pure Python solver logic can be ported selectively, but MT5 retail buyer demand is not established; do not list a generic "NP-hard solver" on MQL5 without a trader-visible job. |

## 5. Live MQL5 Marketplace comparables (fetched 2026-12-31)

Method: first 3 pages of `https://www.mql5.com/en/market/mt5/paid` and `/mt5/utility` (default Popular order) parsed from raw HTML; 210 product cards per set. This is a sample of top pages, **not** all 560 pages. Figures are listing facts only, not inferred sales.

| sample | n | priced | median | p90 | max |
|---|---:|---:|---:|---:|---:|
| MT5 paid, pages 1–3 | 210 | 205 | **$199** | **$500** | **$999** |
| MT5 utilities, pages 1–3 | 210 | 151 | **$60** | **$239** | **$950** |

Highest-price utilities in that sample:

| price | product (id) | listing fact |
|---:|---|---|
| $950 | The Patch (200240) | no reviews shown; 16 demo downloads; automated SL/TP patcher |
| $799 | Revden AI Desk (197454) | no reviews shown; 40 demo downloads; AI rulebook/trade approval desk |
| $700 | Floor Watch (200015) | no reviews shown; equity drawdown guard |
| $500 | Trade Assistant MT5 OneClick Trade Manager (213957) | |
| $499 | Discipline Tool (160975) | |
| $470 | Dealer Panel (200239) | |

Direct comparables already occupy the obvious "execution audit / toxicity" ground:

| product | price / status | implication |
|---|---|---|
| Execution Cost and Fill Quality Auditor (202096) | **FREE** | basic trade-cost/fill audit is commoditized; our audit must be a materially richer product or lower price. |
| RealCost Auditor MT5 (182171), ExecutionProof Auditor (199325) | paid utility listings exist | crowded; no pricing power from generic audit copy. |
| Execution and Strategy Auditor (212421) | **$30** | $399+ audit needs a distinct pro capability (e.g. FIX/CSV drop-copy, multi-dataset reconciliation, evidence ledger), not just history stats. |
| VPIN Flow Toxicity Meter MT5 (213436) | **$79** | VPIN indicator alone cannot lead a premium slate. |
| Almgren Chriss Liquidation Engine MT5 (215800) | indicator listing | an actual order-sending execution scheduler is a different product, not a repainted indicator. |
| Risk Budget Panel (194708) / Multi Strategy Risk Allocator (187564) | FREE / $30 | generic risk panels are commodity; avoid another near-copy of Panel_Risk or risk budget panel. |

**Pricing conclusion:** premium utility prices on MT5 are paid for a clear operational job (protection, execution control, an AI desk) — not for the word "latency". Our highest defensible launch price is the observed top utility anchor (**$950**); listing above $999 is not supported by the sampled live listings. The top utility comparables have no reviews, so price is a seller ask, not proof of demand; a new seller must still earn reviews.

## 6. Bottleneck discovery (parallel-bottleneck-discovery)

| # | Bottleneck | Severity | Category | Evidence |
|---|---|---|---|---|
| 1 | **Runtime boundary:** MQL5 Market accepts only EX5; no DLL/Python/C++/Rust runtime. Native kernels cannot be shipped or called. | critical | computational / platform | MQL5 rules; `mql5-market-listing`; §4 above |
| 2 | **Data boundary:** MT5 exposes one broker account/feed; no multi-venue books, FIX drop copy, dark pools, or RFQ venue in-terminal. | critical | data / scalability | repo architectures vs MT5 API limits; ApexAMM limitations |
| 3 | **Commoditization:** free/cheap execution auditors, VPIN meters, risk panels already exist. | high | cost / accuracy | live listings §5 |
| 4 | **Evidence translation:** native Apple M3 in-memory numbers cannot become MQL5 claims; each new product needs its own measured in-terminal evidence. | high | accuracy / go-to-market | Apex_ULL/ApexAMM run.json limitations |
| 5 | **Marketplace rules:** near-duplicate rejection, no profit claims, screenshot proof, no links; new-seller review trust. | medium | go-to-market | MQL5 Rules; existing Panel suite |
| 6 | **Capture/verification:** Wine MT5 GUI; screenshots need real open-position/history state; weekend market closure blocks live-loss captures. | medium | operational | prior Panel_Risk capture failure; system date |

### NP-hard / tractable classification

| problem | class | MQL5 decision |
|---|---|---|
| Dark-pool allocation / multi-venue portfolio routing (whale kernel) | NP-hard (bilevel/mixed-integer quadratic) | **Reject** for MT5: no venues/data; cannot validate. |
| Multi-asset inventory HJB / covariance skew | high-dimensional numerical control (dense solve) | **Reject** as product: requires data/fit; not a pure MQL5 retail tool. |
| Discrete ETF basket arbitrage (MIQP) | NP-hard | **Reject** on MT5: no ETF creation/hedge venue path. |
| Almgren-Chriss optimal liquidation | polynomial closed-form (O(N) schedule) | **Accept** as the Scheduler method; portable pure MQL5. |
| Pre-trade order checks (collar, size, notional, position, kill switch) | O(1)/O(open positions) | **Accept** for Execution Control Desk; matches Apex_ULL/ApexAMM check set. |
| Portfolio risk budget / position selection under a cap | NP-hard (knapsack-like) at scale; tractable exact for small N or bounded DP/greedy | Only as an internal solver if a clear job; generic Retail risk-budget panel is commoditized → not in top slate. |
| VPIN / Hawkes toxicity | O(K) streaming | Technically portable, but direct $79 comparator caps price → not flagship. |

### Time estimates (planning, not measured)

Hardware: 8-core Apple Silicon / 8 GB. The skill's raw formula (base 5/3/7/4 days × bottleneck multiplier × NP-hard multiplier × hardware 1.1) gives an upper envelope; after scoping to a shippable MQL5 slice, the estimates below are the working plan.

| phase (engineer-days) | Execution Control Desk | Optimal Execution Scheduler | Execution Quality Audit |
|---|---:|---:|---:|
| implementation | 6–9 | 8–12 | 4–6 |
| enhancement | 3–5 | 4–6 | 2–3 |
| deepening | 4–6 | 5–8 | 3–4 |
| refinement / evidence capture | 2–4 | 3–5 | 2–3 |

These exclude waiting for MQL5 review. The Scheduler carries more risk because it sends live orders; the Desk is next; Audit is fastest to a shippable read-only utility but has the weakest price ceiling.

## 7. Recommended offering slate

> **Status: BUILT / COMPILED — no screenshots, no upload.** Three pure-MQL5 EX5 artifacts exist (`mql5/Apex_ExecutionControlDesk.ex5`, `Apex_OptimalExecutionScheduler.ex5`, `Apex_ExecutionQualityAudit.ex5`), each compiled with 0 errors and 0 warnings. Names are proposals and must be checked for marketplace uniqueness at listing time. See `docs/ULL_MT5_LISTING_SLATE.md` for current copy.

| rank | proposed title (<=50 chars) | MQL5 type | proposed price | source evidence (commit) | why it can command a premium |
|---:|---|---|---:|---|---|
| 1 | **Apex Execution Control Desk** | Utilities → Risk management (+ Order management) | **$950** | Apex_ULL `03743ac708` (pre-trade checks in tick-to-order probe); ApexAMM `73d00116b5` (collar/size/position checks) | A real order-entry desk that checks every order before send (kill switch, price collar, size cap, notional cap, position limit), logs decisions, and never claims profit. Distinct from read-only Panel_Risk and from The Patch's post-hoc SL/TP patching. Top observed utility ask is $950. |
| 2 | **Apex Optimal Execution Scheduler** | Utilities → Order management | **$799** | hft-microstructure-kernel `d4d92726bc` (Almgren-Chriss schedule); ApexAMM `73d00116b5`; Apex_ULL `03743ac708` | A parent-order work tool that sends child orders on a confirmed Almgren-Chriss schedule with slice, collar, time-limit and stop controls. The live comparator is an indicator; an audited order-sending scheduler is a different job. |
| 3 | **Apex Execution Quality Audit** | Utilities → Analyzers (+ Data export) | **$399** | apex-exec-audit `35b9765990` (43 tests passed); apex-quant `657e5ce99c` (cost-ceiling methodology; scorecard results are negative/kill) | Read-only audit of MT5 history with explicit NOT MEASURED tokens, exportable CSV ledger, cost decomposition. Only worth $399 if shipped with FIX-drop-copy/CSV import and an evidence ledger; otherwise it is a $0–$30 commodity. |

Deliberately **not** in the premium slate:

- **Generic risk panel / risk budget / position sizer** — overlaps the existing $39–$79 Panel suite and free/$30 comparables; Rule IV.7 and pricing power both argue against it.
- **VPIN toxicity indicator** — direct $79 listing; useful as a feature/input, not a flagship.
- **Native Apex_ULL / ApexAMM binaries** — not listable on MQL5 (no DLL/no Python); sell direct-source/commercial licence outside MQL5 if pursued.
- **"Quant whale" dark-pool/HJB/ETF product** — no MT5 venue/data substrate; would be marketing without executable substance.

## 8. Build order and gates

1. **Apex Execution Control Desk** — **built** (`mql5/Apex_ExecutionControlDesk.mq5/.ex5`; compile 0 errors, 0 warnings; 32,886 B). Next: real MT5 screenshot on the demo account and runtime check; listing states exact checks only. Price $950 (top observed utility); do not mention native nanosecond numbers; state measured in-terminal only if measured.
2. **Apex Optimal Execution Scheduler** — **built** (`mql5/Apex_OptimalExecutionScheduler.mq5/.ex5`; compile 0 errors, 0 warnings; 38,040 B). Next: runtime test of preview/start/stop in Strategy Tester and demo; no profit claims; price $799.
3. **Apex Execution Quality Audit** — **built** (`mql5/Apex_ExecutionQualityAudit.mq5/.ex5`; compile 0 errors, 0 warnings; 47,128 B); read-only, CSV import/export and HTML export implemented; missing values show `NOT MEASURED`. Price $399.
4. **Do not upload** until each has: compiled EX5, real screenshot, clean description (no ads/links/profit promises), version record, and a unique product check. **Panel_Risk remains blocked** until its required live losing-position screenshot is obtained.

## 9. What is not claimed

- No new marketplace listing exists yet from this slate; no revenue, sales, reviews or demand is claimed.
- No "ultra-low-latency" numeric claim is made for any MQL5 product; native Apex_ULL/ApexAMM evidence is in-memory software path on Apple M3, not MT5 or wire latency.
- README benchmarks for un-reproduced kernels are treated as claims, not facts.
- Comparator prices are listing facts fetched from public pages; no sales or earnings are inferred.

Generated: 2026-12-31 | Grounding: verified against GitHub trees/commits and live MQL5 pages listed above.
This document was generated by AI agents. All claims should be verified before external use. Financial projections are illustrative and based on hypothetical assumptions. No revenue or customer data exists unless explicitly stated.
