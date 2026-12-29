class OptionChainBot:
    def parse_chain(self, raw_chain: list[dict], option_type: str) -> list[dict]:
        rows = []
        side_key = "call_options" if option_type == "CE" else "put_options"
        for entry in raw_chain:
            strike = entry.get("strike_price")
            opt = entry.get(side_key, {})
            if not opt:
                continue
            md = opt.get("market_data", {})
            greeks = opt.get("option_greeks", {})
            rows.append({
                "strike": strike,
                "option_type": option_type,
                "instrument_key": opt.get("instrument_key", ""),
                "ltp": md.get("ltp", 0.0),
                "oi": md.get("oi", 0),
                "greeks": greeks,
            })
        return rows
