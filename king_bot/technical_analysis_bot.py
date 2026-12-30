from typing import Any

import pandas as pd


class TechnicalAnalysisBot:
    """Computes intraday OHLCV indicators and always returns a pandas DataFrame."""

    def compute(self, candles: Any) -> pd.DataFrame:
        if isinstance(candles, pd.DataFrame):
            df = candles.copy()
        elif isinstance(candles, list) and candles:
            rows: list[dict[str, Any]] = []
            for c in candles:
                if isinstance(c, dict):
                    rows.append(
                        {
                            "timestamp": c.get("timestamp") or c.get("time") or "",
                            "open": float(c.get("open") or 0.0),
                            "high": float(c.get("high") or 0.0),
                            "low": float(c.get("low") or 0.0),
                            "close": float(c.get("close") or 0.0),
                            "volume": float(c.get("volume") or 0.0),
                        }
                    )
                elif isinstance(c, (list, tuple)) and len(c) >= 6:
                    rows.append(
                        {
                            "timestamp": c[0],
                            "open": float(c[1] or 0.0),
                            "high": float(c[2] or 0.0),
                            "low": float(c[3] or 0.0),
                            "close": float(c[4] or 0.0),
                            "volume": float(c[5] or 0.0),
                        }
                    )
            df = pd.DataFrame(rows)
        else:
            return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])

        if df.empty:
            return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])

        for col in ("open", "high", "low", "close", "volume"):
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)

        if "close" in df.columns:
            df["ema_9"] = df["close"].ewm(span=9, adjust=False).mean()
            df["ema_21"] = df["close"].ewm(span=21, adjust=False).mean()
            delta = df["close"].diff()
            gain = delta.clip(lower=0.0).rolling(14, min_periods=1).mean()
            loss = (-delta.clip(upper=0.0)).rolling(14, min_periods=1).mean()
            rs = gain / loss.replace(0.0, pd.NA)
            df["rsi_14"] = (100.0 - (100.0 / (1.0 + rs))).fillna(50.0)

            if "volume" in df.columns and "high" in df.columns and "low" in df.columns:
                typical = (df["high"] + df["low"] + df["close"]) / 3.0
                cum_vol = df["volume"].cumsum().replace(0.0, pd.NA)
                df["vwap"] = ((typical * df["volume"]).cumsum() / cum_vol).fillna(df["close"])

        return df
