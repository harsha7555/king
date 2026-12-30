from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


class PaperTradingEngine:
    """Tracks paper positions, exits, and EOD square-off while preserving expiry, OI, and volume."""

    def __init__(self, capital: float = 100000.0):
        self.capital = float(capital)
        self.open_positions: list[dict[str, Any]] = []
        self.closed_trades: list[dict[str, Any]] = []

    def open_paper_trade(
        self,
        symbol: str,
        option_label: str,
        strike_type: str,
        strategy: str,
        risk: str,
        entry_price: float,
        qty: int = 1,
        expiry: str = "",
        oi: int = 0,
        volume: int = 0,
        **extra: Any,
    ) -> dict[str, Any]:
        now = datetime.now(IST)
        trade: dict[str, Any] = {
            "id": f"{symbol}-{int(now.timestamp() * 1000)}",
            "date": now.strftime("%Y-%m-%d"),
            "ist_time": now.strftime("%I:%M:%S %p"),
            "stock": symbol,
            "symbol": symbol,
            "option": option_label,
            "option_label": option_label,
            "strike": strike_type,
            "strike_type": strike_type,
            "strategy": strategy,
            "risk": risk,
            "expiry": expiry,
            "oi": int(oi or 0),
            "volume": int(volume or 0),
            "entry_price": float(entry_price),
            "ltp": float(entry_price),
            "qty": int(qty),
            "pnl": 0.0,
            "status": "OPEN",
        }
        trade.update(extra)
        self.open_positions.append(trade)
        return trade

    def evaluate_exits(self, ltp_by_option: dict[str, float]) -> list[dict[str, Any]]:
        exits: list[dict[str, Any]] = []
        remaining: list[dict[str, Any]] = []

        for pos in self.open_positions:
            opt_label = pos.get("option") or pos.get("option_label") or ""
            ltp = ltp_by_option.get(opt_label)
            if ltp is None or ltp <= 0.0:
                remaining.append(pos)
                continue

            entry = float(pos.get("entry_price") or 0.0)
            qty = int(pos.get("qty") or 1)
            pnl = (ltp - entry) * qty
            pos["ltp"] = ltp
            pos["pnl"] = round(pnl, 2)

            target_hit = entry > 0 and ltp >= entry * 1.25
            sl_hit = entry > 0 and ltp <= entry * 0.85
            if target_hit or sl_hit:
                closed = dict(pos)
                closed["exit_price"] = ltp
                closed["exit_reason"] = "TARGET_HIT" if target_hit else "SL_HIT"
                closed["status"] = "CLOSED"
                exits.append(closed)
                self.closed_trades.append(closed)
            else:
                remaining.append(pos)

        self.open_positions = remaining
        return exits

    def square_off_all(self, ltp_by_option: dict[str, float], reason: str = "EOD_SQUAREOFF") -> list[dict[str, Any]]:
        squared: list[dict[str, Any]] = []
        for pos in self.open_positions:
            opt_label = pos.get("option") or pos.get("option_label") or ""
            entry = float(pos.get("entry_price") or 0.0)
            exit_px = float(ltp_by_option.get(opt_label) or pos.get("ltp") or entry)
            qty = int(pos.get("qty") or 1)
            closed = dict(pos)
            closed["exit_price"] = exit_px
            closed["pnl"] = round((exit_px - entry) * qty, 2)
            closed["exit_reason"] = reason
            closed["status"] = "CLOSED"
            squared.append(closed)
            self.closed_trades.append(closed)

        self.open_positions = []
        return squared
