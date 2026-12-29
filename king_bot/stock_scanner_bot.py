class StockScannerBot:
    def __init__(self, fo_stocks: dict[str, str]):
        self.fo_stocks = fo_stocks

    def build_watchlist(self, market_quotes: dict[str, dict]) -> dict:
        gap_up, gap_down = [], []
        for symbol, q in market_quotes.items():
            if symbol not in self.fo_stocks:
                continue
            pct = q.get("gap_pct", 0.0)
            if pct > 0.5:
                gap_up.append((symbol, pct))
            elif pct < -0.5:
                gap_down.append((symbol, pct))

        gap_up.sort(key=lambda x: x[1], reverse=True)
        gap_down.sort(key=lambda x: x[1])
        sentiment = "Positive" if len(gap_up) >= len(gap_down) else "Negative"
        return {
            "gap_up": [s for s, _ in gap_up],
            "gap_down": [s for s, _ in gap_down],
            "pre_market_sentiment": sentiment,
            "top_watchlist": ([s for s, _ in gap_up] + [s for s, _ in gap_down])[:3]
            or list(self.fo_stocks.keys())[:3],
        }
