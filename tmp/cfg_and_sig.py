
import psycopg2
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres"); cur=c.cursor()
cur.execute("""select created_at,type,symbol,action,lot_size,entry,processed_at is not null,ticket,left(coalesce(ref,''),12)
 from fx_top.mt5_signals where created_at >= '2026-12-03 00:00' and created_at < '2026-12-04 00:00' order by created_at""")
rows=cur.fetchall()
for r in rows: print(r)
print("N",len(rows))
