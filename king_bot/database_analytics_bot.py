import os
import sqlite3
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


class DatabaseAnalyticsBot:
    def __init__(self, db_path: str = "data/king_bot.db"):
        self.db_path = db_path
        parent = os.path.dirname(os.path.abspath(self.db_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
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
                    exit_time TEXT DEFAULT '',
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
                    gross_pnl REAL DEFAULT 0.0,
                    brokerage REAL DEFAULT 0.0,
                    stt REAL DEFAULT 0.0,
                    exchange_txn REAL DEFAULT 0.0,
                    sebi REAL DEFAULT 0.0,
                    ipft REAL DEFAULT 0.0,
                    stamp_duty REAL DEFAULT 0.0,
                    gst REAL DEFAULT 0.0,
                    charges REAL DEFAULT 0.0,
                    pnl REAL DEFAULT 0.0,
                    status TEXT DEFAULT 'OPEN',
                    exit_reason TEXT DEFAULT ''
                )
                """
            )
            existing_cols = {row["name"] for row in conn.execute("PRAGMA table_info(trades)").fetchall()}
            migrations = {
                "exit_time": "ALTER TABLE trades ADD COLUMN exit_time TEXT DEFAULT ''",
                "expiry": "ALTER TABLE trades ADD COLUMN expiry TEXT DEFAULT ''",
                "oi": "ALTER TABLE trades ADD COLUMN oi INTEGER DEFAULT 0",
                "volume": "ALTER TABLE trades ADD COLUMN volume INTEGER DEFAULT 0",
                "gross_pnl": "ALTER TABLE trades ADD COLUMN gross_pnl REAL DEFAULT 0.0",
                "brokerage": "ALTER TABLE trades ADD COLUMN brokerage REAL DEFAULT 0.0",
                "stt": "ALTER TABLE trades ADD COLUMN stt REAL DEFAULT 0.0",
                "exchange_txn": "ALTER TABLE trades ADD COLUMN exchange_txn REAL DEFAULT 0.0",
                "sebi": "ALTER TABLE trades ADD COLUMN sebi REAL DEFAULT 0.0",
                "ipft": "ALTER TABLE trades ADD COLUMN ipft REAL DEFAULT 0.0",
                "stamp_duty": "ALTER TABLE trades ADD COLUMN stamp_duty REAL DEFAULT 0.0",
                "gst": "ALTER TABLE trades ADD COLUMN gst REAL DEFAULT 0.0",
                "charges": "ALTER TABLE trades ADD COLUMN charges REAL DEFAULT 0.0",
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
        entry_hms = str(trade.get("entry_time") or trade.get("ist_time") or now.strftime("%H:%M:%S"))
        exit_hms = str(trade.get("exit_time") or "")
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO trades (
                    id, date, ist_time, exit_time, stock, option_label, strike_type, strategy,
                    risk, expiry, oi, volume, entry_price, exit_price, qty,
                    gross_pnl, brokerage, stt, exchange_txn, sebi, ipft, stamp_duty, gst, charges,
                    pnl, status, exit_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    exit_time=CASE WHEN excluded.exit_time != '' THEN excluded.exit_time ELSE trades.exit_time END,
                    expiry=CASE WHEN excluded.expiry != '' THEN excluded.expiry ELSE trades.expiry END,
                    oi=excluded.oi,
                    volume=excluded.volume,
                    exit_price=excluded.exit_price,
                    gross_pnl=excluded.gross_pnl,
                    brokerage=excluded.brokerage,
                    stt=excluded.stt,
                    exchange_txn=excluded.exchange_txn,
                    sebi=excluded.sebi,
                    ipft=excluded.ipft,
                    stamp_duty=excluded.stamp_duty,
                    gst=excluded.gst,
                    charges=excluded.charges,
                    pnl=excluded.pnl,
                    status=excluded.status,
                    exit_reason=CASE WHEN excluded.exit_reason != '' THEN excluded.exit_reason ELSE trades.exit_reason END
                """,
                (
                    trade_id,
                    str(trade.get("date") or now.strftime("%Y-%m-%d")),
                    entry_hms,
                    exit_hms,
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
                    float(trade.get("gross_pnl") or 0.0),
                    float(trade.get("brokerage") or 0.0),
                    float(trade.get("stt") or 0.0),
                    float(trade.get("exchange_txn") or 0.0),
                    float(trade.get("sebi") or 0.0),
                    float(trade.get("ipft") or 0.0),
                    float(trade.get("stamp_duty") or 0.0),
                    float(trade.get("gst") or 0.0),
                    float(trade.get("charges") or 0.0),
                    float(trade.get("pnl") or 0.0),
                    str(trade.get("status") or "OPEN"),
                    str(trade.get("exit_reason") or ""),
                ),
            )

    def daily_summary(self, date_str: str | None = None) -> dict[str, Any]:
        target_date = date_str or datetime.now(IST).strftime("%Y-%m-%d")
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT stock, option_label, ist_time, exit_time, strategy,
                       entry_price, qty, gross_pnl, charges, gst, pnl, status, exit_reason
                FROM trades
                WHERE date = ?
                ORDER BY ist_time ASC
                """,
                (target_date,),
            ).fetchall()

        closed = [r for r in rows if r["status"] == "CLOSED"]
        open_rows = [r for r in rows if r["status"] != "CLOSED"]
        winning = sum(1 for r in closed if float(r["pnl"] or 0.0) > 0)
        loss = sum(1 for r in closed if float(r["pnl"] or 0.0) < 0)
        gross_pnl = round(sum(float(r["gross_pnl"] or 0.0) for r in closed), 2)
        total_charges = round(sum(float(r["charges"] or 0.0) for r in closed), 2)
        total_gst = round(sum(float(r["gst"] or 0.0) for r in closed), 2)
        total_pnl = round(sum(float(r["pnl"] or 0.0) for r in closed), 2)
        used_capital = round(
            sum(float(r["entry_price"] or 0.0) * int(r["qty"] or 1) for r in rows),
            2,
        )

        by_strat: dict[str, float] = {}
        for r in closed:
            s = r["strategy"] or "UNKNOWN"
            by_strat[s] = by_strat.get(s, 0.0) + float(r["pnl"] or 0.0)
        best_strategy = max(by_strat.items(), key=lambda x: x[1])[0] if by_strat else "N/A"

        trade_lines: list[str] = []
        for idx, r in enumerate(rows, start=1):
            sym = r["stock"] or ""
            opt = r["option_label"] or ""
            t_in = r["ist_time"] or "--:--:--"
            t_out = r["exit_time"] or "OPEN"
            used = float(r["entry_price"] or 0.0) * int(r["qty"] or 1)
            pnl_val = float(r["pnl"] or 0.0)
            sign = "+" if pnl_val > 0 else ""
            trade_lines.append(f"{idx}.{sym} {opt} {t_in}->{t_out} Used:{used:.2f} {sign}{pnl_val:.2f}")

        return {
            "date": target_date,
            "trades": len(rows),
            "open_count": len(open_rows),
            "closed_count": len(closed),
            "winning": winning,
            "loss": loss,
            "used_capital": used_capital,
            "gross_pnl": gross_pnl,
            "charges": total_charges,
            "gst": total_gst,
            "pnl": total_pnl,
            "best_strategy": best_strategy,
            "trade_lines": trade_lines,
        }
