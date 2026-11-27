import numpy as np
rng=np.random.default_rng(0)
for trial in range(10000):
    n=int(rng.integers(5,80))
    c=np.cumsum(rng.normal(0.05,1,n))
    hi=c+rng.uniform(0.2,1,n); lo=c-rng.uniform(0.2,1,n)
    epx=float(c[0]-0.5); atr0=2.0; a=1.5; tT=0.8
    runmax=np.maximum.accumulate(hi)
    act=runmax-epx>=a*atr0
    hit=act&(lo<=runmax-tT*atr0)
    px_v=float(runmax[int(np.argmax(hit))]-tT*atr0) if hit.any() else float(hi[-1])
    best=epx; px_n=float(hi[-1])
    for i in range(n):
        best=max(best,hi[i])
        if best-epx>=a*atr0 and lo[i]<=best-tT*atr0:
            px_n=best-tT*atr0; break
    if abs(px_v-px_n)>1e-9:
        print('MISMATCH',trial,'vec',round(px_v,4),'loop',round(px_n,4)); break
else:
    print('OK 10000: векторная формула совпадает с эталоном')
