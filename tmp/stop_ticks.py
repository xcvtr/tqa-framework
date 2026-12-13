#!/usr/bin/env python3
"""STOPX на реальных тиках: цена первого тика, пробившего стоп (вместо экстремума M1).
ticks_ecn = loader_ts + 7200 (проверено: 1769154180 -> 12:43 Moscow)."""
import pandas as pd, clickhouse_connect as cc

d = pd.read_csv('/home/user/projects/tqa-f/tmp/stops_k15.csv')
c = cc.get_client(host='10.0.0.64', port=8123, database='forex')
rows = []
for r in d.itertuples():
    t0 = int(r.ts) + 7200
    cond = f"bid <= {r.st}" if r.short == 0 else f"bid >= {r.st}"
    q = (f"SELECT argMin(time,time) t, argMin(bid,time) px, count() n FROM forex.ticks_ecn "
         f"WHERE symbol='{r.pair.upper()}' AND time BETWEEN toDateTime({t0}) AND toDateTime({t0+60}) "
         f"AND {cond}")
    res = list(c.query(q).named_results())
    if res and res[0]['n']:
        rows.append((r.pair, r.ts, r.st, r.pxo, res[0]['px'], r.short, r.nom, r.pxc))
    else:
        rows.append((r.pair, r.ts, r.st, r.pxo, None, r.short, r.nom, r.pxc))
x = pd.DataFrame(rows, columns=['pair','ts','st','pxo_stopx','pxo_tick','short','nom','pxc'])
x['pip'] = x.pair.str.contains('JPY').map({True:0.01, False:0.0001})
x['over_stopx'] = (x.pxo_stopx - x.st).abs() / x.pip
x['over_tick'] = (x.pxo_tick - x.st).abs() / x.pip
x.to_csv('/home/user/projects/tqa-f/tmp/stops_ticks.csv', index=False)
ok = x[x.pxo_tick.notna()]
print(f'стопов {len(x)}, тик подтвердил пробой {len(ok)} ({100*len(ok)/len(x):.1f}%)')
print(f'нет тика в минуте (нет данных/пары): {x.pxo_tick.isna().sum()}')
print('перебор уровня стопа, пипсы:')
print('  STOPX (экстремум M1): median %.1f p75 %.1f p90 %.1f max %.0f' % (
    x.over_stopx.median(), x.over_stopx.quantile(.75), x.over_stopx.quantile(.9), x.over_stopx.max()))
print('  реальный первый тик : median %.1f p75 %.1f p90 %.1f max %.0f' % (
    ok.over_tick.median(), ok.over_tick.quantile(.75), ok.over_tick.quantile(.9), ok.over_tick.max()))
# денежная разница: STOPX-цена vs цена первого тика
y = ok.copy()
y['d_usd'] = y.nom * (y.over_stopx - y.over_tick) / 10000 * y.pip  # доля номинала
print(f'\nсуммарный перерасход STOPX против реальных тиков: ${y.d_usd.sum():,.0f} '
      f'({100*y.d_usd.sum()/100000:.0f}% стартового капитала)')
print('по парам (median перебора, пипсы):')
print(ok.groupby('pair')[['over_stopx','over_tick']].median().round(2).to_string())
