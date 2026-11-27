# COT FX Strategy — Step 0: Data Mapping

## Symbols & Data Availability
- EUR: COT weekly non-commercial net (long-short) — 880 records 2010-2026, verified
- GBP: same, 880 records 2010-2026
- JPY: same, 880 records 2010-2026
- CHF: same, 880 records 2010-2026
- CAD: same, 880 records 2010-2026
- AUD: same, 880 records 2010-2026
- NZD: same, 880 records 2010-2026
- USD (DXY index): same, 880 records 2010-2026
- XAU (gold, legacy): same, 880 records 2010-2026

## TZ / Convention
- CFTC COT reports are always for the **Tuesday** of the week (positions as of close-of-business Tuesday)
- No additional timezone conversion needed — data is already labeled by release Tuesday
- Convert to daily bars: Monday→Friday per week; Tuesday `date` is week anchor
- Annual epoch split mandatory: breakdown by years 2010–2026 (per death-patterns.md §13)

## Pre-screen (≤2 min, без модели)
- |corr| (COT net ↔ forward 1-week return) ≤ 0.03 → СТОП, полный бэктест не гонять
- Стабильность знака z по годам: знак med не флипает через ≥2 независимых эпохи
- Если эдж держится только в одном году (например, 2025 bull rally) — режим-артефакт, не стратегия

## Step 0 Checklist (verify before any backtest)
- [ ] count weekly bars per symbol per year ≈ 52 × years (verified: 880 records ≈ 17 years × ~52 weeks)
- [ ] per-symbol data consistency: no gaps >2 consecutive missing weeks (check by visual inspection)
- [ ] COT data files in /home/user/tmp/cot_raw/ loaded and parsed OK
- [ ] TZ convention documented: COT Tuesday → weekly bar alignment
- [ ] death-patterns.md compliance: epoch split by years documented

## Working files
- `/home/user/tmp/cot_raw/EUR_cot.json` through `/home/user/tmp/cot_raw/XAU_cot.json` — raw COT JSON from forexia-cot package
- `/home/user/projects/tqa-f/research/cot-fx-strategy/SPEC.md` — pre-registration spec (just committed)
- `/home/user/projects/tqa-f/research/cot-fx-strategy/notes.md` — этот файл
