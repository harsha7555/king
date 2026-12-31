from typing import Any


class UpstoxChargesBot:
    """Computes Upstox NSE equity/stock option charges, taxes, and 18% GST per trade."""

    def __init__(
        self,
        brokerage_per_order: float = 20.0,
        stt_sell_rate: float = 0.0015,          # 0.15% on sell premium
        exchange_txn_rate: float = 0.0003553,   # 0.03553% NSE options turnover
        sebi_rate: float = 10.0 / 1e7,          # ₹10 per crore
        ipft_rate: float = 0.50 / 1e5,          # ₹0.50 per lakh on options premium
        stamp_buy_rate: float = 0.00003,        # 0.003% buy side
        gst_rate: float = 0.18,                 # 18% GST
    ):
        self.brokerage_per_order = float(brokerage_per_order)
        self.stt_sell_rate = float(stt_sell_rate)
        self.exchange_txn_rate = float(exchange_txn_rate)
        self.sebi_rate = float(sebi_rate)
        self.ipft_rate = float(ipft_rate)
        self.stamp_buy_rate = float(stamp_buy_rate)
        self.gst_rate = float(gst_rate)

    def calculate_round_trip(
        self,
        entry_price: float,
        exit_price: float,
        qty: int = 1,
        orders_count: int = 2,
    ) -> dict[str, float]:
        q = max(1, int(qty or 1))
        buy_val = max(0.0, float(entry_price or 0.0)) * q
        sell_val = max(0.0, float(exit_price or 0.0)) * q
        turnover = buy_val + sell_val

        brokerage = self.brokerage_per_order * max(1, int(orders_count or 2))
        stt = sell_val * self.stt_sell_rate
        exchange_txn = turnover * self.exchange_txn_rate
        sebi = turnover * self.sebi_rate
        ipft = turnover * self.ipft_rate
        stamp_duty = buy_val * self.stamp_buy_rate

        gst_base = brokerage + exchange_txn + sebi + ipft
        gst = gst_base * self.gst_rate

        total_charges = brokerage + stt + exchange_txn + sebi + ipft + stamp_duty + gst
        gross_pnl = sell_val - buy_val
        net_pnl = gross_pnl - total_charges

        return {
            "buy_value": round(buy_val, 2),
            "sell_value": round(sell_val, 2),
            "turnover": round(turnover, 2),
            "brokerage": round(brokerage, 2),
            "stt": round(stt, 2),
            "exchange_txn": round(exchange_txn, 2),
            "sebi": round(sebi, 4),
            "ipft": round(ipft, 4),
            "stamp_duty": round(stamp_duty, 2),
            "gst": round(gst, 2),
            "total_charges": round(total_charges, 2),
            "gross_pnl": round(gross_pnl, 2),
            "net_pnl": round(net_pnl, 2),
        }

    def attach_to_trade(self, trade: dict[str, Any], exit_price: float | None = None) -> dict[str, Any]:
        out = dict(trade or {})
        entry = float(out.get("entry_price") or 0.0)
        exit_px = float(
            exit_price
            if exit_price is not None
            else (out.get("exit_price") or out.get("ltp") or entry)
        )
        qty = int(out.get("qty") or 1)
        breakdown = self.calculate_round_trip(entry, exit_px, qty=qty, orders_count=2)
        out["gross_pnl"] = breakdown["gross_pnl"]
        out["brokerage"] = breakdown["brokerage"]
        out["stt"] = breakdown["stt"]
        out["exchange_txn"] = breakdown["exchange_txn"]
        out["sebi"] = breakdown["sebi"]
        out["ipft"] = breakdown["ipft"]
        out["stamp_duty"] = breakdown["stamp_duty"]
        out["gst"] = breakdown["gst"]
        out["charges"] = breakdown["total_charges"]
        out["pnl"] = breakdown["net_pnl"]
        return out
