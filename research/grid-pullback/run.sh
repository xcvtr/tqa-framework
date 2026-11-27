#!/bin/bash
# Воспроизводимый прогон кирпича grid-pullback (V2 — шорт в откат, главный вариант)
set -e
cd "$(dirname "$0")/../h6-fibretr"
export PYTHONHASHSEED=0
echo "=== V2 IS 2025 ==="
PRES_YEAR=2025 python3 grid_v2.py
echo "=== V2 OOS 2026 ==="
PRES_YEAR=2026 python3 grid_v2.py
