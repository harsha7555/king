import time
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import requests

IST = ZoneInfo("Asia/Kolkata")
BASE_URL = "https://api.upstox.com/v2"


def _log(msg: str) -> None:
    ts = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
    print(f"[{ts}] [UpstoxDataBot] {msg}", flush=True)


class UpstoxMarketDataBot:
    """Upstox v2 market data client with expiry discovery, option contracts, OI, and chain fallback."""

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
        """Fetch sorted active option expiry dates (YYYY-MM-DD) from /v2/option/contract."""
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

            payload = resp.json() or {}
            contracts = payload.get("data") or []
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

    def get_option_contracts(self, instrument_key: str, expiry_date: str | None = None) -> list[dict[str, Any]]:
        """Fetch option contracts (strikes, option_type, instrument_key, lot_size) for an instrument."""
        if not self.access_token or not instrument_key:
            return []

        params: dict[str, Any] = {"instrument_key": instrument_key}
        if expiry_date:
            params["expiry_date"] = expiry_date

        try:
            resp = requests.get(
                f"{BASE_URL}/option/contract",
                params=params,
                headers=self._headers(),
                timeout=15,
            )
            if resp.status_code != 200:
                _log(
                    f"option/contract(exp={expiry_date}) HTTP {resp.status_code} "
                    f"for {instrument_key}: {resp.text[:220]}"
                )
                return []
            data = (resp.json() or {}).get("data") or []
            return data if isinstance(data, list) else []
        except Exception as exc:
            _log(f"option/contract error for {instrument_key} exp={expiry_date}: {exc}")
            return []

    def _fetch_chain_raw(self, instrument_key: str, expiry_date: str) -> list[dict[str, Any]]:
        resp = requests.get(
            f"{BASE_URL}/option/chain",
            params={"instrument_key": instrument_key, "expiry_date": expiry_date},
            headers=self._headers(),
            timeout=15,
        )
        if resp.status_code != 200:
            _log(
                f"option/chain HTTP {resp.status_code} for {instrument_key} "
                f"exp={expiry_date}: {resp.text[:220]}"
            )
            return []

        payload = resp.json() or {}
        data = payload.get("data")
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            nested = data.get("data") or data.get("option_chain") or data.get("records") or []
            return nested if isinstance(nested, list) else []
        return []

    def resolve_expiry(self, instrument_key: str, preferred_expiry: str) -> str:
        """Return preferred_expiry if valid, otherwise nearest active future/current expiry."""
        now_ts = time.time()
        cache_key = (instrument_key, preferred_expiry)
        cached = self._resolved_expiry_cache.get(cache_key)
        if cached and (now_ts - cached[0]) < self.expiry_cache_ttl:
            return cached[1]

        expiries = self.get_available_expiries(instrument_key)
        today_ist = datetime.now(IST).strftime("%Y-%m-%d")

        if preferred_expiry and (not expiries or preferred_expiry in expiries):
            self._resolved_expiry_cache[cache_key] = (now_ts, preferred_expiry)
            return preferred_expiry

        active = [e for e in expiries if e >= today_ist] or expiries
        chosen = active[0] if active else preferred_expiry
        if chosen and chosen != preferred_expiry:
            _log(
                f"Expiry fallback for {instrument_key}: requested={preferred_expiry} "
                f"-> using={chosen} (available={expiries[:4]})"
            )
        self._resolved_expiry_cache[cache_key] = (now_ts, chosen)
        return chosen

    def get_option_chain(self, instrument_key: str, expiry_date: str) -> list[dict[str, Any]]:
        """Fetch option chain (strikes, LTP, volume, OI, Greeks) with automatic expiry fallback."""
        if not self.access_token or not instrument_key:
            return []

        try:
            rows = self._fetch_chain_raw(instrument_key, expiry_date)
            if rows:
                return rows

            expiries = self.get_available_expiries(instrument_key)
            today_ist = datetime.now(IST).strftime("%Y-%m-%d")
            candidates = [e for e in expiries if e >= today_ist and e != expiry_date]
            if not candidates:
                candidates = [e for e in expiries if e != expiry_date]

            _log(
                f"Empty chain for {instrument_key} exp={expiry_date} | "
                f"available_expiries={expiries[:6]}"
            )
            for fallback_exp in candidates[:3]:
                fallback_rows = self._fetch_chain_raw(instrument_key, fallback_exp)
                if fallback_rows:
                    _log(f"Recovered chain for {instrument_key} using fallback expiry={fallback_exp} ({len(fallback_rows)} rows)")
                    self._resolved_expiry_cache[(instrument_key, expiry_date)] = (time.time(), fallback_exp)
                    return fallback_rows

            return []
        except Exception as exc:
            _log(f"option/chain error for {instrument_key} exp={expiry_date}: {exc}")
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
