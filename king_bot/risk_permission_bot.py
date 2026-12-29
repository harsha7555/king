from king_bot.ist_timing_controller import SessionMode


class RiskPermissionBot:
    def __init__(self, paper_capital: float = 100_000.0, max_trades_per_day: int = 10):
        self.paper_capital = paper_capital
        self.max_trades_per_day = max_trades_per_day

    def check(self, mode: SessionMode, trades_today: int, instrument_type: str = "STOCK_OPTION") -> dict:
        if instrument_type != "STOCK_OPTION":
            return {"permission": "BLOCKED", "risk": "RED", "reason": "Only stock options allowed"}
        if mode in (
            SessionMode.BEFORE_MARKET_OPEN,
            SessionMode.PRE_MARKET_INTEL,
            SessionMode.PRE_OPEN_ANALYSIS,
        ):
            return {"permission": "WAIT", "risk": "YELLOW", "reason": "Market not open"}
        if mode in (
            SessionMode.CLOSING_RISK,
            SessionMode.EXIT_MANAGEMENT,
            SessionMode.TRADING_SHUTDOWN,
        ):
            return {"permission": "NEW TRADE BLOCKED", "risk": "RED", "reason": "Near closing"}
        if trades_today >= self.max_trades_per_day:
            return {"permission": "NEW TRADE BLOCKED", "risk": "RED", "reason": "Max 10 trades/day reached"}
        if mode == SessionMode.OPENING_VOLATILITY:
            return {
                "permission": "ALLOW REDUCED",
                "risk": "YELLOW",
                "size_factor": 0.5,
                "reason": "Opening volatility protection",
            }
        return {
            "permission": "ALLOW ANALYSIS",
            "risk": "GREEN",
            "size_factor": 1.0,
            "reason": "Trading hours active",
        }
