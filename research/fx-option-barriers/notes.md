# Step 0 — маппинг
- FX-опционы OTC: центрального фида нет (DTCC нет public, Investing 403, GitHub пусто).
- Path A проверяемо на forex.bars СЕЙЧАС (круглые уровни = прокси OTC гамма-barriers).
- Path B: только вперёд. Исторический календарь несуществующий → не бэктест.
- Уровни round для 5-знач FX: X.XX00 (EURUSD 1.1000), whole/50 (JPY 105.00, 107.50), XAU whole (4400).
