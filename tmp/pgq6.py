
import psycopg2
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres")
cur=c.cursor()
cur.execute("select created_at,action,symbol,lot_size,ticket,ref from fx_top.mt5_signals where created_at > now() - interval '90 minutes' order by created_at")
for r in cur.fetchall(): print(r)
