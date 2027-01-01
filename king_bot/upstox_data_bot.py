from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo
import requests

IST = ZoneInfo("Asia/Kolkata")


class UpstoxMarketDataBot:
    V2_BASE = "https://api.upstox.com/v2"
    V3_BASE = "https://api.upstox.com/v3"

    def __init__(self, access_token: str, timeout: int = 12):
        self.access_token = (access_token or "").strip()
        self.timeout = timeout
        self._expiry_cache: dict[str, dict[str, Any]] = {}
        self._hist_cache: dict[tuple[str, str, int], list[dict[str, Any]]] = {}
        self._logged_errors: set[str] = set()

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Accept": "application/json",
        }

    def _log_once(self, key: str, msg: str) -> None:
        if key not in self._logged_errors:
            self._logged_errors.add(key)
            print(msg, flush=True)

    @staticmethod
    def _interval_to_v3(interval: str) -> tuple[str, str]:
        s = (interval or "5minute").strip().lower()
        if s in ("day", "1d", "days"):
            return "days", "1"
        if s.endswith("minute"):
            num = s.replace("minute", "") or "5"
            return "minutes", num
        if s.endswith("hour"):
            num = s.replace("hour", "") or "1"
            return "hours", num
        return "minutes", "5"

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
                    f"{self.V2_BASE}/market-quote/ltp",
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
                self._log_once("ltp_batch", f"[Upstox] LTP batch error: {exc}")
        return out

    def get_intraday_candles(self, instrument_key: str, interval: str = "5minute") -> list[dict[str, Any]]:
        if not self.access_token or not instrument_key:
            return []
        encoded_key = requests.utils.quote(instrument_key, safe="")
        unit, num = self._interval_to_v3(interval)
        candidates = [
            f"{self.V3_BASE}/historical-candle/intraday/{encoded_key}/{unit}/{num}",
            f"{self.V2_BASE}/historical-candle/intraday/{encoded_key}/{interval}",
            f"{self.V2_BASE}/historical-candle/intraday/{instrument_key}/{interval}",
        ]
        for url in candidates:
            try:
                resp = requests.get(url, headers=self._headers(), timeout=self.timeout)
                if resp.status_code in (400, 404):
                    self._log_once(
                        f"intra_{instrument_key}_{resp.status_code}",
                        f"[Upstox] Intraday {resp.status_code} ({instrument_key}): {resp.text[:180]}",
                    )
                    continue
                resp.raise_for_status()
                candles = ((resp.json() or {}).get("data") or {}).get("candles") or []
                rows = self._normalize_candles(candles)
                if rows:
                    return rows
            except Exception as exc:
                self._log_once(f"intra_exc_{instrument_key}", f"[Upstox] Intraday error ({instrument_key}): {exc}")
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
        unit, num = self._interval_to_v3(interval)
        candidates = [
            f"{self.V3_BASE}/historical-candle/{encoded_key}/{unit}/{num}/{end_dt.isoformat()}/{start_dt.isoformat()}",
            f"{self.V2_BASE}/historical-candle/{encoded_key}/{interval}/{end_dt.isoformat()}/{start_dt.isoformat()}",
            f"{self.V2_BASE}/historical-candle/{instrument_key}/{interval}/{end_dt.isoformat()}/{start_dt.isoformat()}",
        ]
        for url in candidates:
            try:
                resp = requests.get(url, headers=self._headers(), timeout=self.timeout)
                if resp.status_code in (400, 404):
                    self._log_once(
                        f"hist_{instrument_key}_{resp.status_code}",
                        f"[Upstox] Historical {resp.status_code} ({instrument_key}): {resp.text[:180]}",
                    )
                    continue
                resp.raise_for_status()
                candles = ((resp.json() or {}).get("data") or {}).get("candles") or []
                rows = self._normalize_candles(candles)
                if rows:
                    self._hist_cache[cache_key] = rows
                    return rows
            except Exception as exc:
                self._log_once(f"hist_exc_{instrument_key}", f"[Upstox] Historical error ({instrument_key}): {exc}")
        return []

    @staticmethod
    def _extract_expiry_str(contract: dict[str, Any]) -> str:
        raw = (
            contract.get("expiry")
            or contract.get("expiry_date")
            or contract.get("expiryDate")
            or ""
        )
        s = str(raw).strip()
        return s[:10] if len(s) >= 10 else s

    def list_expiries(self, instrument_key: str) -> list[str]:
        if not self.access_token or not instrument_key:
            return []
        try:
            resp = requests.get(
                f"{self.V2_BASE}/option/contract",
                headers=self._headers(),
                params={"instrument_key": instrument_key},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            contracts = (resp.json() or {}).get("data") or []
            today_str = datetime.now(IST).strftime("%Y-%m-%d")
            return sorted(
                {
                    exp
                    for c in contracts
                    if isinstance(c, dict)
                    for exp in (self._extract_expiry_str(c),)
                    if len(exp) == 10 and exp >= today_str
                }
            )
        except Exception as exc:
            self._log_once(f"exp_{instrument_key}", f"[Upstox] Expiry list error ({instrument_key}): {exc}")
            return []

    def resolve_expiry_meta(
        self,
        instrument_key: str,
        preferred_expiry: str = "",
        min_dte: int = 1,
    ) -> dict[str, Any]:
        now_ist = datetime.now(IST)
        today_dt = now_ist.date()
        today_str = today_dt.isoformat()

        cache_key = f"{instrument_key}:{min_dte}"
        if not preferred_expiry and cache_key in self._expiry_cache:
            cached = self._expiry_cache[cache_key]
            if cached.get("cached_date") == today_str:
                return cached

        expiries = self.list_expiries(instrument_key)
        chosen = ""
        if preferred_expiry and preferred_expiry in expiries:
            chosen = preferred_expiry
        elif expiries:
            eligible = []
            for exp_str in expiries:
                try:
                    dte = (date.fromisoformat(exp_str) - today_dt).days
                except ValueError:
                    continue
                if dte >= min_dte or (dte == 0 and now_ist.hour < 14):
                    eligible.append((dte, exp_str))
            chosen = eligible[0][1] if eligible else expiries[0]
        else:
            chosen = preferred_expiry or today_str

        try:
            dte_val = max(0, (date.fromisoformat(chosen) - today_dt).days)
        except ValueError:
            dte_val = 0

        meta = {
            "expiry": chosen,
            "dte": dte_val,
            "expiries": expiries,
            "source": "upstox_contract" if expiries else "fallback_today",
            "cached_date": today_str,
        }
        if not preferred_expiry:
            self._expiry_cache[cache_key] = meta
        return meta

    def resolve_expiry(self, instrument_key: str, preferred_expiry: str = "") -> str:
        return str(self.resolve_expiry_meta(instrument_key, preferred_expiry=preferred_expiry)["expiry"])

    def get_option_chain(self, instrument_key: str, expiry_date: str) -> dict[str, Any]:
        if not self.access_token or not instrument_key or not expiry_date:
            return {}
        try:
            resp = requests.get(
                f"{self.V2_BASE}/option/chain",
                headers=self._headers(),
                params={"instrument_key": instrument_key, "expiry_date": expiry_date},
                timeout=self.timeout,
            )
            resp.raise_for_status()
            return resp.json() or {}
        except Exception as exc:
            self._log_once(f"chain_{instrument_key}", f"[Upstox] Option chain error ({instrument_key}): {exc}")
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
