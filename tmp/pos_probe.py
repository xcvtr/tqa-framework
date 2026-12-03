
import sys; sys.path.insert(0,"/home/user/projects/tqa-f")
from tqa_f.connector.exchange_mt5 import ExchangeMT5
ex=ExchangeMT5()
print("bal", ex.get_account_balance())
for p in ex.get_positions():
    print(p)
