
import psycopg2
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres")
cur=c.cursor()
cur.execute("select table_schema||'.'||table_name from information_schema.tables where table_name like '%deal%' or table_name like '%histor%' or table_name like '%trade%'")
print("TABLES",cur.fetchall())
cur.execute("select id,type,ref,symbol,lot,created_at,processed_at,error from fx_top.mt5_signals order by created_at desc limit 12")
for r in cur.fetchall(): print("SIG",r)
