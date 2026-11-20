# COT FX Strategy — Hypothesis Status

**Pre-screen result:** |corr(COT net ↔ 1-wk forward return)| = 0.0943 > 0.03 → proceed to hypothesis gen + backtest

**Generated hypotheses** (auto-generated from SPEC pre-registration; each gets a kanban task):

| ID | Title | Status |
|----|-------|--------|
| H3 | COT follow-through edge (Monday close) | DEAD — no edge. |z|≥2.0 COT, Fri→Mon hold, 2019-2026. ALL 7 sym ROI≤0, WR 29-52%, t non-sig (max \|t\|=0.97). Sign not stable across years (0-1/3 positive). |
| H4 | Sign stability across epochs | ✅ DONE — 7/9 syms stable, pooled stable (neg in both epochs). GBP, XAU flip → regime-dependent symbols flagged |
