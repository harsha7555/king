from datetime import datetime
from king_bot.ist_timing_controller import IST


class PaperTradingEngine:
    def __init__(
        self,
        capital: float = 100_000.0,
        stop_loss_pct: float = 0.25,
        target_pct: float = 0.50,
    ):
        self.capital = float(capital)
        self.stop_loss_pct = float(stop_loss_pct)
        self.target_pct = float(target_pct)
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
        entry = float(entry_price)
        quantity = int(qty)
        trade = {
            "ist_time": datetime.now(IST).strftime("%I:%M:%S %p"),
            "stock": symbol,
            "symbol": symbol,
            "option": option_label,
            "option_label": option_label,
            "strike": strike_type,
            "strike_type": strike_type,
            "strategy": strategy,
            "risk": risk,
            "entry_price": entry,
            "exit_price": None,
            "qty": quantity,
            "status": "OPEN",
            "exit_reason": "",
            "pnl": 0.0,
        }
        self.open_positions.append(trade)
        return trade

    def close_paper_trade(
        self,
        trade: dict,
        exit_price: float,
        reason: str = "MANUAL_EXIT",
    ) -> dict:
        if trade not in self.open_positions:
            return trade

        exit_px = float(exit_price)
        entry_px = float(trade.get("entry_price") or 0.0)
        qty = int(trade.get("qty") or 1)
        pnl = round((exit_px - entry_px) * qty, 2)

        trade["exit_price"] = exit_px
        trade["exit_time"] = datetime.now(IST).strftime("%I:%M:%S %p")
        trade["exit_reason"] = reason
        trade["pnl"] = pnl
        trade["status"] = "CLOSED"

        self.open_positions.remove(trade)
        self.closed_trades.append(trade)
        self.capital = round(self.capital + pnl, 2)
        return trade

    def evaluate_exits(self, ltp_by_option: dict[str, float]) -> list[dict]:
        closed_now: list[dict] = []
        for trade in list(self.open_positions):
            option_key = trade.get("option") or trade.get("option_label") or ""
            ltp = ltp_by_option.get(option_key)
            if ltp is None or float(ltp) <= 0.0:
                continue

            entry = float(trade.get("entry_price") or 0.0)
            if entry <= 0.0:
                continue

            ltp_val = float(ltp)
            change_pct = (ltp_val - entry) / entry

            if change_pct <= -self.stop_loss_pct:
                closed_now.append(self.close_paper_trade(trade, ltp_val, reason="STOP_LOSS"))
            elif change_pct >= self.target_pct:
                closed_now.append(self.close_paper_trade(trade, ltp_val, reason="TARGET_HIT"))
        return closed_now

    def square_off_all(
        self,
        ltp_by_option: dict[str, float],
        reason: str = "EOD_SQUAREOFF",
    ) -> list[dict]:
        closed_now: list[dict] = []
        for trade in list(self.open_positions):
            option_key = trade.get("option") or trade.get("option_label") or ""
            ltp = ltp_by_option.get(option_key)
            exit_px = (
                float(ltp)
                if (ltp is not None and float(ltp) > 0.0)
                else float(trade.get("entry_price") or 0.0)
            )
            closed_now.append(self.close_paper_trade(trade, exit_px, reason=reason))
        return closed_now
