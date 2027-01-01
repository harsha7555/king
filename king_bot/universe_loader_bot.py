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

MIDCAP_FO_KEYS: dict[str, str] = {
    "PERSISTENT": "NSE_EQ|INE071A01013",
    "COFORGE": "NSE_EQ|INE591G01017",
    "DIXON": "NSE_EQ|INE935N01020",
    "POLYCAB": "NSE_EQ|INE455K01017",
    "INDHOTEL": "NSE_EQ|INE053A01029",
    "TRENT": "NSE_EQ|INE849A01020",
    "LUPIN": "NSE_EQ|INE326A01037",
    "AUROPHARMA": "NSE_EQ|INE406A01037",
    "FEDERALBNK": "NSE_EQ|INE171A01029",
    "CUMMINSIND": "NSE_EQ|INE298A01020",
}

INVALID_KEYS_TO_SKIP = {
    "NSE_EQ|INE237A01028",  # KOTAKBANK
    "NSE_EQ|INE296A01024",  # BAJFINANCE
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

    @staticmethod
    def _parse_midcap_filter() -> set[str] | None:
        raw = (os.getenv("KING_MIDCAP_SYMBOLS", "") or "").strip()
        if not raw:
            return None
        return {s.strip().upper() for s in raw.split(",") if s.strip()}

    def build_universe(
        self,
        base_map: dict[str, str] | None = None,
        extra_symbols: Iterable[str] | None = None,
        mode: str = "NIFTY50",
        max_symbols: int = 32,
    ) -> dict[str, str]:
        merged: dict[str, str] = dict(DEFAULT_NIFTY50_KEYS)
        for src in (base_map or {},):
            for sym, key in src.items():
                s = str(sym or "").strip().upper()
                k = str(key or "").strip()
                if s and k and k not in INVALID_KEYS_TO_SKIP:
                    merged[s] = k

        include_midcaps = os.getenv("KING_INCLUDE_MIDCAPS", "1").strip().lower() in ("1", "true", "yes")
        if include_midcaps:
            allowed_mid = self._parse_midcap_filter()
            for sym, key in MIDCAP_FO_KEYS.items():
                if allowed_mid is not None and sym not in allowed_mid:
                    continue
                if sym not in merged and key not in INVALID_KEYS_TO_SKIP:
                    merged[sym] = key

        for sym, key in self._parse_overrides().items():
            merged[sym] = key

        for sym in extra_symbols or []:
            s = str(sym or "").strip().upper()
            if s and s not in merged and s in DEFAULT_NIFTY50_KEYS:
                merged[s] = DEFAULT_NIFTY50_KEYS[s]

        limit = max(1, int(max_symbols or 32))
        out = dict(list(merged.items())[:limit])
        mid_count = sum(1 for s in out if s in MIDCAP_FO_KEYS)
        print(
            f"[UniverseLoader] Universe loaded | mode={mode} | count={len(out)} "
            f"(core={len(out) - mid_count}, midcap={mid_count}) | "
            f"symbols={list(out.keys())[:10]}...",
            flush=True,
        )
        return out
