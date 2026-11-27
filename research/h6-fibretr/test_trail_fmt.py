import numpy as np
# Синтетика: проверка векторной формулы трейла против наивного цикла по барам.
# Гипотеза бага: px_out = runmax[i] - tT*atr0 при i=первый hit. Проверим.
rng=np.random.default_rng(0)
for trial in range(2000):
    n=int(rng.integers(5,60))
    # ценовой ряд long: дрейф вверх + шум, hi/lo
    c=np.cumsum(rng.normal(0.1,1,n))
    hi=c+rng.uniform(0,1,n); lo=c-rng.uniform(0,1,n)
    epx=float(c[0]-0.5); atr0=2.0; a=1.0; tT=2.0  # act=1ATR, trail=2ATR
        # 1) векторная версия (как в "фикс" py: runmax по seg)
        runmax=np.maximum.accumulate(hi)
        act=runmax-epx>=a*atr0
        hit=act&(lo<=runmax-tT*atr0)
        px_v=None
        if hit.any():
            i=int(np.argmax(hit)); px_v=runmax[i]-tT*atr0
        # 2) векторная версия (как в ampl_vect.py): runmax, но ПЕЧАТЬ i-го
        if hit.any():
            i2=int(np.argmax(hit)); px_v2=runmax[i2]-tT*atr0
        else:
            px_v2=hi[-1]
        px_v = px_v if px_v is not None else hi[-1]
    # наивный цикл: как в исходном ampl_test (эталон)
    best=epx; px_n=None
    for i in range(n):
        if hi[i]>best: best=hi[i]
        if best-epx>=a*atr0:
            if lo[i]<=best-tT*atr0:
                px_n=best-tT*atr0; break
    if px_n is None: px_n=hi[-1]
    if abs(px_v-px_n)>1e-9:
        print('MISMATCH trial',trial,'vector',px_v,'loop',px_n); break
else:
    print('OK: векторная формула совпадает с наивным циклом на',2000,'триалах')
