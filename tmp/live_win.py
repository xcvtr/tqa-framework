import psycopg2
c = psycopg2.connect(host="10.0.0.64", dbname="forex", user="postgres")
q = c.cursor()
q.execute("""select created_at, type, action, symbol, lot_size, entry, ticket, ref
             from fx_top.mt5_signals
             where created_at >= '2026-12-03 08:00' and created_at <= '2026-12-03 16:31'
             order by created_at""")
for r in q.fetchall():
    print(r[0].strftime("%H:%M"), r[1], r[2], r[3], r[4], r[5], r[6], (r[7] or "")[:12])
