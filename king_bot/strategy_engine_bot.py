from typing import Any
import pandas as pd


class StrategyEngineBot:
    def __init__(self, min_bars: int = 14):
        self.min_bars = max(5, int(min_bars))

    def evaluate_with_reason(
        self,
        symbol: str,
        df: pd.DataFrame,
        active_strategies: list[str] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        if df is None or df.empty or len(df) < self.min_bars:
            n = 0 if df is None else len(df)
            return None, f"BARS<{self.min_bars}({n})"

        close = pd.to_numeric(df["close"], errors="coerce").dropna() if "close" in df.columns else pd.Series(dtype=float)
        if len(close) < self.min_bars:
            return None, "NO_CLOSE"

        last_close = float(close.iloc[-1])
        prev_close = float(close.iloc[-2])
        ema_fast = float(close.ewm(span=9, adjust=False).mean().iloc[-1])
        ema_slow = float(close.ewm(span=21, adjust=False).mean().iloc[-1])

        if "high" in df.columns and "low" in df.columns:
            high_14 = float(pd.to_numeric(df["high"], errors="coerce").tail(14).max())
            low_14 = float(pd.to_numeric(df["low"], errors="coerce").tail(14).min())
            rng_pct = ((high_14 - low_14) / last_close * 100.0) if last_close > 0 else 0.0
            if rng_pct < 0.25:
                return None, f"FLAT_RANGE({rng_pct:.2f}%)"

        delta = close.diff().dropna()
        gains = delta.clip(lower=0.0).tail(14).mean()
        losses = (-delta.clip(upper=0.0)).tail(14).mean()
        if losses == 0 and gains == 0:
            rsi = 50.0
        elif losses == 0:
            rsi = 100.0
        else:
            rs = gains / losses
            rsi = 100.0 - (100.0 / (1.0 + rs))

        vol_ok = True
        if "volume" in df.columns:
            vols = pd.to_numeric(df["volume"], errors="coerce").fillna(0.0)
            avg_vol = float(vols.tail(20).mean())
            last_vol = float(vols.iloc[-1])
            if avg_vol > 0 and last_vol < avg_vol * 0.45:
                vol_ok = False

        strategies = [str(s).upper() for s in (active_strategies or ["MOMENTUM"])]
        strategy_name = strategies[0] if strategies else "MOMENTUM"

        if last_close > ema_fast and ema_fast >= ema_slow and rsi >= 54.0 and last_close >= prev_close:
            if not vol_ok:
                return None, "VOL_LOW"
            return {"symbol": symbol, "option_type": "CE", "strategy": strategy_name, "rsi": round(rsi, 1)}, "OK"

        if last_close < ema_fast and ema_fast <= ema_slow and rsi <= 46.0 and last_close <= prev_close:
            if not vol_ok:
                return None, "VOL_LOW"
            return {"symbol": symbol, "option_type": "PE", "strategy": strategy_name, "rsi": round(rsi, 1)}, "OK"

        if 46.0 < rsi < 54.0:
            return None, f"RSI_MID({rsi:.0f})"
        if abs(ema_fast - ema_slow) / max(last_close, 1.0) < 0.0008:
            return None, "NO_EMA_CROSS"
        return None, "NO_BIAS"

    def evaluate(
        self,
        symbol: str,
        df: pd.DataFrame,
        active_strategies: list[str] | None = None,
    ) -> dict[str, Any] | None:
        sig, _ = self.evaluate_with_reason(symbol, df, active_strategies=active_strategies)
        return sig
