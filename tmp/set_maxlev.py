import psycopg2,json
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres")
cur=c.cursor()
cur.execute("select yaml from shared.strategies where name='fibretr' and version='live'")
y=json.loads(cur.fetchone()[0]); y['MAXLEV']=15.0
cur.execute("update shared.strategies set yaml=%s, updated_at=now() where name='fibretr' and version='live'",(json.dumps(y),))
c.commit()
cur.execute("select yaml from shared.strategies where name='fibretr' and version='live'")
print(cur.fetchone()[0])
