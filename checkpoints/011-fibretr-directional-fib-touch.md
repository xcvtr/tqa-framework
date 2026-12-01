---
title: "fibretr: фикс направленного касания фибо — PnL бэктеста упал в ~1900×"
checkpoint: 011
date: 2026-12-02
tags: [checkpoint, tqa-f, fibretr, bugfix, look-ahead, backtest]
---

# 011 — fibretr: направленное касание фибо (фикс look-ahead)

Дата: 2026-12-02 (UTC). Проект: `tqa-f`.

## Что было сломано

`make_events` проверял касание фибо-уровня ретестмента **одной** веткой для обоих направлений:

```python
rmin = np.minimum.accumulate(lo[t+1:])
lim_pos = np.searchsorted(-rmin, -lvl); lim_ok = rmin[lim_pos] <= lvl
```

Для SHORT уровень отката лежит ВЫШЕ текущей цены → `rmin <= lvl` истинно на первом баре
после импульса **всегда**. Вход букуется по цене уровня, которой рынок не достигал:
замер по live-сделкам 02.12 — 7.3 / 16.7 / 18.3 / 23.8 / 38.4 пп. Лонги были здоровы.

Диагностика (аудит live): `eq_full` модели 2517.73 vs equity брокера 2397.47 → **+120.26 USD**
завышения при 8 позициях. Причина — 4 фантомных шорта (eurusd×2, gbpusd, nzdusd) + chfjpy
без тикета у брокера. Исполнение, лоты, формула MTM — корректны.

## Что сделано

| Файл | Изменение |
|---|---|
| `research/h6-fibretr/fibretr_mtm_amp.py` | short-ветка: ретест по `running_max` (`rmax >= lvl`), пробой по `running_min` (`rmin < ll`); LONG не тронут |
| `research/h6-fibretr/fibretr_mtm_sweep.py` | то же (свип-копия) |
| `research/h6-fibretr/fibretr_mtm_sweep2.py` | то же |
| `scripts/fibretr_m15_mtm.py` | то же |

Уже корректные (не тронуты): `portfolio_fx.py`, `roi_year_fx.py`, `recalc_cost.py`,
`scripts/fibretr_backtest.py`, `scripts/fibretr_backtest_m15.py`, `grid_mtm_amp.py` (grid —
двусторонний по построению).

Live паритет сохранён по построению: `run_fibretr_live.py` импортирует тот же
`fibretr_mtm_amp` → рестарт сервиса = фикс в лайве.

## Результат (портфель fibo 0.003 / grid 0.0015, PRIO=fibo)

| Год | Было | Стало |
|---|---|---|
| 2026 | fills 2638, WR 68.2%, **+2 687 338 %**, MDD −16.38% | fills 1657, WR 57.5%, **+1398.8 %**, MDD −17.90% |
| 2025 | **+5.5e5 %**, MDD −18.35% | fills 1673, WR 60.9%, **+2175.4 %**, MDD −18.35% |

Падение 2026 в ~1920×. Это ожидаемо: баг добавлял входы по недостижимым ценам строго в сторону
профита (look-ahead). Честный порядок величины — **тысячи %/год при MDD ~18%**, не миллионы.

## Проверки

- Корректность входа: 17/17 входов после `start_ts` лайва реально касаются своего уровня
  баром входа (до фикса 5 из 12 шортов — фантомы).
- Паритет детекции: `LiveEngine._fibo_trades()` = 3173 сделок, `PB.fibo_trades_unified()` = 3173;
  grid 832 = 832. Расхождение `filled` (1746 vs 1657) — в ГО-гейте/порядке MTM, не в детекции
  (существовало и раньше).
- `test_parity_eq.py` EXIT=0.

## Live

- Сервис рестартован на фиксе (`tqa-f-fibretr`, PID 1273893): cold start пересобрал desired →
  закрыты все 8 позиций, включая 4 фантомных шорта; реализовано ≈ +21 USD (совпало с брокерским
  open profit 21.12). Дальше движок входит только по валидным касаниям.
- `eq_offset=+21.21`, `eq` = баланс брокера.

## Как продолжить

```bash
systemctl --user status tqa-f-fibretr
tail -20 /home/user/projects/tqa-f/strategies/fibretr/live.log      # [poll] eq_full vs брокер
cd /home/user/projects/tqa-f/research/h6-fibretr && python3 portfolio_backtest.py
```

Правило на будущее: **любой двунаправленный тест «касания уровня» проверять по направлению**
(LONG → running min, SHORT → running max) и валидировать инвариантом `low<=entry<=high` в баре
входа. Занесено в скиллы `backtest-audit` и `fibretr-tqa-f`.

## Файлы

- `research/h6-fibretr/fibretr_mtm_amp.py` (главный), `fibretr_mtm_sweep.py`, `fibretr_mtm_sweep2.py`, `scripts/fibretr_m15_mtm.py`
- `tmp/bt_before_after.sh` — before/after прогон
- `tmp/parity_split.py` — сверка детекции live vs research
