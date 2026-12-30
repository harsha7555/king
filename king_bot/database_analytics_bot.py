import sqlite3
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


class DatabaseAnalyticsBot:
    """SQLite trade ledger with automatic schema migration for expiry, OI, and volume."""

    def __init__(self, db_path: str = "king_bot.db"):
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS trades (
                    id TEXT PRIMARY KEY,
                    date TEXT,
                    ist_time TEXT,
                    stock TEXT,
                    option_label TEXT,
                    strike_type TEXT,
                    strategy TEXT,
                    risk TEXT,
                    expiry TEXT,
                    oi INTEGER DEFAULT 0,
                    volume INTEGER DEFAULT 0,
                    entry_price REAL DEFAULT 0.0,
                    exit_price REAL DEFAULT 0.0,
                    qty INTEGER DEFAULT 1,
                    pnl REAL DEFAULT 0.0,
                    status TEXT DEFAULT 'OPEN',
                    exit_reason TEXT DEFAULT ''
                )
                """
            )
            existing_cols = {
                row["name"] for row in conn.execute("PRAGMA table_info(trades)").fetchall()
            }
            migrations = {
                "expiry": "ALTER TABLE trades ADD COLUMN expiry TEXT DEFAULT ''",
                "oi": "ALTER TABLE trades ADD COLUMN oi INTEGER DEFAULT 0",
                "volume": "ALTER TABLE trades ADD COLUMN volume INTEGER DEFAULT 0",
                "exit_reason": "ALTER TABLE trades ADD COLUMN exit_reason TEXT DEFAULT ''",
            }
            for col, ddl in migrations.items():
                if col not in existing_cols:
                    conn.execute(ddl)

    def record_trade(self, trade: dict[str, Any]) -> None:
        now = datetime.now(IST)
        trade_id = str(
            trade.get("id")
            or f"{trade.get('stock', 'UNK')}-{trade.get('option', '')}-{now.strftime('%Y%m%d%H%M%S%f')}"
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO trades (
                    id, date, ist_time, stock, option_label, strike_type, strategy,
                    risk, expiry, oi, volume, entry_price, exit_price, qty, pnl, status, exit_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    expiry=excluded.expiry,
                    oi=excluded.oi,
                    volume=excluded.volume,
                    exit_price=excluded.exit_price,
                    pnl=excluded.pnl,
                    status=excluded.status,
                    exit_reason=excluded.exit_reason
                """,
                (
                    trade_id,
                    str(trade.get("date") or now.strftime("%Y-%m-%d")),
                    str(trade.get("ist_time") or now.strftime("%I:%M:%S %p")),
                    str(trade.get("stock") or trade.get("symbol") or ""),
                    str(trade.get("option") or trade.get("option_label") or ""),
                    str(trade.get("strike_type") or trade.get("strike") or ""),
                    str(trade.get("strategy") or ""),
                    str(trade.get("risk") or ""),
                    str(trade.get("expiry") or ""),
                    int(trade.get("oi") or 0),
                    int(trade.get("volume") or 0),
                    float(trade.get("entry_price") or 0.0),
                    float(trade.get("exit_price") or 0.0),
                    int(trade.get("qty") or 1),
                    float(trade.get("pnl") or 0.0),
                    str(trade.get("status") or "OPEN"),
                    str(trade.get("exit_reason") or ""),
                ),
            )

    def daily_summary(self, date_str: str | None = None) -> dict[str, Any]:
        target_date = date_str or datetime.now(IST).strftime("%Y-%m-%d")
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT strategy, pnl, status FROM trades WHERE date = ?",
                (target_date,),
            ).fetchall()

        closed = [r for r in rows if r["status"] == "CLOSED"]
        winning = sum(1 for r in closed if float(r["pnl"] or 0.0) > 0)
        loss = sum(1 for r in closed if float(r["pnl"] or 0.0) < 0)
        total_pnl = round(sum(float(r["pnl"] or 0.0) for r in closed), 2)

        by_strat: dict[str, float] = {}
        for r in closed:
            s = r["strategy"] or "UNKNOWN"
            by_strat[s] = by_strat.get(s, 0.0) + float(r["pnl"] or 0.0)
        best_strategy = max(by_strat.items(), key=lambda x: x[1])[0] if by_strat else "N/A"

        return {
            "trades": len(rows),
            "winning": winning,
            "loss": loss,
            "pnl": total_pnl,
            "best_strategy": best_strategy,
        }
