
import psycopg2
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres")
cur=c.cursor()
cur.execute("select id,balance,equity,updated_at from fx_top.mt5_account order by updated_at desc limit 5")
for r in cur.fetchall(): print(r)
