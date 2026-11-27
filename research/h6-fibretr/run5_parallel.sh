#!/usr/bin/env bash
# Надёжный параллельный прогон ampl_seq5: независимые OS-процессы (без pickling).
set -euo pipefail
cd /home/user/projects/tqa-f
RES=research/h6-fibretr
PY="python3 $RES/ampl_seq5.py"
NJOBS=14
NCHUNK=8   # пар на воркер

# список пар (все 115 из спеков), sorted, чанками по NCHUNK -> файл chunks
python3 - "$RES" "$NJOBS" <<'EOF'
import json,sys,os
res, njobs = sys.argv[1], int(sys.argv[2])
sp = json.load(open(os.path.join(res,'alfaspecs/ALFA_parsed.json')))
pairs = sorted(sp.keys())
os.makedirs(f'{res}/chunks', exist_ok=True)
for f in os.listdir(f'{res}/chunks'):
    os.remove(f'{res}/chunks/{f}')
nchunk = max(1, (len(pairs)+njobs-1)//njobs)
chunks = [pairs[i:i+nchunk] for i in range(0,len(pairs),nchunk)]
for i,ch in enumerate(chunks):
    open(f'{res}/chunks/c{i:02d}','w').write(','.join(ch)+'\n')
print(len(chunks),'chunks of',nchunk)
EOF

: > $RES/run5.log
# каждый чанк -> отдельный процесс, до NJOBS одновременно
ls $RES/chunks/c* | xargs -P $NJOBS -I{} bash -c \
  "ONLY_PAIRS=\$(cat {}) FORCE=1 PYTHONHASHSEED=0 timeout 3600 $PY >> $RES/run5.log 2>&1; echo \"DONE {} rc=\$?\" >> $RES/run5.log"

echo "ALL_WORKERS_DONE"
