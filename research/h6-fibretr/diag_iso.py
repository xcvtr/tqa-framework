"""Диаг: итерационная декомпозиция notional для ISO (tryrub, combo 0.25_1_1.0_0.2)."""
import sys, json, os, time
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
import numpy as np
import ampl_comp_port as ACP
import ampl_boost as AB

HERE = ACP.HERE
specs = json.load(open(ACP.SPECFILE))
fx = {k: v for k, v in specs.items() if v.get('type') == 'fx'}
existing = {f.replace('.json', '') for f in os.listdir(HERE + '/ampl_data') if f.endswith('.json')}
fx = {k: v for k, v in fx.items() if k in existing}
pl = ACP.load_one('tryrub', fx['tryrub'])
pev = ACP.build_pair_events(pl['hlo'], pl, pl['p'], pl['spec'].get('spread_pts'),
                            pl['spec'].get('spread_pct'), pl['spec'].get('swap_l') or 0.0,
                            pl['spec'].get('swap_s') or 0.0, 0.25, 1)
S, E, D, EP, BU, w = pev
order = np.argsort(S, kind='stable')
Sr, Er, Dr, EPr, BUr, wr = S[order], E[order], D[order], EP[order], BU[order], w[order]
n = len(pl['hlo'][2]); leverage = pl['leverage']; p = pl['p']; g = 0.2
notional = np.full(len(Sr), g * ACP.BASE_CAP)
t0 = time.time()
for it in range(12):
    eq, mdd_abs, mdd_pct, net = AB.build_curve(Sr, Er, Dr, EPr, BUr, notional, pl['hlo'][2], n, leverage, p)
    eq_at_in = eq[np.clip(Sr - 1, 0, n - 1)]
    new = wr * g * eq_at_in
    conv = np.allclose(new / np.maximum(1.0, notional), 1.0, atol=1e-4)
    print(f'it={it} eq_last={eq[-1]:,.0f} eq_in_max={eq_at_in.max():,.0f} notional_max={notional.max():,.0f} new_max={new.max():,.0f} conv={conv}')
    if it and conv: notional = new; break
    notional = new
eq, mdd_abs, mdd_pct, net = AB.build_curve(Sr, Er, Dr, EPr, BUr, notional, pl['hlo'][2], n, leverage, p)
print(f'FINAL net={net:,.0f} mdd={mdd_pct:.2f}% eq[-1]={eq[-1]:,.0f} peak={np.maximum.accumulate(eq).max():,.0f}')
print(f't={time.time()-t0:.0f}s')
