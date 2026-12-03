
import psycopg2
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres")
cur=c.cursor()
cur.execute("select column_name from information_schema.columns where table_schema='fx_top' and table_name='mt5_signals'")
print("COLS",[r[0] for r in cur.fetchall()])
cur.execute("select * from fx_top.mt5_signals where ref='f4a1bfb6a952' order by created_at")
for r in cur.fetchall(): print("SIG",r)
cur.execute("select column_name from information_schema.columns where table_schema='fx_top' and table_name='mt5_trade_log'")
print("LOGCOLS",[r[0] for r in cur.fetchall()])
