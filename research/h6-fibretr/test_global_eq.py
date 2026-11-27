"""Synthetic correctness test for build_global_eq (no /tmp)."""
import sys
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
import numpy as np
from ampl_comp_port import build_global_eq, BASE_CAP

# Case 1: two pairs, different ts grids/lengths. Cash-pool invariant:
# sum curve MDD cannot exceed max single-pair MDD when weights equal & starts aligned.
def mdd(curve):
    pk = np.maximum.accumulate(curve)
    return float(((pk - curve) / pk).max() * 100)

# pair A: ts 0..9, pnl ramps +2*BASE then drops; pair B: ts 5..14, ramp
tsA = np.arange(0, 10, dtype='int64')
eqA = BASE_CAP + np.array([0,1,1,2,-3,-1,0,1,2,3]) * BASE_CAP * 0.01
tsB = np.arange(5, 15, dtype='int64')
eqB = BASE_CAP + np.array([0,1,2,3,2,1,0,1,2,4]) * BASE_CAP * 0.01

u, tot = build_global_eq([tsA, tsB], [eqA, eqB], 2 * BASE_CAP)
print('case1 union len', len(u), 'expect 15 ->', len(u) == 15)
print('case1 start', tot[0], 'expect', 2 * BASE_CAP, '->', abs(tot[0]-2*BASE_CAP) < 1)
# at ts=0..4 only A active: total = 2BASE + pnlA
print('case1 at ts=4 total-BASE', tot[4] - 2*BASE_CAP, 'expect pnlA4=',
      eqA[4] - BASE_CAP, '->', abs((tot[4]-2*BASE_CAP)-(eqA[4]-BASE_CAP)) < 1)
# at ts>=9 both active (forward-filled): total = 2BASE + pnlA_last + pnlB
i14 = np.where(u == 14)[0][0]
exp = 2*BASE_CAP + (eqA[-1]-BASE_CAP) + (eqB[-1]-BASE_CAP)
print('case1 at ts=14 total', tot[i14], 'expect', exp, '->', abs(tot[i14]-exp) < 1)
print('case1 global mdd', round(mdd(tot),2), 'singleA mdd', round(mdd(eqA),2),
      'singleB mdd', round(mdd(eqB),2))

# Case 2: identical ts/curves -> must equal naive sum exactly
ts = np.arange(0, 20, dtype='int64')
e1 = BASE_CAP + np.cumsum(np.random.RandomState(0).randn(20) * BASE_CAP * 0.01)
e2 = BASE_CAP + np.cumsum(np.random.RandomState(1).randn(20) * BASE_CAP * 0.01)
_, t2 = build_global_eq([ts, ts], [e1, e2], 2 * BASE_CAP)
naive = 2*BASE_CAP + (e1-BASE_CAP) + (e2-BASE_CAP)
print('case2 equal-ts match naive ->', np.allclose(t2, naive))

# Case 3: one pair starts much later; early bars must NOT create phantom dip
tsC = np.arange(1000, 1010, dtype='int64'); eqC = BASE_CAP + np.arange(10)*BASE_CAP*0.01
tsD = np.arange(0, 1010, dtype='int64'); eqD = BASE_CAP + np.cumsum(np.random.RandomState(5).randn(1010)*BASE_CAP*0.001)
u3, t3 = build_global_eq([tsC, tsD], [eqC, eqD], 2*BASE_CAP)
print('case3 no phantom dip: global mdd', round(mdd(t3),2),
      'max single', round(max(mdd(eqC), mdd(eqD)),2),
      '-> bounded', mdd(t3) <= max(mdd(eqC), mdd(eqD)) + 1e-6)
