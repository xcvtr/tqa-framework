import MetaTrader5 as mt5, datetime as d
mt5.initialize()
print("POS", [(p.ticket,p.symbol,float(p.volume),p.comment) for p in (mt5.positions_get() or [])])
h=mt5.history_deals_get(d.datetime.now()-d.timedelta(hours=3), d.datetime.now())
print("HIST", [(x.ticket,x.position_id,x.symbol,float(x.volume),x.entry,float(x.profit),x.comment) for x in (h or []) if x.position_id==2042469519])
