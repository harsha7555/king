import time
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import requests

IST = ZoneInfo("Asia/Kolkata")
BASE_URL = "https://api.upstox.com/v2"
RELATIVE_EXPIRIES = (
    "current_month",
    "next_month",
    "far_month",
    "current_week",
    "next_week",
)


def _log(msg: str) -> None:
    ts = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
    print(f"[{ts}] [UpstoxDataBot] {msg}", flush=True)


class UpstoxMarketDataBot:
    """Upstox v2 market client with YYYY-MM-DD + relative expiry keywords, OI, and fallback."""

    def __init__(self, access_token: str, expiry_cache_ttl: int = 1800):
        self.access_token = (access_token or "").strip()
        self.expiry_cache_ttl = max(60, int(expiry_cache_ttl))
        self._expiry_cache: dict[str, tuple[float, list[str]]] = {}
        self._resolved_expiry_cache: dict[tuple[str, str], tuple[float, str]] = {}

    def _headers(self) -> dict[str, str]:
        return {
            "Accept": "application/json",
            "Authorization": f"Bearer {self.access_token}",
        }

    def get_available_expiries(self, instrument_key: str) -> list[str]:
        if not self.access_token or not instrument_key:
            return []
        now_ts = time.time()
        cached = self._expiry_cache.get(instrument_key)
        if cached and (now_ts - cached[0]) < self.expiry_cache_ttl:
            return cached[1]
        try:
            resp = requests.get(
                f"{BASE_URL}/option/contract",
                params={"instrument_key": instrument_key},
                headers=self._headers(),
                timeout=15,
            )
            if resp.status_code != 200:
                _log(f"option/contract HTTP {resp.status_code} for {instrument_key}: {resp.text[:220]}")
                return []
            contracts = (resp.json() or {}).get("data") or []
            if not isinstance(contracts, list):
                return []
            expiries = sorted(
                {
                    str(c.get("expiry") or c.get("expiry_date") or "").strip()
                    for c in contracts
                    if isinstance(c, dict) and (c.get("expiry") or c.get("expiry_date"))
                }
            )
            self._expiry_cache[instrument_key] = (now_ts, expiries)
            return expiries
        except Exception as exc:
            _log(f"option/contract error for {instrument_key}: {exc}")
            return []

    def _fetch_chain_raw(self, instrument_key: str, expiry_date: str) -> list[dict[str, Any]]:
        resp = requests.get(
            f"{BASE_URL}/option/chain",
            params={"instrument_key": instrument_key, "expiry_date": expiry_date},
            headers=self._headers(),
            timeout=15,
        )
        if resp.status_code != 200:
            _log(f"option/chain HTTP {resp.status_code} for {instrument_key} exp={expiry_date}: {resp.text[:220]}")
            return []
        data = (resp.json() or {}).get("data")
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            nested = data.get("data") or data.get("option_chain") or data.get("records") or []
            return nested if isinstance(nested, list) else []
        return []

    def resolve_expiry(self, instrument_key: str, preferred_expiry: str) -> str:
        now_ts = time.time()
        cache_key = (instrument_key, preferred_expiry)
        cached = self._resolved_expiry_cache.get(cache_key)
        if cached and (now_ts - cached[0]) < self.expiry_cache_ttl:
            return cached[1]

        pref = (preferred_expiry or "current_month").strip()
        if pref in RELATIVE_EXPIRIES:
            self._resolved_expiry_cache[cache_key] = (now_ts, pref)
            return pref

        expiries = self.get_available_expiries(instrument_key)
        today_ist = datetime.now(IST).strftime("%Y-%m-%d")
        if expiries and pref in expiries:
            self._resolved_expiry_cache[cache_key] = (now_ts, pref)
            return pref

        active = [e for e in expiries if e >= today_ist] or expiries
        chosen = active[0] if active else "current_month"
        if chosen != pref:
            _log(f"Expiry fallback {instrument_key}: {pref} -> {chosen}")
        self._resolved_expiry_cache[cache_key] = (now_ts, chosen)
        return chosen

    def get_option_chain(self, instrument_key: str, expiry_date: str) -> list[dict[str, Any]]:
        if not self.access_token or not instrument_key:
            return []
        try:
            rows = self._fetch_chain_raw(instrument_key, expiry_date)
            if rows:
                return rows

            expiries = self.get_available_expiries(instrument_key)
            today_ist = datetime.now(IST).strftime("%Y-%m-%d")
            candidates: list[str] = [e for e in expiries if e >= today_ist and e != expiry_date]
            for kw in ("current_month", "next_month"):
                if kw != expiry_date and kw not in candidates:
                    candidates.append(kw)

            _log(f"Empty chain {instrument_key} exp={expiry_date}; trying fallbacks={candidates[:4]}")
            for fb in candidates[:4]:
                fb_rows = self._fetch_chain_raw(instrument_key, fb)
                if fb_rows:
                    _log(f"Recovered chain {instrument_key} using exp={fb} ({len(fb_rows)} rows)")
                    self._resolved_expiry_cache[(instrument_key, expiry_date)] = (time.time(), fb)
                    return fb_rows
            return []
        except Exception as exc:
            _log(f"option/chain error {instrument_key} exp={expiry_date}: {exc}")
            return []

    def get_ltp_quotes(self, instrument_keys: list[str]) -> dict[str, dict[str, Any]]:
        if not self.access_token or not instrument_keys:
            return {}
        try:
            resp = requests.get(
                f"{BASE_URL}/market-quote/ltp",
                params={"instrument_key": ",".join(instrument_keys)},
                headers=self._headers(),
                timeout=15,
            )
            if resp.status_code != 200:
                _log(f"market-quote/ltp HTTP {resp.status_code}: {resp.text[:220]}")
                return {}
            data = (resp.json() or {}).get("data") or {}
            return data if isinstance(data, dict) else {}
        except Exception as exc:
            _log(f"market-quote/ltp error: {exc}")
            return {}

    def get_intraday_candles(self, instrument_key: str, interval: str = "1minute") -> list[list[Any]]:
        if not self.access_token or not instrument_key:
            return []
        try:
            resp = requests.get(
                f"{BASE_URL}/historical-candle/intraday/{instrument_key}/{interval}",
                headers=self._headers(),
                timeout=15,
            )
            if resp.status_code != 200:
                _log(f"intraday candle HTTP {resp.status_code} for {instrument_key}: {resp.text[:220]}")
                return []
            candles = ((resp.json() or {}).get("data") or {}).get("candles") or []
            return candles if isinstance(candles, list) else []
        except Exception as exc:
            _log(f"intraday candle error for {instrument_key}: {exc}")
            return []
