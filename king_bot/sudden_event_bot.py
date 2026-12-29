import pandas as pd


class SuddenEventBot:
    def detect(self, symbol: str, df: pd.DataFrame, news_headlines: list[str]) -> dict | None:
        if not df.empty and len(df) >= 2:
            prev_c = df["close"].iloc[-2]
            curr_c = df["close"].iloc[-1]
            move_pct = ((curr_c - prev_c) / prev_c) * 100.0 if prev_c else 0.0
            if move_pct <= -1.5:
                return {"symbol": symbol, "option_type": "PE", "strategy": "Sudden Event Strategy"}
            if move_pct >= 1.5:
                return {"symbol": symbol, "option_type": "CE", "strategy": "Sudden Event Strategy"}

        joined = " ".join(news_headlines).lower()
        if any(w in joined for w in ("crash", "fall", "drop", "penalty", "fraud")):
            return {"symbol": symbol, "option_type": "PE", "strategy": "Sudden Event Strategy"}
        if any(w in joined for w in ("surge", "approval", "contract win", "record profit")):
            return {"symbol": symbol, "option_type": "CE", "strategy": "Sudden Event Strategy"}
        return None
