
import sys; sys.path.insert(0,"/home/user/projects/tqa-f")
from tqa_f.connector.exchange_mt5 import ExchangeMT5
ex=ExchangeMT5()
class P: pass
p=P(); p.symbol="usdcad"; p.direction="LONG"; p.entry_price=0.0; p.quantity=0.14; p.ticket=2042445495; p.id=None
print(ex.close_position(p))
