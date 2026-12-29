import os
from dataclasses import dataclass, field


@dataclass
class KingConfig:
    upstox_access_token: str = field(default_factory=lambda: os.getenv("UPSTOX_ACCESS_TOKEN", ""))
    telegram_bot_token: str = field(default_factory=lambda: os.getenv("TELEGRAM_BOT_TOKEN", ""))
    telegram_chat_id: str = field(default_factory=lambda: os.getenv("TELEGRAM_CHAT_ID", ""))
    expiry_date: str = field(default_factory=lambda: os.getenv("EXPIRY_DATE", "2026-12-31"))

    paper_capital: float = 100_000.0
    max_trades_per_day: int = 10
    db_path: str = "king_bot.db"

    allowed_instrument_type: str = "STOCK_OPTION"
    allowed_option_types: tuple[str, ...] = ("CE", "PE")

    fo_stocks: dict[str, str] = field(
        default_factory=lambda: {
            "ICICIBANK": "NSE_EQ|INE090A01021",
            "RELIANCE": "NSE_EQ|INE002A01018",
            "HDFCBANK": "NSE_EQ|INE040A01034",
            "INFY": "NSE_EQ|INE009A01021",
            "TCS": "NSE_EQ|INE467B01029",
        }
    )
