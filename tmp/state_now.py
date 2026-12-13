
import psycopg2
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres"); cur=c.cursor()
cur.execute("select balance,equity,positions_count,updated_at from fx_top.mt5_account")
print("ACC",cur.fetchone())
cur.execute("select p->>'symbol',p->>'volume',p->>'profit',p->>'comment' from fx_top.mt5_account a, jsonb_array_elements(a.positions) p")
for r in cur.fetchall(): print("P",r)
cur.execute("""select count(*) filter (where type='ENTER'), count(*) filter (where type='EXIT')
 from fx_top.mt5_signals where created_at >= to_timestamp(1796284800)""")
print("SIG since start", cur.fetchone())
