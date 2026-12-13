"""MT5-коннектор для TQA-F: сигналы на исполнение живым мостом в контейнере mt5.

Канал: прод-PG fx_top.mt5_signals. Мост (docker mt5, wine MT5, AlfaForex демо)
читает строки WHERE processed_at IS NULL AND created_at>NOW()-30min и исполняет.
Этот коннектор — только ПИСАТЕЛЬ сигналов + читатель позиций/баланса из
зеркал моста (fx_top.mt5_account/mt5_positions). Сам ордера не исполняет.

Контракт таблицы (создаёт мост, мы не создаём):
  id          TEXT PK
  type        'ENTER' | 'EXIT'
  action      'BUY' | 'SELL'
  symbol      без rfd-суффикса (мост сам добавит)
  entry       NUMERIC (цена-подсказка; исполнение по рынку ти��а)
  sl_pips     NUMERIC (стоп, мост переведёт в цену)
  tp_pips     NUMERIC
  lot_size    NUMERIC (объём = рассчитанный executor'ом)
  created_at  TIMESTAMPTZ
  processed_at TIMESTAMPTZ NULL

Параметры из env (как мост): FOREX_PG_HOST/PORT/NAME/USER/PASS.
"""
from __future__ import annotations

import os
import uuid
from typing import Optional

try:
    import psycopg2
    import psycopg2.extras
except Exception:  # pragma: no cover
    psycopg2 = None

from tqa_f.connector.exchange_base import (ExchangeBase, ExchangeConfig,
                                           Position, Signal)


def _env(*names, default=""):
    for n in names:
        v = os.environ.get(n)
        if v:
            return v
    return default


class ExchangeMT5(ExchangeBase):
    def __init__(self, config: ExchangeConfig | None = None):
        super().__init__(config or ExchangeConfig(name="mt5", testnet=True))
        self._host = _env("FOREX_PG_HOST", default="10.0.0.64")
        self._port = int(_env("FOREX_PG_PORT", default="5432"))
        self._db = _env("FOREX_PG_NAME", "FOREX_PG_DBNAME", default="forex")
        self._user = _env("FOREX_PG_USER", default="postgres")
        self._pass = _env("FOREX_PG_PASS", "FOREX_PG_PASSWORD", default="")
        if psycopg2 is None:
            raise RuntimeError("psycopg2 недоступен — коннектор MT5 не работает")

    def _conn(self):
        return psycopg2.connect(host=self._host, port=self._port, dbname=self._db,
                                user=self._user, password=self._pass,
                                connect_timeout=8)

    # ── цены: последний снэпшот моста (fx_top.mt5_account.positions JSONB) ──
    def get_price(self, symbol: str) -> float:
        rows = self._positions_jsonb()
        for p in rows:
            if p.get("symbol", "").lower().replace("rfd", "") == symbol.lower():
                return float(p.get("price_current", p.get("price_open", 0.0)))
        return 0.0

    def fill_price(self, symbol: str, side: str, ref_price: float) -> float:
        # Исполнение по рынку мостом (ask/bid тика), проскальзывание считает executor.
        return float(ref_price)

    def _positions_jsonb(self) -> list[dict]:
        with self._conn() as c:
            with c.cursor() as cur:
                cur.execute("SELECT positions FROM fx_top.mt5_account WHERE id=1")
                row = cur.fetchone()
        if not row or not row[0]:
            return []
        return row[0] if isinstance(row[0], list) else []

    # ── позиции: зеркало моста (свежий снэпшот аккаунта) ──
    def get_positions(self) -> list[Position]:
        raw = self._positions_jsonb()
        # id в комментарии EA бывает не наш ref (uuid) → достаём ref по тикету из signals,
        # иначе движок не сопоставит позицию и будет слать ENTER каждый poll (cp.014).
        _tk = [int(p["ticket"]) for p in raw if p.get("ticket")]
        refs = {}
        if _tk:
            try:
                with self._conn() as c, c.cursor() as cur:
                    cur.execute("SELECT ticket, ref FROM fx_top.mt5_signals WHERE ticket = ANY(%s) AND ref IS NOT NULL", (_tk,))
                    refs = dict(cur.fetchall())
            except Exception:
                refs = {}
        out = []
        for p in raw:
            sym = str(p.get("symbol", "")).replace("rfd", "").upper()
            cmt = str(p.get("comment") or "")
            eid = cmt[4:] if cmt.startswith("TQA-") and "CLOSE" not in cmt else None
            if p.get("ticket") and int(p["ticket"]) in refs:
                eid = refs[int(p["ticket"])]  # ref из signals приоритетнее комментария EA
            out.append(Position(
                symbol=sym, direction="LONG" if (p.get("type") or "").lower() == "buy" else "SHORT",
                entry_price=float(p.get("price_open", 0.0)),
                current_price=float(p.get("price_current", p.get("price_open", 0.0))),
                quantity=float(p.get("volume", 0.0)), id=eid,
                ticket=int(p["ticket"]) if p.get("ticket") else None))
        return out

    # ── исполнение сигнала: запись в канал моста ──
    def open_position(self, signal: Signal, quantity: float) -> Optional[Position]:
        sig_id = str(uuid.uuid4())
        ref = getattr(signal, "strategy", "") or None  # id входа (1:1) → comment TQA-<ref>
        with self._conn() as c:
            with c.cursor() as cur:
                cur.execute(
                    """INSERT INTO fx_top.mt5_signals (id, type, action, symbol, entry, sl_pips, tp_pips, lot_size, ref)
                       VALUES (%s, 'ENTER', %s, %s, %s, %s, %s, %s, %s)""",
                    (sig_id, "BUY" if signal.direction == "LONG" else "SELL",
                     signal.symbol, signal.price, 0, 0, quantity, ref))
            c.commit()
        return Position(symbol=signal.symbol, direction=signal.direction,
                        entry_price=signal.price, current_price=signal.price,
                        quantity=quantity, id=ref or sig_id, entry_time=signal.timestamp)

    def close_position(self, position: Position) -> bool:
        sig_id = str(uuid.uuid4())
        with self._conn() as c:
            with c.cursor() as cur:
                cur.execute(
                    """INSERT INTO fx_top.mt5_signals (id, type, action, symbol, entry, sl_pips, tp_pips, lot_size, ticket, ref)
                       VALUES (%s, 'EXIT', %s, %s, %s, 0, 0, %s, %s, %s)""",
                    (sig_id, "BUY" if position.direction == "SHORT" else "SELL",
                     position.symbol, position.entry_price, position.quantity,
                     position.ticket, position.id))
            c.commit()
        return True


    # ── pending-лимитка (канон fibretr: вход по уровню отката) ──
    def place_limit(self, signal: Signal, quantity: float, expires_at=None) -> bool:
        sig_id = str(uuid.uuid4())
        ref = getattr(signal, "strategy", "") or None
        with self._conn() as c:
            with c.cursor() as cur:
                cur.execute(
                    """INSERT INTO fx_top.mt5_signals (id, type, action, symbol, entry, sl_pips, tp_pips, lot_size, ref, expires_at)
                       VALUES (%s, 'LIMIT', %s, %s, %s, 0, 0, %s, %s, %s)""",
                    (sig_id, "BUY" if signal.direction == "LONG" else "SELL",
                     signal.symbol, float(signal.price), quantity, ref, expires_at))
            c.commit()
        return True

    def cancel_limit(self, symbol: str, ref: str) -> bool:
        sig_id = str(uuid.uuid4())
        with self._conn() as c:
            with c.cursor() as cur:
                cur.execute(
                    """INSERT INTO fx_top.mt5_signals (id, type, action, symbol, entry, sl_pips, tp_pips, lot_size, ref)
                       VALUES (%s, 'CANCEL', 'BUY', %s, 0, 0, 0, 0, %s)""",
                    (sig_id, symbol, ref))
            c.commit()
        return True

    def get_balance(self) -> float:
        # realized balance (без плавающего) — якорь для eq_offset; equity плавает от MTM
        with self._conn() as c, c.cursor() as cur:
            cur.execute("SELECT balance FROM fx_top.mt5_account WHERE id=1 ORDER BY updated_at DESC LIMIT 1")
            row = cur.fetchone()
        return float(row[0]) if row else 0.0

    def get_account_balance(self) -> float:
        with self._conn() as c:
            with c.cursor() as cur:
                cur.execute("SELECT equity FROM fx_top.mt5_account WHERE id=1 ORDER BY updated_at DESC LIMIT 1")
                row = cur.fetchone()
        return float(row[0]) if row else 0.0
