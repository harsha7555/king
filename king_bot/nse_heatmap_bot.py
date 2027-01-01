import time
from typing import Any
import requests


class NSEHeatMapBot:
    """Fetches NSE NIFTY 50 heat map movers with Upstox fallback and TTL cache."""

    NSE_HOME = "https://www.nseindia.com"
    NIFTY50_API = "https://www.nseindia.com/api/equity-stockIndices?index=NIFTY%2050"

    def __init__(self, timeout: int = 10, cache_ttl_seconds: int = 300):
        self.timeout = timeout
        self.cache_ttl_seconds = max(30, int(cache_ttl_seconds))
        self._cached_at = 0.0
        self._cached_data: dict[str, Any] = {"gainers": [], "losers": [], "map": {}}
        self._headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json,text/plain,*/*",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": "https://www.nseindia.com/market-data/live-equity-market",
        }

    def fetch_nse_movers(self, force: bool = False) -> dict[str, Any]:
        now = time.time()
        if not force and (now - self._cached_at) < self.cache_ttl_seconds and self._cached_data.get("map"):
            return self._cached_data

        try:
            sess = requests.Session()
            sess.headers.update(self._headers)
            sess.get(self.NSE_HOME, timeout=self.timeout)
            resp = sess.get(self.NIFTY50_API, timeout=self.timeout)
            if resp.status_code == 404:
                self._cached_at = now
                return self._cached_data
            resp.raise_for_status()
            payload = resp.json() if resp.text.strip().startswith("{") else {}
            rows = (payload or {}).get("data") or []
        except Exception as exc:
            print(f"[HeatMap] NSE fetch failed ({exc}); keeping cache/fallback.", flush=True)
            return self._cached_data

        parsed: list[dict[str, Any]] = []
        for r in rows:
            sym = str(r.get("symbol") or "").strip().upper()
            if not sym or sym == "NIFTY 50":
                continue
            try:
                pct = float(r.get("pChange") or 0.0)
                ltp = float(r.get("lastPrice") or 0.0)
            except (TypeError, ValueError):
                continue
            parsed.append({"symbol": sym, "pChange": pct, "ltp": ltp})

        if parsed:
            parsed.sort(key=lambda x: x["pChange"], reverse=True)
            self._cached_data = {
                "gainers": parsed[:8],
                "losers": list(reversed(parsed[-8:])),
                "map": {item["symbol"]: item["pChange"] for item in parsed},
            }
            self._cached_at = now
        return self._cached_data

    def rank_symbols(
        self,
        fo_stocks: dict[str, str],
        ltp_map: dict[str, Any] | None = None,
        top_n: int = 15,
    ) -> tuple[list[tuple[str, str]], dict[str, float]]:
        nse = self.fetch_nse_movers()
        pct_map = dict(nse.get("map") or {})

        if not pct_map and isinstance(ltp_map, dict):
            for sym, inst_key in fo_stocks.items():
                q = ltp_map.get(inst_key) or {}
                ltp = float(q.get("last_price") or 0.0)
                prev = float(q.get("prev_close") or q.get("cp") or 0.0)
                net_change = q.get("net_change")
                if ltp > 0.0 and prev > 0.0:
                    pct_map[sym] = round(((ltp - prev) / prev) * 100.0, 2)
                elif net_change is not None and ltp > 0.0:
                    base = ltp - float(net_change or 0.0)
                    if base > 0.0:
                        pct_map[sym] = round((float(net_change) / base) * 100.0, 2)

        if not pct_map:
            return list(fo_stocks.items())[:top_n], {}

        ranked_syms = sorted(
            fo_stocks.keys(),
            key=lambda s: abs(pct_map.get(s, 0.0)),
            reverse=True,
        )[:top_n]
        return [(s, fo_stocks[s]) for s in ranked_syms], pct_map

    def bias_aligned(
        self,
        symbol: str,
        option_type: str,
        pct_map: dict[str, float],
        is_event_signal: bool = False,
    ) -> bool:
        if is_event_signal or symbol not in pct_map:
            return True
        pct = float(pct_map.get(symbol) or 0.0)
        if option_type == "CE":
            return pct >= -0.35
        if option_type == "PE":
            return pct <= 0.35
        return True
