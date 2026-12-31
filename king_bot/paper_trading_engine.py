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
        entry_hms = now.strftime("%H:%M:%S")
        trade: dict[str, Any] = {
            "id": f"{symbol}-{int(now.timestamp() * 1000)}",
            "date": now.strftime("%Y-%m-%d"),
            "ist_time": entry_hms,
            "entry_time": entry_hms,
            "exit_time": "",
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
            "gross_pnl": 0.0,
            "charges": 0.0,
            "gst": 0.0,
            "pnl": 0.0,
            "status": "OPEN",
        }
        trade.update(extra)
        self.open_positions.append(trade)
        return trade

    def _finalize_close(self, pos: dict[str, Any], exit_px: float, reason: str) -> dict[str, Any]:
        now = datetime.now(IST)
        closed = dict(pos)
        closed["exit_price"] = float(exit_px)
        closed["exit_time"] = now.strftime("%H:%M:%S")
        closed["exit_reason"] = reason
        closed["status"] = "CLOSED"
        return self.charges_bot.attach_to_trade(closed, exit_price=exit_px)
