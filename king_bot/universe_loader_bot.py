import os
from typing import Iterable

DEFAULT_NIFTY50_KEYS: dict[str, str] = {
    "RELIANCE": "NSE_EQ|INE002A01018",
    "HDFCBANK": "NSE_EQ|INE040A01034",
    "ICICIBANK": "NSE_EQ|INE090A01021",
    "INFY": "NSE_EQ|INE009A01021",
    "TCS": "NSE_EQ|INE467B01029",
    "LT": "NSE_EQ|INE018A01030",
    "SBIN": "NSE_EQ|INE062A01020",
    "AXISBANK": "NSE_EQ|INE238A01034",
    "BHARTIARTL": "NSE_EQ|INE397D01024",
    "ITC": "NSE_EQ|INE154A01025",
    "HINDUNILVR": "NSE_EQ|INE030A01027",
    "MARUTI": "NSE_EQ|INE585B01010",
    "SUNPHARMA": "NSE_EQ|INE044A01036",
    "M&M": "NSE_EQ|INE101A01026",
    "TITAN": "NSE_EQ|INE280A01028",
    "ASIANPAINT": "NSE_EQ|INE021A01026",
    "HCLTECH": "NSE_EQ|INE860A01027",
    "WIPRO": "NSE_EQ|INE075A01022",
}

INVALID_KEYS_TO_SKIP = {
    "NSE_EQ|INE237A01028",  # KOTAKBANK (UDAPI100011 in latest run)
    "NSE_EQ|INE296A01024",  # BAJFINANCE (UDAPI100011 in latest run)
}


class UniverseLoaderBot:
    def __init__(self, access_token: str = ""):
        self.access_token = (access_token or "").strip()

    @staticmethod
    def _parse_overrides() -> dict[str, str]:
        raw = (os.getenv("KING_INSTRUMENT_OVERRIDES", "") or "").strip()
        out: dict[str, str] = {}
        if not raw:
            return out
        for pair in raw.split(","):
            if "=" not in pair:
                continue
            sym, key = pair.split("=", 1)
            s = sym.strip().upper()
            k = key.strip()
            if s and k:
                out[s] = k
        return out

    def build_universe(
        self,
        base_map: dict[str, str] | None = None,
        extra_symbols: Iterable[str] | None = None,
        mode: str = "NIFTY50",
        max_symbols: int = 20,
    ) -> dict[str, str]:
        merged: dict[str, str] = dict(DEFAULT_NIFTY50_KEYS)
        for src in (base_map or {},):
            for sym, key in src.items():
                s = str(sym or "").strip().upper()
                k = str(key or "").strip()
                if s and k and k not in INVALID_KEYS_TO_SKIP:
                    merged[s] = k

        for sym, key in self._parse_overrides().items():
            merged[sym] = key

        for sym in extra_symbols or []:
            s = str(sym or "").strip().upper()
            if s and s not in merged and s in DEFAULT_NIFTY50_KEYS:
                merged[s] = DEFAULT_NIFTY50_KEYS[s]

        limit = max(1, int(max_symbols or 20))
        out = dict(list(merged.items())[:limit])
        print(
            f"[UniverseLoader] Universe loaded | mode={mode} | count={len(out)} | "
            f"symbols={list(out.keys())[:10]}...",
            flush=True,
        )
        return out
