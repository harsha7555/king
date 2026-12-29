import numpy as np
import pandas as pd


class TechnicalAnalysisBot:
    def compute(self, df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return df
        out = df.copy()
        tp = (out["high"] + out["low"] + out["close"]) / 3.0
        vol_sum = out["volume"].replace(0, np.nan).cumsum()
        out["vwap"] = (tp * out["volume"]).cumsum() / vol_sum
        out["vwap"] = out["vwap"].fillna(out["close"])
        out["ema20"] = out["close"].ewm(span=20, adjust=False).mean()
        out["atr10"] = (out["high"] - out["low"]).rolling(10).mean()
        hl2 = (out["high"] + out["low"]) / 2.0
        out["supertrend_up"] = out["close"] > (hl2 - 2.0 * out["atr10"].fillna(0))
        return out
