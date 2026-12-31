from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo
import requests

IST = ZoneInfo("Asia/Kolkata")


class UpstoxMarketDataBot:
    BASE_URL = "https://api.upstox.com/v2"

    def __init__(self, access_token: str, timeout: int = 12):
        self.access_token = (access_token or "").strip()
        self.timeout = timeout
        self._expiry_cache: dict[str, str] = {}
        self._hist_cache: dict[tuple[str, str, int], list[dict[str, Any]]] = {}

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Accept": "application/json",
        }

    def get_ltp_quotes(self, instrument_keys: list[str]) -> dict[str, Any]:
        if not self.access_token or not instrument_keys:
            return {}
        out: dict[str, Any] = {}
        chunk_size = 50
        for i in range(0, len(instrument_keys), chunk_size):
            batch = [k for k in instrument_keys[i : i + chunk_size] if k]
            if not batch:
                continue
            try:
                resp = requests.get(
                    f"{self.BASE_URL}/market-quote/ltp",
                    headers=self._headers(),
                    params={"instrument_key": ",".join(batch)},
                    timeout=self.timeout,
                )
                resp.raise_for_status()
                data = (resp.json() or {}).get("data") or {}
                for _, payload in data.items():
                    key = payload.get("instrument_token") or payload.get("instrument_key")
                    if key:
                        out[key] = payload
            except Exception as exc:
                print(f"[Upstox] LTP batch error: {exc}", flush=True)
        return out

    def get_intraday_candles(self, instrument_key: str, interval: str = "5minute") -> list[dict[str, Any]]:
        if not self.access_token or not instrument_key:
            return []
        try:
            resp = requests.get(
                f"{self.BASE_URL}/historical-candle/intraday/{instrument_key}/{interval}",
                headers=self._headers(),
                timeout=self.timeout,
            )
            resp.raise_for_status()
            candles = ((resp.json() or {}).get("data") or {}).get("candles") or []
            return self._normalize_candles(candles)
        except Exception as exc:
            print(f"[Upstox] Intraday error ({instrument_key}): {exc}", flush=True)
            return []

    def get_historical_candles(
        self,
        instrument_key: str,
        interval: str = "day",
        days: int = 365,
    ) -> list[dict[str, Any]]:
        if not self.access_token or not instrument_key:
            return []
        cache_key = (instrument_key, interval, int(days))
        if cache_key in self._hist_cache:
            return self._hist_cache[cache_key]

        end_dt = datetime.now(IST).date()
        start_dt = end_dt - timedelta(days=max(7, int(days)))
        encoded_key = requests.utils.quote(instrument_key, safe="")
        url = (
            f"{self.BASE_URL}/historical-candle/{encoded_key}/{interval}/"
            f"{end_dt.isoformat()}/{start_dt.isoformat()}"
        )
        try:
            resp = requests.get(url, headers=self._headers(), timeout=self.timeout)
            resp.raise_for_status()
            candles = ((resp.json() or {}).get("data") or {}).get("candles") or []
            rows = self._normalize_candles(candles)
            self._hist_cache[cache_key] = rows
            return rows
        except Exception as exc:
            print(f"[Upstox] Historical error ({instrument_key}, {days}d): {exc}", flush=True)
            return []

    def resolve_expiry(self, instrument_key: str, preferred_expiry: str = "") -> str:
        if preferred_expiry:
            return preferred_expiry
        if instrument_key in self._expiry_cache:
            return self._expiry_cache[instrument_key]
        try:
            resp = requests.get(
                f"{self.BASE_URL}/option/contract",
                headers=self._headers(),
                params={"instrument_key": instrument_key},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            contracts = (resp.json() or {}).get("data") or []
            today_str = datetime.now(IST).strftime("%Y-%m-%d")
            expiries = sorted(
                {
                    str(c.get("expiry_date") or "")
                    for c in contracts
                    if str(c.get("expiry_date") or "") >= today_str
                }
            )
            chosen = expiries[0] if expiries else today_str
            self._expiry_cache[instrument_key] = chosen
            return chosen
        except Exception:
            return datetime.now(IST).strftime("%Y-%m-%d")

    def get_option_chain(self, instrument_key: str, expiry_date: str) -> dict[str, Any]:
        if not self.access_token or not instrument_key or not expiry_date:
            return {}
        try:
            resp = requests.get(
                f"{self.BASE_URL}/option/chain",
                headers=self._headers(),
                params={"instrument_key": instrument_key, "expiry_date": expiry_date},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            return resp.json() or {}
        except Exception as exc:
            print(f"[Upstox] Option chain error ({instrument_key}): {exc}", flush=True)
            return {}

    @staticmethod
    def _normalize_candles(raw_candles: list[Any]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for c in reversed(raw_candles or []):
            if not isinstance(c, (list, tuple)) or len(c) < 6:
                continue
            rows.append(
                {
                    "timestamp": c[0],
                    "open": float(c[1] or 0.0),
                    "high": float(c[2] or 0.0),
                    "low": float(c[3] or 0.0),
                    "close": float(c[4] or 0.0),
                    "volume": int(c[5] or 0),
                }
            )
        return rows
