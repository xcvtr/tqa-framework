
import psycopg2
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres")
cur=c.cursor()
for t in ("mt5_signals","mt5_trade_log","mt5_account"):
    cur.execute("select column_name,data_type from information_schema.columns where table_schema='fx_top' and table_name=%s order by ordinal_position",(t,))
    print(t, [r[0] for r in cur.fetchall()])
