from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


class PaperTradingEngine:
    def __init__(self, capital: float, charges_bot: Any = None, sl_pct: float = 0.15, tp_pct: float = 0.25):
        self.capital = float(capital)
        self.charges_bot = charges_bot
        self.sl_pct = float(sl_pct)
        self.tp_pct = float(tp_pct)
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
    ) -> dict[str, Any]:
        now = datetime.now(IST)
        hms = now.strftime("%H:%M:%S")
        safe_qty = max(1, int(qty or 1))
        safe_entry = float(entry_price or 0.0)
        trade = {
            "id": f"{symbol}-{option_label}-{now.strftime('%Y%m%d%H%M%S%f')}",
            "date": now.strftime("%Y-%m-%d"),
            "ist_time": hms,
            "entry_time": hms,
            "exit_time": "",
            "stock": symbol,
            "symbol": symbol,
            "option": option_label,
            "option_label": option_label,
            "strike_type": strike_type,
            "strategy": strategy,
            "risk": risk,
            "expiry": expiry,
            "oi": int(oi or 0),
            "volume": int(volume or 0),
            "entry_price": safe_entry,
            "exit_price": 0.0,
            "qty": safe_qty,
            "used_capital": round(safe_entry * safe_qty, 2),
            "sl_price": round(safe_entry * (1.0 - self.sl_pct), 2),
            "tp_price": round(safe_entry * (1.0 + self.tp_pct), 2),
            "gross_pnl": 0.0,
            "charges": 0.0,
            "gst": 0.0,
            "pnl": 0.0,
            "status": "OPEN",
            "exit_reason": "",
        }
        self.open_positions.append(trade)
        return trade

    def _close_position(self, pos: dict[str, Any], exit_price: float, reason: str) -> dict[str, Any]:
        now = datetime.now(IST)
        entry = float(pos.get("entry_price") or 0.0)
        qty = max(1, int(pos.get("qty") or 1))
        exit_px = float(exit_price if (exit_price or 0.0) > 0.0 else entry)
        gross_pnl = round((exit_px - entry) * qty, 2)

        if self.charges_bot and hasattr(self.charges_bot, "calculate"):
            calc = self.charges_bot.calculate(entry, exit_px, qty) or {}
            charges = round(float(calc.get("total_charges") or 0.0), 2)
            gst = round(float(calc.get("gst") or 0.0), 2)
        else:
            charges = round(min(47.58, abs(gross_pnl) * 0.15), 2)
            gst = round(charges * 0.18, 2)

        net_pnl = round(gross_pnl - charges, 2)
        closed = dict(pos)
        closed.update(
            {
                "exit_time": now.strftime("%H:%M:%S"),
                "exit_price": exit_px,
                "gross_pnl": gross_pnl,
                "charges": charges,
                "gst": gst,
                "pnl": net_pnl,
                "status": "CLOSED",
                "exit_reason": reason,
            }
        )
        self.closed_trades.append(closed)
        return closed

    def evaluate_exits(self, ltp_by_option: dict[str, float]) -> list[dict[str, Any]]:
        remaining: list[dict[str, Any]] = []
        closed_now: list[dict[str, Any]] = []
        for pos in self.open_positions:
            opt = pos.get("option") or pos.get("option_label") or ""
            ltp = float((ltp_by_option or {}).get(opt) or 0.0)
            if ltp <= 0.0:
                remaining.append(pos)
                continue
            sl = float(pos.get("sl_price") or 0.0)
            tp = float(pos.get("tp_price") or 0.0)
            if tp > 0.0 and ltp >= tp:
                closed_now.append(self._close_position(pos, ltp, "TARGET_HIT"))
            elif sl > 0.0 and ltp <= sl:
                closed_now.append(self._close_position(pos, ltp, "SL_HIT"))
            else:
                remaining.append(pos)
        self.open_positions = remaining
        return closed_now

    def square_off_all(self, ltp_by_option: dict[str, float], reason: str = "EOD_SQUAREOFF") -> list[dict[str, Any]]:
        closed_now: list[dict[str, Any]] = []
        for pos in self.open_positions:
            opt = pos.get("option") or pos.get("option_label") or ""
            ltp = float((ltp_by_option or {}).get(opt) or pos.get("entry_price") or 0.0)
            closed_now.append(self._close_position(pos, ltp, reason))
        self.open_positions = []
        return closed_now
