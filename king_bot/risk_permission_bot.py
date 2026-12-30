from datetime import datetime
import os
from typing import Any
from zoneinfo import ZoneInfo

from king_bot.ist_timing_controller import SessionMode

IST = ZoneInfo("Asia/Kolkata")


def _log(msg: str) -> None:
    ts = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
    print(f"[{ts}] [RiskPermissionBot] {msg}", flush=True)


class RiskPermissionBot:
    """Evaluates paper-trading risk permissions with explicit diagnostic reasons."""

    def __init__(self, capital: float = 100000.0, max_trades_per_day: int = 10):
        self.capital = float(capital)
        self.max_trades_per_day = int(max_trades_per_day)

    def check(
        self,
        mode: SessionMode,
        trades_today: int,
        instrument_type: str = "OPTSTK",
        daily_pnl: float = 0.0,
        market_risk_flag: str | None = None,
    ) -> dict[str, Any]:
        reasons: list[str] = []

        if os.getenv("KING_KILL_SWITCH", "0").strip().lower() in ("1", "true", "yes"):
            reasons.append("KILL_SWITCH_ACTIVE")

        max_loss_cap = -abs(self.capital) * float(os.getenv("KING_MAX_DAILY_LOSS_PCT", "0.50"))
        if float(daily_pnl) <= max_loss_cap:
            reasons.append(f"DAILY_LOSS_CAP({daily_pnl:.2f}<={max_loss_cap:.2f})")

        if mode == SessionMode.TRADING_SHUTDOWN:
            reasons.append("SESSION_SHUTDOWN")

        if reasons:
            reason_str = ",".join(reasons)
            _log(f"BLOCKED | mode={mode.name} trades={trades_today}/{self.max_trades_per_day} reasons={reason_str}")
            return {"permission": "BLOCKED", "risk": "RED", "reasons": reasons}

        if trades_today >= self.max_trades_per_day:
            _log(f"NEW TRADE BLOCKED | max_trades={self.max_trades_per_day} reached")
            return {"permission": "NEW TRADE BLOCKED", "risk": "YELLOW", "reasons": ["MAX_TRADES_REACHED"]}

        if market_risk_flag and str(market_risk_flag).upper() == "RED":
            allow_paper_override = os.getenv("KING_ALLOW_PAPER_ON_RED", "1").strip().lower() in ("1", "true", "yes")
            if not allow_paper_override:
                _log(f"BLOCKED | mode={mode.name} market_risk_flag=RED")
                return {"permission": "BLOCKED", "risk": "RED", "reasons": ["MARKET_RISK_RED"]}
            _log(f"ALLOW ANALYSIS (PAPER OVERRIDE) | mode={mode.name} flag=RED inst={instrument_type}")
            return {"permission": "ALLOW ANALYSIS", "risk": "YELLOW", "reasons": ["PAPER_OVERRIDE_RED"]}

        if mode in (SessionMode.PRE_MARKET_INTEL, SessionMode.PRE_OPEN_ANALYSIS):
            return {"permission": "WAIT", "risk": "GREEN", "reasons": ["PRE_MARKET_WAIT"]}

        return {"permission": "ALLOW ANALYSIS", "risk": "GREEN", "reasons": []}
