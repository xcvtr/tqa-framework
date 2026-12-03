
import psycopg2
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres")
cur=c.cursor()
cur.execute("select positions, updated_at from fx_top.mt5_account")
pos,up=cur.fetchone(); print("UPD",up)
for p in pos: print("POS",p['symbol'],p['volume'],p['ticket'],p['comment'],p['profit'])
