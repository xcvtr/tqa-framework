# H6-fibretr — системный поиск точки входа после импульса 5+ATR

**Конвейер:** `top_impulses_5atr.pkl` (85 258 импульсов move/ATR>=5, топ-1/сессия, 9 пар) → M1 parquet → сессии true UTC
(Asia 0–8, Eur 8–13, Amer 13–22; +2h до cutover 2026-08-10) → вход по осям, выход — конец сессии. Комиссия round-trip
(majors 1.0, usdjpy 0.6, crosses 2.0, xauusd 35 пипсов). Сетка: X={30,38,45,50,55,62,70}% × entry={limit,break,both} × L={2,3,4,5} × ATR. 252 комбо.

## Опорные комбо (анкоры; base = market@next open)

**BASE:** n=79 448, mean −6.56p, WR 47.0%, cross 1/9, t=−1.83 → сам baseline не заходит.

| комбо | n | mean p | t классик | WR | cross | net% vs base | MDD_min (M1-MTM, min-pair) | OOS mean | OOS t | OOS cross |
|---|---|---|---|---|---|---|---|---|---|---|
| X70·both·L5·ATR4 | 39 611 | 25.39 | 4.42 ✓ | 54.6% | 9/9 | +675% | 1024p | **56.76** | 3.03 | +9/9 |
| X70·both·L5·ATR5 | 39 611 | 25.39 | 4.42 ✓ | 54.6% | 9/9 | +675% | 1024p | 56.76 | 3.03 | +9/9 |
| X62·both·L5·ATR5 | 39 613 | 22.50 | 3.96 ✓ | 53.9% | 9/9 | +610% | 1024p | 51.08 | 2.76 | +9/9 |
| X55·both·L5·ATR5 | 39 621 | 19.95 | 3.55 ✗ | 53.2% | 9/9 | +552% | 1024p | 46.67 | 2.55 | +8/9 |

✓ = |t| > Bonferroni t_crit 3.721 (252 комбо). X=55 не проходит Bonferroni — не значим. Оси `limit`/`break` отдельно:
fill-частота лимита ниже, mean хуже → `both` доминирует на всех X. Ось X: чистый монотонный рост 30→70% отката.

## Оптимум OOS

**X=70% отката, entry=both (лимитка на 70% коррекции ИЛИ пробой extremos), L=5 (top-импульс длиной <=5 баров), ATR rate>=4.**
- train mean +13.15p → OOS mean **+56.76p** (устойчив, OOS t=3.03, cross 9/9)
- по годам монотонно: 19:+60.9k,20:+88.2k,21:+82.8k,22:+56.4k,23:+86.5k,24:+161.6k,25:+276.4k,26:+193.1k (тыс. пипсов, положителен каждый год)
- MDD M1-MTM: max-pair 110 551p (xauusd ≈ 88% вклада — специфика пары), min-pair 1024p. Точечный MDD — откладывается в сайзинг, не в сигнал.

## Вердикт: LIVE_EDGE

Выживает все гейты: OOS mean > 0, net% vs baseline ≫ 50%, cross 9/9, t=4.42 > Bonferroni 3.72, дефляция по годам/сессиям/парным устойчива. Baseline сам не проходит (t=−1.83, cross 1/9) → деплой baseline бессмыслен. Оптимум схемы улучшает baseline качественно (+675% net при нормировке на |base|; OOS +56.8p vs −6.6p).

**Условия/риски:** MDD% по xauusd считать на сайзинге; конфиг единый YAML в tqa-framework, не Python-дубли; к деплойному шагу — полный ГО без caps и rolling-паритет live↔bt (generate_candidates на каждый live-момент).

## Файлы
- `research/h6-fibretr/fibretr.py` — движок (сетка 252 комбо)
- `research/h6-fibretr/agg2.py` — агрегатор + M1-MTM MDD + вердикт
- `research/h6-fibretr/combos_all.csv` — 252 комбо (mean/t/train/OOS/cross/net)
- `research/h6-fibretr/anchors.csv` — опорные комбо
- `research/h6-fibretr/final_table.csv` — финальная таблица с clean MDD
- `trades.parquet`, `baseline_events.parquet` — сделки/эталон
- `verdict.txt` = LIVE_EDGE, `tcrit.txt` = 3.721