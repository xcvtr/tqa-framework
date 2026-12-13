
import psycopg2
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres"); cur=c.cursor()
cur.execute("select positions from fx_top.mt5_account"); pos=cur.fetchone()[0]
by_comment={}
for p in pos: by_comment.setdefault((p.get('comment') or '')[:16], p['ticket'])
cur.execute("""select id, ref, created_at from fx_top.mt5_signals s
 where type='ENTER' and ticket is null
   and not exists (select 1 from fx_top.mt5_signals e where e.type='EXIT' and e.ref=s.ref)
 order by created_at desc""")
rows=cur.fetchall(); n=0
for sid, ref, _ in rows:
    if not ref: continue
    tk=by_comment.get(('TQA-'+ref[:12])[:16])
    if tk:
        cur.execute("update fx_top.mt5_signals set ticket=%s where id=%s",(tk,sid)); n+=1
c.commit(); print("backfilled",n,"of",len(rows))
cur.execute("select count(*) from fx_top.mt5_signals where type='ENTER' and ticket is null and processed_at is not null and created_at>now()-interval '24 hours'")
print("still null 24h:",cur.fetchone()[0])
