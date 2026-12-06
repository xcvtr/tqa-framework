#!/usr/bin/env python3
"""Проверка C-2: чужие позиции брокера (без нашего eid) не закрываются; свои — закрываются."""
import sys
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
sys.path.insert(0, '/home/user/projects/tqa-f/strategies/fibretr')
from tqa_f.connector.exchange_base import Position
from run_fibretr_live import LiveEngine, load_cfg

class Ex:
    def __init__(self, pos):
        self.pos, self.closed = pos, []
    def get_positions(self):
        return self.pos
    def close_position(self, p):
        self.closed.append((p.symbol, p.direction, p.quantity))
        self.pos = [x for x in self.pos if x.ticket != p.ticket]

eng = LiveEngine(load_cfg(pg=None))
eng.desired = []                                   # модель считает себя flat
ex = Ex([Position(symbol='NZDUSD', direction='LONG', entry_price=0.53782, current_price=0.53781,
                  quantity=0.04, id='c8b8f1a27bbb', ticket=1),
         Position(symbol='XAUUSD', direction='SHORT', entry_price=2400.0, current_price=2400.0,
                  quantity=0.01, id=None, ticket=2)])   # чужая (ручная)
for _ in range(3):
    eng.sync(ex, log=False)
print('closed =', ex.closed)
assert ('nzdusd', 'LONG', 0.04) in ex.closed, 'своя позиция не закрыта'
assert not any(c[0] == 'xauusd' for c in ex.closed), 'ЧУЖАЯ позиция закрыта — потеря денег'
print('OK: свои закрываются, чужие не тронуты')
