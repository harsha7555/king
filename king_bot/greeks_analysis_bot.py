class GreeksAnalysisBot:
    def evaluate(self, option_row: dict) -> dict:
        g = option_row.get("greeks", {})
        return {
            "delta": float(g.get("delta", 0.0) or 0.0),
            "theta": float(g.get("theta", 0.0) or 0.0),
            "gamma": float(g.get("gamma", 0.0) or 0.0),
            "vega": float(g.get("vega", 0.0) or 0.0),
            "iv": float(g.get("iv", 0.0) or 0.0),
        }
