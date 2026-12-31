from typing import Any

import pandas as pd


class StrategyEngineBot:
    """Evaluates bidirectional CE/PE strategies across intraday OHLCV + indicator DataFrames."""

    def _is_bullish_engulfing(self, prev: pd.Series, curr: pd.Series) -> bool:
        return (
            float(prev["close"]) < float(prev["open"])
            and float(curr["close"]) > float(curr["open"])
            and float(curr["open"]) <= float(prev["close"])
            and float(curr["close"]) >= float(prev["open"])
        )

    def _is_bearish_engulfing(self, prev: pd.Series, curr: pd.Series) -> bool:
        return (
            float(prev["close"]) > float(prev["open"])
            and float(curr["close"]) < float(curr["open"])
            and float(curr["open"]) >= float(prev["close"])
            and float(curr["close"]) <= float(prev["open"])
        )

    def evaluate(
        self,
        symbol: str,
        df: pd.DataFrame,
        active_strategies: list[str] | set[str] | None = None,
    ) -> dict[str, Any] | None:
        if df is None or df.empty or len(df) < 22:
            return None

        enabled = {str(s).upper().strip() for s in (active_strategies or [])}
        run_all = not enabled

        curr = df.iloc[-1]
        prev = df.iloc[-2]
        close = float(curr["close"])
        vwap = float(curr.get("vwap", close))
        ema9 = float(curr.get("ema_9", close))
        ema21 = float(curr.get("ema_21", close))
        prev_ema9 = float(prev.get("ema_9", close))
        prev_ema21 = float(prev.get("ema_21", close))
        rsi = float(curr.get("rsi_14", 50.0))
        vol = float(curr.get("volume", 0.0))
        avg_vol_20 = float(df["volume"].tail(20).mean()) if "volume" in df.columns else 0.0
        vol_surge = avg_vol_20 > 0 and vol >= (1.5 * avg_vol_20)

        # 1. RSI + Engulfing with 1.5x Volume Confirmation
        if run_all or "RSI_ENGULFING" in enabled:
            if self._is_bullish_engulfing(prev, curr) and vol_surge and rsi < 62:
                return {
                    "symbol": symbol,
                    "strategy": "RSI_ENGULFING",
                    "option_type": "CE",
                    "confidence": 0.85,
                    "reason": f"Bullish engulfing + {vol/avg_vol_20:.1f}x vol + RSI={rsi:.1f}",
                }
            if self._is_bearish_engulfing(prev, curr) and vol_surge and rsi > 38:
                return {
                    "symbol": symbol,
                    "strategy": "RSI_ENGULFING",
                    "option_type": "PE",
                    "confidence": 0.85,
                    "reason": f"Bearish engulfing + {vol/avg_vol_20:.1f}x vol + RSI={rsi:.1f}",
                }

        # 2. EMA 9/21 Trend Crossover
        if run_all or "EMA_CROSS" in enabled:
            if prev_ema9 <= prev_ema21 and ema9 > ema21 and close > vwap:
                return {
                    "symbol": symbol,
                    "strategy": "EMA_CROSS",
                    "option_type": "CE",
                    "confidence": 0.78,
                    "reason": f"EMA9 crossed above EMA21 above VWAP (RSI={rsi:.1f})",
                }
            if prev_ema9 >= prev_ema21 and ema9 < ema21 and close < vwap:
                return {
                    "symbol": symbol,
                    "strategy": "EMA_CROSS",
                    "option_type": "PE",
                    "confidence": 0.78,
                    "reason": f"EMA9 crossed below EMA21 below VWAP (RSI={rsi:.1f})",
                }

        # 3. Opening Range Breakout (first 15 candles high/low)
        if run_all or "ORB" in enabled:
            orb_high = float(df["high"].iloc[:15].max())
            orb_low = float(df["low"].iloc[:15].min())
            if float(prev["close"]) <= orb_high and close > orb_high and vol_surge:
                return {
                    "symbol": symbol,
                    "strategy": "ORB",
                    "option_type": "CE",
                    "confidence": 0.80,
                    "reason": f"Breakout above ORB high {orb_high:.2f} with vol surge",
                }
            if float(prev["close"]) >= orb_low and close < orb_low and vol_surge:
                return {
                    "symbol": symbol,
                    "strategy": "ORB",
                    "option_type": "PE",
                    "confidence": 0.80,
                    "reason": f"Breakdown below ORB low {orb_low:.2f} with vol surge",
                }

        # 4. VWAP Momentum (fallback trend-continuation setup)
        if run_all or "VWAP_MOMENTUM" in enabled:
            if close > vwap and ema9 > ema21 and 52 <= rsi <= 72:
                return {
                    "symbol": symbol,
                    "strategy": "VWAP Momentum",
                    "option_type": "CE",
                    "confidence": 0.70,
                    "reason": f"Price>VWAP, EMA9>EMA21, RSI={rsi:.1f}",
                }
            if close < vwap and ema9 < ema21 and 28 <= rsi <= 48:
                return {
                    "symbol": symbol,
                    "strategy": "VWAP Momentum",
                    "option_type": "PE",
                    "confidence": 0.70,
                    "reason": f"Price<VWAP, EMA9<EMA21, RSI={rsi:.1f}",
                }

        return None
