import os
from dataclasses import dataclass, field


DEFAULT_FO_STOCKS: dict[str, str] = {
    "RELIANCE": "NSE_EQ|INE002A01018",
    "HDFCBANK": "NSE_EQ|INE040A01034",
    "ICICIBANK": "NSE_EQ|INE090A01021",
    "INFY": "NSE_EQ|INE009A01021",
    "TCS": "NSE_EQ|INE467B01029",
    "M&M": "NSE_EQ|INE101A01026",
    "HINDUNILVR": "NSE_EQ|INE030A01027",
    "BAJFINANCE": "NSE_EQ|INE296A01024",
    "MARUTI": "NSE_EQ|INE585B01010",
    "SUNPHARMA": "NSE_EQ|INE044A01036",
    "SBIN": "NSE_EQ|INE062A01020",
    "BHARTIARTL": "NSE_EQ|INE397D01024",
    "LT": "NSE_EQ|INE018A01030",
    "ITC": "NSE_EQ|INE154A01025",
}

DEFAULT_NIFTY50_SYMBOLS: list[str] = list(DEFAULT_FO_STOCKS.keys())


@dataclass
class KingConfig:
    upstox_access_token: str = field(default_factory=lambda: (os.getenv("UPSTOX_ACCESS_TOKEN", "") or "").strip())
    telegram_bot_token: str = field(default_factory=lambda: (os.getenv("TELEGRAM_BOT_TOKEN", "") or "").strip())
    telegram_chat_id: str = field(default_factory=lambda: (os.getenv("TELEGRAM_CHAT_ID", "") or "").strip())
    telegram_group_id: str = field(default_factory=lambda: (os.getenv("TELEGRAM_GROUP_ID", "") or "").strip())

    paper_capital: float = field(default_factory=lambda: float(os.getenv("KING_CAPITAL", "100000.0")))
    max_trades_per_day: int = field(default_factory=lambda: int(os.getenv("KING_MAX_TRADES", "10")))
    allowed_instrument_type: str = field(default_factory=lambda: os.getenv("KING_INSTRUMENT_TYPE", "OPTSTK"))
    allowed_option_types: tuple[str, ...] = ("CE", "PE")

    min_ltp: float = field(default_factory=lambda: float(os.getenv("KING_MIN_LTP", "0.50")))
    min_volume: int = field(default_factory=lambda: int(os.getenv("KING_MIN_VOLUME", "500")))
    min_oi: int = field(default_factory=lambda: int(os.getenv("KING_MIN_OI", "10000")))

    universe_mode: str = field(default_factory=lambda: os.getenv("KING_UNIVERSE_MODE", "NIFTY50"))
    max_scan_symbols: int = field(default_factory=lambda: int(os.getenv("KING_MAX_SCAN_SYMBOLS", "25")))
    expiry_date: str = field(default_factory=lambda: (os.getenv("KING_EXPIRY_DATE", "") or "").strip())
    db_path: str = field(
        default_factory=lambda: (os.getenv("KING_DB_PATH", "data/king_bot.db") or "data/king_bot.db").strip()
    )

    fo_stocks: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_FO_STOCKS))
    nifty50_symbols: list[str] = field(default_factory=lambda: list(DEFAULT_NIFTY50_SYMBOLS))
