
import psycopg2
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres")
cur=c.cursor()
cur.execute("""select s.id,s.ref,s.symbol,s.created_at,s.processed_at from fx_top.mt5_signals s
where s.type='ENTER' and s.processed_at is not null and s.created_at > now()-interval '60 min'
  and not exists (select 1 from fx_top.mt5_signals e where e.type='EXIT' and e.ref=s.ref)
  and not exists (select 1 from fx_top.mt5_account a, jsonb_array_elements(a.positions) p
                  where p->>'comment' like 'TQA-'||s.ref||'%')""")
for r in cur.fetchall(): print("MISS", r, len(str(r[1])))
cur.execute("select p->>'symbol',p->>'comment' from fx_top.mt5_account a, jsonb_array_elements(a.positions) p")
for r in cur.fetchall(): print("POS", r)
