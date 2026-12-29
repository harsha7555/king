from datetime import datetime, time
from enum import Enum
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


class SessionMode(str, Enum):
    BEFORE_MARKET_OPEN = "BEFORE_MARKET_OPEN"
    PRE_MARKET_INTEL = "PRE_MARKET_INTEL"
    PRE_OPEN_ANALYSIS = "PRE_OPEN_ANALYSIS"
    OPENING_VOLATILITY = "OPENING_VOLATILITY"
    PRIME_TRADING = "PRIME_TRADING"
    NORMAL_TRADING = "NORMAL_TRADING"
    EVENT_MONITORING = "EVENT_MONITORING"
    CLOSING_RISK = "CLOSING_RISK"
    EXIT_MANAGEMENT = "EXIT_MANAGEMENT"
    TRADING_SHUTDOWN = "TRADING_SHUTDOWN"


class ISTTimingController:
    def now_ist(self) -> datetime:
        return datetime.now(IST)

    def get_session(self, dt: datetime | None = None) -> SessionMode:
        t = (dt or self.now_ist()).time()
        if t < time(6, 30):
            return SessionMode.BEFORE_MARKET_OPEN
        if time(6, 30) <= t < time(8, 45):
            return SessionMode.PRE_MARKET_INTEL
        if time(8, 45) <= t < time(9, 15):
            return SessionMode.PRE_OPEN_ANALYSIS
        if time(9, 15) <= t < time(9, 45):
            return SessionMode.OPENING_VOLATILITY
        if time(9, 45) <= t < time(11, 30):
            return SessionMode.PRIME_TRADING
        if time(11, 30) <= t < time(13, 30):
            return SessionMode.NORMAL_TRADING
        if time(13, 30) <= t < time(14, 45):
            return SessionMode.EVENT_MONITORING
        if time(14, 45) <= t < time(15, 15):
            return SessionMode.CLOSING_RISK
        if time(15, 15) <= t < time(15, 30):
            return SessionMode.EXIT_MANAGEMENT
        return SessionMode.TRADING_SHUTDOWN

    def active_strategies(self, mode: SessionMode) -> list[str]:
        if mode in (SessionMode.PRIME_TRADING, SessionMode.NORMAL_TRADING):
            return [
                "VWAP Momentum",
                "ORB",
                "Supertrend + EMA",
                "News Breakout",
                "Sudden Event Strategy",
            ]
        if mode == SessionMode.OPENING_VOLATILITY:
            return ["ORB", "VWAP Momentum"]
        if mode == SessionMode.EVENT_MONITORING:
            return ["News Breakout", "Sudden Event Strategy", "VWAP Momentum"]
        return []
