import time
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

IST = ZoneInfo("Asia/Kolkata")
SEARCH_URL = "https://api.upstox.com/v2/instruments/search"


def _log(msg: str) -> None:
    ts = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
    print(f"[{ts}] [UniverseLoader] {msg}", flush=True)


class UniverseLoaderBot:
    """Resolves NSE equity instrument_keys dynamically via Upstox Instrument Search API."""

    def __init__(self, access_token: str, cache_ttl: int = 86400):
        self.access_token = (access_token or "").strip()
        self.cache_ttl = max(300, int(cache_ttl))
        self._cache: dict[str, tuple[float, dict[str, str]]] = {}

    def _headers(self) -> dict[str, str]:
        return {
            "Accept": "application/json",
            "Authorization": f"Bearer {self.access_token}",
        }

    def resolve_symbol_key(self, symbol: str) -> str | None:
        if not self.access_token or not symbol:
            return None
        try:
            resp = requests.get(
                SEARCH_URL,
                params={
                    "query": symbol,
                    "exchanges": "NSE",
                    "segments": "EQ",
                    "records": 5,
                },
                headers=self._headers(),
                timeout=12,
            )
            if resp.status_code != 200:
                return None
            items = (resp.json() or {}).get("data") or []
            for item in items:
                if not isinstance(item, dict):
                    continue
                tsym = str(item.get("trading_symbol") or "").upper().strip()
                if tsym == symbol.upper().strip():
                    return str(item.get("instrument_key") or "").strip() or None
            if items and isinstance(items[0], dict):
                return str(items[0].get("instrument_key") or "").strip() or None
        except Exception:
            return None
        return None

    def build_universe(
        self,
        base_map: dict[str, str],
        extra_symbols: tuple[str, ...],
        mode: str = "NIFTY50",
        max_symbols: int = 25,
    ) -> dict[str, str]:
        norm_mode = (mode or "CORE5").strip().upper()
        cache_key = f"{norm_mode}:{max_symbols}"
        now_ts = time.time()
        cached = self._cache.get(cache_key)
        if cached and (now_ts - cached[0]) < self.cache_ttl:
            return cached[1]

        out: dict[str, str] = dict(base_map or {})
        if norm_mode == "CORE5" or not self.access_token:
            self._cache[cache_key] = (now_ts, out)
            return out

        for sym in extra_symbols:
            if len(out) >= max(1, int(max_symbols)):
                break
            if sym in out:
                continue
            key = self.resolve_symbol_key(sym)
            if key:
                out[sym] = key

        _log(f"Universe loaded | mode={norm_mode} | count={len(out)} | symbols={list(out.keys())[:10]}...")
        self._cache[cache_key] = (now_ts, out)
        return out
