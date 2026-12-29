import sqlite3


class DatabaseAnalyticsBot:
    def __init__(self, db_path: str = "king_bot.db"):
        self.conn = sqlite3.connect(db_path)
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS paper_trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ist_time TEXT,
                stock TEXT,
                option_label TEXT,
                strike_type TEXT,
                strategy TEXT,
                risk TEXT,
                status TEXT,
                pnl REAL
            )
            """
        )
        self.conn.commit()

    def record_trade(self, trade: dict) -> None:
        self.conn.execute(
            """
            INSERT INTO paper_trades (ist_time, stock, option_label, strike_type, strategy, risk, status, pnl)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                trade["ist_time"],
                trade["stock"],
                trade["option"],
                trade["strike"],
                trade["strategy"],
                trade["risk"],
                trade["status"],
                trade.get("pnl", 0.0),
            ),
        )
        self.conn.commit()

    def daily_summary(self) -> dict:
        rows = self.conn.execute("SELECT strategy, pnl FROM paper_trades").fetchall()
        trades = len(rows)
        winning = sum(1 for _, p in rows if p > 0)
        loss = sum(1 for _, p in rows if p < 0)
        total_pnl = sum(p for _, p in rows)
        by_strat: dict[str, float] = {}
        for strat, p in rows:
            by_strat[strat] = by_strat.get(strat, 0.0) + p
        best_strategy = max(by_strat, key=by_strat.get) if by_strat else "None"
        return {
            "trades": trades,
            "winning": winning,
            "loss": loss,
            "pnl": total_pnl,
            "best_strategy": best_strategy,
        }
