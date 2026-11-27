#!/bin/bash
set -e
cd "$(dirname "$0")"
python3 ampl_seq4.py   # 115 пар, MDD MTM M1<=15% риск-сайзинг; пишет в ptrades4/
