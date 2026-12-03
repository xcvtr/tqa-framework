
import os,sys
sys.path.insert(0,"/home/user/projects/tqa-f"); sys.path.insert(0,"/home/user/projects/tqa-f/strategies/fibretr")
os.environ["FOREX_FULL_REPLAY"]="1"
import run_fibretr_live as RL
from tqa_f.connector.exchange_mt5 import ExchangeMT5
import main as M
