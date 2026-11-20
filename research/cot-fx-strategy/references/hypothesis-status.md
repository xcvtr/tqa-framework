# COT FX Strategy — Hypothesis Status

**Pre-screen result:** |corr(COT net ↔ 1-wk forward return)| = 0.0943 > 0.03 → proceed to hypothesis gen + backtest

**Generated hypotheses** (auto-generated from SPEC pre-registration; each gets a kanban task):

| ID | Title | Status |
|----|-------|--------|
| H1 | COT OI-accumulation mode gate (Δnet z) | **done — REJECTED 2026-11-21 (1/7 syms beats base)** |
| H2 | COT extreme positions standalone gate (net-level z) | **done — mixed, no robust edge** |
| H3 | COT follow-through edge (Monday close) | **DEAD** — no edge. \|z\|≥2.0 COT, Fri→Mon hold, 2019-2026. ALL 7 sym ROI≤0, WR 29-52%, t non-sig (max \|t\|=0.97). Sign not stable across years (0-1/3 positive). |
| H4 | Sign stability across epochs | ✅ **DONE** — 7/9 syms stable, pooled stable (neg in both epochs). GBP, XAU flip → regime-dependent symbols flagged |

## H2 verdict (net-level |z|≥2.0 standalone gate, 7 FX pairs 2019-2026)
Gate = follow sign(z of non-commercial net vs 10yr rolling), entry next weekly bar open,
hold 1-4 bars / 1% adverse stop, 0.05% round-trip. Baseline = same entry/hold/exit but
price-only reversion (`-sign(z of weekly return)`), no COT. Per-symbol pooled ROI:

| sym | COT gate ROI / WR / MDD | price baseline ROI / MDD | IS ROI → OOS ROI |
|-----|------------------------|---------------------------|------------------|
| EUR | +0.12 / 80% / -4.1% (all short) | -0.03 / -21.6% | +0.04 → +0.08 |
| CHF | +0.34 / 50% / -11.5% (all short) | -0.24 / -26.0% | +0.22 → +0.10 |
| CAD | +0.32 / 49% / -38.9% (all short) | +0.07 / -12.0% | -0.11 → +0.47 |
| JPY | +0.25 / 36% / -24.5% | -0.03 / -23.9% | +0.42 → -0.12 |
| GBP | -0.41 / 20% / -43.7% (long-heavy) | -0.12 / -11.0% | -0.18 → -0.28 |
| AUD | -0.33 / 26% / -63.1% | -0.19 / -20.3% | -0.61 → +0.70 |
| XAU | -0.16 / 0% / -14.6% | -0.19 / -36.1% | -0.09 → -0.07 |

No consistent cross-symbol edge. Positive ROI only on bonds/liquidity (EUR/CHF/CAD, all
short-net regimes) but MDD large; JPY flips +0.42→-0.12 across IS/OOS, AUD flips -0.61→+0.70
(regime artifact, not stable edge). Long side uniformly negative (GBP -0.41, AUD long -0.32).
n inflated ×4 vs unique signal weeks (per-hold entries), non-independent — treat as direction
evidence, not calibrated odds. Verdict: net-level extreme as standalone gate does NOT beat the
price reversion baseline consistently; no robust OOS edge. Follow-through (H3) and regime
gated on accumulation (H1) are being tested separately.

_Script: `scripts/h2_extreme_gate.py`, results: `workspaces/t_2904d5c8/h2_extreme_gate_results.json`._

## H1 verdict (Δnet weekly z-score OI-accumulation gate, 7 FX pairs 2019-2026)
Gate = follow sign(z of weekly Δnet vs 10yr rolling), entry next weekly bar open, hold 1-4 bars /
1% adverse stop, 0.05% round-trip. Baseline = same rules price-only reversion (no COT).
Per-symbol pooled ROI:

| sym | COT-OI ROI / WR / MDD | price baseline ROI / MDD | COT wins? |
|-----|----------------------|--------------------------|-----------|
| EUR | -0.09 / 38% / -21.9% | +0.24 / -8.4% | no |
| GBP | -0.08 / 23% / -40.2% | +1.47 / -4.6% | no |
| JPY | +1.55 / 45% / -21.1% | +0.56 / -10.3% | YES |
| CHF | -0.16 / 35% / -16.1% | +0.19 / -7.7% | no |
| CAD | -0.30 / 35% / -29.5% | +0.16 / -5.0% | no |
| AUD | -0.27 / 30% / -39.9% | -0.07 / -10.9% | no |
| XAU | -0.25 / 6% / -24.1% | -0.17 / -23.5% | no |

COI accumulation gate beats price-reversion baseline on only 1/7 symbols (JPY long n=76 ROI=+1.31,
the sole surviving cell). Elsewhere the gate bleeds: EUR/GBP short-heavy wide negative, CHF/AUD long
negative, MDD -16%..-40% vs baseline -5%..-24%. n inflated ×4 (per-hold entries, overlapping) —
favorable to finding an edge, yet still no portfolio edge. Verdict: **COI OI-accumulation z-score as
regime gate does NOT generate edge.** Retain JPY-long as weak single-symbol tail lead for second wave;
do not tune.

_Script: `scripts/h1_oi_accum_gate.py`, results: `workspaces/t_e300b5ae/h1_oi_accum_results.json`._