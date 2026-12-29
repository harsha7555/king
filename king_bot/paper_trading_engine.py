from datetime import datetime
from king_bot.ist_timing_controller import IST


class PaperTradingEngine:
    def __init__(self, capital: float = 100_000.0):
        self.capital = capital
        self.open_positions: list[dict] = []
        self.closed_trades: list[dict] = []

    def open_paper_trade(
        self,
        symbol: str,
        option_label: str,
        strike_type: str,
        strategy: str,
        risk: str,
        entry_price: float,
        qty: int,
    ) -> dict:
        trade = {
            "ist_time": datetime.now(IST).strftime("%I:%M:%S %p"),
            "stock": symbol,
            "option": option_label,
            "strike": strike_type,
            "strategy": strategy,
            "risk": risk,
            "entry_price": entry_price,
            "qty": qty,
            "status": "OPEN",
            "pnl": 0.0,
        }
        self.open_positions.append(trade)
        return trade
