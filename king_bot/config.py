import os
from dataclasses import dataclass, field


@dataclass
class KingConfig:
    upstox_access_token: str = field(
        default_factory=lambda: (os.getenv("UPSTOX_ACCESS_TOKEN") or "").strip()
    )
    telegram_bot_token: str = field(
        default_factory=lambda: (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
    )
    telegram_chat_id: str = field(
        default_factory=lambda: (os.getenv("TELEGRAM_CHAT_ID") or "").strip()
    )
    expiry_date: str = field(
        default_factory=lambda: (os.getenv("EXPIRY_DATE") or "current_month").strip()
    )
    db_path: str = field(
        default_factory=lambda: (os.getenv("KING_DB_PATH") or "king_bot.db").strip()
    )
    paper_capital: float = field(
        default_factory=lambda: float(os.getenv("KING_PAPER_CAPITAL", "100000"))
    )
    max_trades_per_day: int = field(
        default_factory=lambda: int(os.getenv("KING_MAX_TRADES_PER_DAY", "10"))
    )
    allowed_instrument_type: str = field(
        default_factory=lambda: (os.getenv("KING_ALLOWED_INSTRUMENT", "OPTSTK")).strip()
    )
    allowed_option_types: tuple[str, ...] = ("CE", "PE")
    min_ltp: float = field(
        default_factory=lambda: float(os.getenv("KING_MIN_LTP", "0.05"))
    )
    min_volume: int = field(
        default_factory=lambda: int(os.getenv("KING_MIN_VOLUME", "0"))
    )
    min_oi: int = field(
        default_factory=lambda: int(os.getenv("KING_MIN_OI", "0"))
    )
    fo_stocks: dict[str, str] = field(
        default_factory=lambda: {
            "ICICIBANK": "NSE_EQ|INE090A01021",
            "RELIANCE": "NSE_EQ|INE002A01018",
            "HDFCBANK": "NSE_EQ|INE040A01034",
            "INFY": "NSE_EQ|INE009A01021",
            "TCS": "NSE_EQ|INE467B01029",
        }
    )
