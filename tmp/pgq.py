
import psycopg2,sys
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres")
cur=c.cursor()
cur.execute("select table_schema,table_name from information_schema.tables where table_schema in ('fx_top','public') order by 1,2")
print([r for r in cur.fetchall()])
