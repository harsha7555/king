import pandas as pd


class StrategyEngineBot:
    def evaluate(
        self,
        symbol: str,
        df: pd.DataFrame,
        active_strategies: list[str],
        news_bias: str | None = None,
    ) -> dict | None:
        if df.empty or len(df) < 15:
            return None
        last = df.iloc[-1]

        if "VWAP Momentum" in active_strategies:
            if last["close"] > last["vwap"]:
                return {"symbol": symbol, "option_type": "CE", "strategy": "VWAP Momentum"}
            if last["close"] < last["vwap"]:
                return {"symbol": symbol, "option_type": "PE", "strategy": "VWAP Momentum"}

        if "ORB" in active_strategies:
            orb_high = df["high"].iloc[:15].max()
            orb_low = df["low"].iloc[:15].min()
            if last["close"] > orb_high:
                return {"symbol": symbol, "option_type": "CE", "strategy": "ORB"}
            if last["close"] < orb_low:
                return {"symbol": symbol, "option_type": "PE", "strategy": "ORB"}

        if "Supertrend + EMA" in active_strategies:
            if bool(last["supertrend_up"]) and last["close"] > last["ema20"]:
                return {"symbol": symbol, "option_type": "CE", "strategy": "Supertrend + EMA"}
            if (not bool(last["supertrend_up"])) and last["close"] < last["ema20"]:
                return {"symbol": symbol, "option_type": "PE", "strategy": "Supertrend + EMA"}

        if "News Breakout" in active_strategies and news_bias in ("CE", "PE"):
            return {"symbol": symbol, "option_type": news_bias, "strategy": "News Breakout"}

        return None
