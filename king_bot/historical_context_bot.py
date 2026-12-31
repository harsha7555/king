from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo
import pandas as pd

IST = ZoneInfo("Asia/Kolkata")


class HistoricalContextBot:
    """Pre-loads multi-window history (1Y/6M/3M/2M/1M + HTF >5m) once per IST day."""

    WINDOWS_DAYS = (365, 180, 90, 60, 30)

    def __init__(self, data_bot: Any):
        self.data_bot = data_bot
        self._cache_date: str | None = None
        self._context_by_symbol: dict[str, dict[str, Any]] = {}

    def get_context(self, symbol: str, inst_key: str, fallback_df: pd.DataFrame | None = None) -> dict[str, Any]:
        today = datetime.now(IST).strftime("%Y-%m-%d")
        if self._cache_date != today:
            self._cache_date = today
            self._context_by_symbol.clear()

        if symbol in self._context_by_symbol:
            return self._context_by_symbol[symbol]

        candles = self._fetch_historical_candles(inst_key)
        df = pd.DataFrame(candles or [])
        if df.empty and fallback_df is not None and not fallback_df.empty:
            df = fallback_df.copy()

        for col in ("open", "high", "low", "close", "volume"):
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        df = df.dropna(subset=[c for c in ("high", "low", "close") if c in df.columns]).reset_index(drop=True)

        levels = self._compute_levels(df)
        trend = self._compute_trend_metrics(df)
        ctx = {
            "symbol": symbol,
            "bars": len(df),
            "levels": levels,
            "trend": trend,
            "seed_df": df.tail(120).copy() if not df.empty else pd.DataFrame(),
        }
        self._context_by_symbol[symbol] = ctx
        return ctx

    def _fetch_historical_candles(self, inst_key: str) -> list[Any]:
        for method_name in ("get_historical_candles", "get_daily_candles", "get_intraday_candles"):
            fn = getattr(self.data_bot, method_name, None)
            if not callable(fn):
                continue
            try:
                res = (
                    fn(inst_key, interval="day", days=365)
                    if method_name == "get_historical_candles"
                    else fn(inst_key)
                )
                if isinstance(res, list) and res:
                    return res
                if isinstance(res, dict) and res.get("candles"):
                    return res["candles"]
            except TypeError:
                try:
                    res = fn(inst_key)
                    if isinstance(res, list) and res:
                        return res
                except Exception:
                    continue
            except Exception:
                continue
        return []

    def _compute_levels(self, df: pd.DataFrame) -> dict[str, float]:
        if df.empty or "high" not in df.columns or "low" not in df.columns:
            return {}
        out: dict[str, float] = {}
        for label, n in (("1M", 22), ("2M", 44), ("3M", 66), ("6M", 132), ("1Y", 250)):
            sub = df.tail(n)
            if not sub.empty:
                out[f"{label}_HIGH"] = float(sub["high"].max())
                out[f"{label}_LOW"] = float(sub["low"].min())
        prev = df.tail(2).head(1)
        if not prev.empty:
            out["PDH"] = float(prev["high"].iloc[0])
            out["PDL"] = float(prev["low"].iloc[0])
        return out

    def _compute_trend_metrics(self, df: pd.DataFrame) -> dict[str, Any]:
        if df.empty or "close" not in df.columns or len(df) < 5:
            return {"regime": "UNKNOWN", "returns": {}}
        closes = df["close"]
        last = float(closes.iloc[-1])
        returns: dict[str, float | None] = {}
        for label, n in (("1M", 21), ("2M", 42), ("3M", 63), ("6M", 126), ("1Y", 248)):
            if len(closes) > n and float(closes.iloc[-n - 1]) > 0:
                base = float(closes.iloc[-n - 1])
                returns[label] = round(((last - base) / base) * 100.0, 2)
            else:
                returns[label] = None

        ema20 = float(closes.tail(20).mean())
        ema50 = float(closes.tail(min(len(closes), 50)).mean())
        if last > ema20 > ema50:
            regime = "UPTREND"
        elif last < ema20 < ema50:
            regime = "DOWNTREND"
        else:
            regime = "RANGE"
        return {"regime": regime, "returns": returns, "last_close": last}
