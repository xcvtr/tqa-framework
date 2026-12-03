
import sys; sys.path.insert(0,"/home/user/projects/tqa-f")
from tqa_f.connector.exchange_mt5 import ExchangeMT5
ex=ExchangeMT5()
class P: pass
p=P(); p.symbol="audusd"; p.direction="SHORT"; p.entry_price=0.0; p.quantity=0.01; p.ticket=2042469519; p.id=None
print("RES", ex.close_position(p))
