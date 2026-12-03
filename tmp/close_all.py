
import sys; sys.path.insert(0,"/home/user/projects/tqa-f")
from tqa_f.connector.exchange_mt5 import ExchangeMT5
ex=ExchangeMT5()
for p in ex.get_positions():
    print("close", p.symbol, p.direction, p.quantity, p.ticket, p.id, ex.close_position(p))
