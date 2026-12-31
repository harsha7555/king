from typing import Any


class PositionSizingBot:
    """Computes lot-aware capital allocation, exposure caps, and fee/GST clearance."""

    def __init__(
        self,
        total_capital: float,
        max_allocation_pct: float = 0.35,
        min_target_to_fee_ratio: float = 2.0,
    ):
        self.total_capital = float(total_capital)
        self.max_allocation_pct = float(max_allocation_pct)
        self.min_target_to_fee_ratio = float(min_target_to_fee_ratio)

    def size_trade(
        self,
        entry_price: float,
        lot_size: int,
        open_positions: list[dict[str, Any]],
        charges_bot: Any,
        expected_target_points: float = 0.0,
    ) -> dict[str, Any]:
        qty = max(1, int(lot_size or 1))
        unit_price = max(0.0, float(entry_price or 0.0))
        if unit_price <= 0.0:
            return {
                "allowed": False,
                "reason": "INVALID_ENTRY_PRICE",
                "qty": 0,
                "used_capital": 0.0,
                "capital_left": self.total_capital,
            }

        used_open = sum(
            float(p.get("entry_price") or 0.0) * int(p.get("qty") or 1) for p in (open_positions or [])
        )
        capital_left = max(0.0, self.total_capital - used_open)
        max_for_trade = capital_left * self.max_allocation_pct

        trade_cost = unit_price * qty
        if trade_cost > max_for_trade and unit_price <= max_for_trade:
            qty = max(1, int(max_for_trade // unit_price))
            trade_cost = unit_price * qty

        if trade_cost <= 0.0 or trade_cost > capital_left:
            return {
                "allowed": False,
                "reason": "INSUFFICIENT_CAPITAL_CAP",
                "qty": 0,
                "used_capital": 0.0,
                "capital_left": round(capital_left, 2),
            }

        est_exit_price = unit_price + max(expected_target_points, unit_price * 0.15)
        if charges_bot and hasattr(charges_bot, "calculate"):
            est_charges = charges_bot.calculate(unit_price, est_exit_price, qty)
            total_fee = float((est_charges or {}).get("total_charges") or 0.0)
        else:
            total_fee = 47.58
        gross_target = max(0.0, (est_exit_price - unit_price) * qty)

        if total_fee > 0 and gross_target < total_fee * self.min_target_to_fee_ratio:
            return {
                "allowed": False,
                "reason": f"FEE_DRAG_BLOCK(fee={total_fee:.2f})",
                "qty": qty,
                "used_capital": round(trade_cost, 2),
                "capital_left": round(capital_left - trade_cost, 2),
            }

        return {
            "allowed": True,
            "reason": "SIZED_OK",
            "qty": qty,
            "used_capital": round(trade_cost, 2),
            "capital_left": round(capital_left - trade_cost, 2),
            "est_charges": round(total_fee, 2),
        }
