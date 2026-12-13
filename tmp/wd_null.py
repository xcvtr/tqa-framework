
import psycopg2
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres"); cur=c.cursor()
cur.execute("""select s.id,s.ref,s.symbol,s.created_at from fx_top.mt5_signals s
 where s.type='ENTER' and s.ticket is null and s.processed_at is not null
   and not exists (select 1 from fx_top.mt5_signals e where e.type='EXIT' and e.ref=s.ref)
 order by s.created_at desc limit 15""")
for r in cur.fetchall(): print("NULL", r[2], r[1], r[3])
cur.execute("select p->>'symbol',p->>'ticket',p->>'comment' from fx_top.mt5_account a, jsonb_array_elements(a.positions) p")
print("POS", cur.fetchall())
