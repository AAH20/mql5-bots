# The Stunt — what works, what ends you

**Measured on this host, 2026-10-13:** network RTT **48–79 ms** (60.2 ms avg to 1.1.1.1,
54.8 ms to 8.8.8.8). Colocated quant infrastructure runs at **microseconds to low ms**.
That is a gap of **1,000×–10,000×**.

---

## 1. The blunt part

**Do not make a latency claim you cannot measure.** Three reasons, in order of severity:

1. **It is falsifiable in one command.** Anyone can `ping` your endpoint. In a market where trust
 *is* the product, a debunked latency claim is not a setback — it is terminal. You do not get a
 second launch.
2. **It is the exact defect class this portfolio already spent effort eliminating.** The binding
 rule in `docs/WAVE_BRIEF.md` bans "sub-millisecond", "faster than", "institutional-grade" **as
 measured fact** — because they were never measured here. A stunt that breaks that rule does not
 just risk the stunt; it invalidates the *measurement discipline* that is our one genuine asset.
3. **The books are explicit.** MQL5 §6.2.1 (p1136): Depth of Market is "only broadcast online";
 retail execution has **no queue position**. The premise of retail low-latency is structurally
 absent, not merely unbuilt.

**If you launch "ultra-low latency + whale colocation" today, the first competent reviewer
measures 60 ms and the story becomes "the guy who claimed colocation from a MacBook."**

---

## 2. The stunt that actually works — and it is better

The industry's dirty secret: **almost nobody publishes verifiable latency measurements.** Vendors
publish marketing milliseconds with no methodology. Brokers publish nothing. Retailers cannot tell
the difference.

**The stunt: become the ones who measure, and publish the bad number.**

> *"We measured our own infrastructure. It's 60 milliseconds. That's 4,000× off colocated quant
> infrastructure. Here is our harness, open-source. Here is the methodology. Beat our number — we'll
> publish yours too."*

**Why this wins where the claim loses:**

| | latency claim | measurement stunt |
|---|---|---|
| Falsifiable? | yes, and it fails | yes, and it **survives** — you published the bad number yourself |
| Credibility | destroyed on contact | **unattackable** — you are the only one telling the truth |
| Provocative? | yes, briefly | **yes, durably** — you just called out every vendor |
| Audience | buyers of a promise | **brokers** (who need transparency) and **traders** (who are tired of lies) |
| Risk | total | near zero |

**It converts your weakest asset (no infrastructure) into your strongest (measurement discipline).**
And it is the *only* stunt available to someone who has not yet built the infrastructure.

---

## 3. Three concrete stunt options

### Option A — The Open Latency Ledger (recommended)
An open, reproducible benchmark anyone can run: local RTT, broker RTT, order round-trip, spread at
execution. Publish methodology + harness + your own numbers. Invite brokers and vendors to submit.
**Tradeoff:** slow-burn, no viral spike; needs a neutral, tamper-evident submission process
(hash-chained submissions — you already have the audit-chain pattern). **Upside:** you become the
reference, and the reference is a moat.

### Option B — The Claims Autopsy (fast, viral, risky)
Take the 10 best-selling MQL5 Market EAs and audit their **published claims** against what is
verifiable: does the claimed Sharpe carry an annualisation? Is the live signal account real? Is the
"1,000 copies" scarcity actually enforced? Publish findings with citations.
**Tradeoff:** adversarial. Legal exposure if any claim is mischaracterised, and it burns vendor
relationships. **Only do this if every finding is a documented quote, never an inference.**

### Option C — The Zero-Breach Challenge (safest, ties to the real product)
Publish `risk_governor`'s record — **266 trades, 10 years, 0 risk-limit breaches** — with the
harness, and challenge the market: *"publish your EA's risk-breach count over a stated period.
Ours is zero, and here's the code that proves it."* No competitor publishes this metric.
**Tradeoff:** less spectacle. **Upside:** directly sells the Pillar-A product, zero risk.

---

## 4. If you want the real infrastructure claim — the honest roadmap

The claim is legitimate the moment it is true. Order of build:

1. **Measure what exists.** Build the harness first (Option A). You cannot manage what you have
 not measured, and you cannot credibly plan a target without a baseline.
2. **VPS in a financial-hosting region** (Equinix LD4/NY4, or a broker's own VPS offering).
 Expect **1–5 ms** to a matching broker — a real, claimable number.
3. **Direct broker colocation** — cross-connect into the broker's own rack. Sub-millisecond becomes
 achievable **for that one venue**.
4. **Only then** is "colocated" a fact.

**What already exists on disk that supports this honestly:** `datacenter_np_hard_kernel` and
`Data Center Commander` are **decision-support tooling** for data-center lifecycle and placement.
Sell the *planning layer* — "where should your compute go, and what does it cost" — which is a real
product and makes no latency claim. That is the whale-adjacent play you can ship **this month**.

---

## 5. Recommendation

**Lead with the measurement stunt (Option A), arm it with the zero-breach record (Option C), and
hold the latency claim until step 3 of the roadmap is real.** Sequence:

1. Publish the **latency harness** + your own 60 ms number + methodology.
2. Publish the **zero-breach record** as the credibility anchor.
3. Ship the **panel** (Pillar A) so the stunt points at a product, not a manifesto.
4. Invite broker submissions — brokers are the audience that both needs this and can fund it.
5. Build toward real colocation; claim it **when it is measured**, not before.

**The one line:** *You cannot out-latency the whales. You can out-measure them — and in a market
made entirely of unverifiable claims, being the one who publishes the bad number is the strongest
position available.*
