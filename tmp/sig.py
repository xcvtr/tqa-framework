
import psycopg2
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres"); cur=c.cursor()
cur.execute("select type,count(*) from fx_top.mt5_signals group by 1 order by 2 desc")
print("TYPES",cur.fetchall())
cur.execute("select column_name from information_schema.columns where table_schema='fx_top' and table_name='mt5_signals'")
print("COLS",[r[0] for r in cur.fetchall()])
cur.execute("select * from fx_top.mt5_signals order by created_at desc limit 3")
cols=[d[0] for d in cur.description]
for r in cur.fetchall(): print(dict(zip(cols,[str(x)[:40] for x in r])))
