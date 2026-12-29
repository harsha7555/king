import time
import urllib.parse
import pandas as pd
import requests


class UpstoxMarketDataBot:
    BASE_V2 = "https://api.upstox.com/v2"
    BASE_V3 = "https://api.upstox.com/v3"

    def __init__(self, access_token: str, max_retries: int = 3, backoff_sec: float = 1.0):
        self.access_token = access_token
        self.max_retries = max_retries
        self.backoff_sec = backoff_sec
        self.session = requests.Session()
        self.headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {access_token}",
        }

    def _request_json(self, method: str, url: str, params: dict | None = None) -> dict:
        if not self.access_token:
            return {}
        last_err: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = self.session.request(
                    method=method,
                    url=url,
                    headers=self.headers,
                    params=params,
                    timeout=15,
                )
                if resp.status_code in (429, 500, 502, 503, 504):
                    time.sleep(self.backoff_sec * attempt)
                    continue
                resp.raise_for_status()
                payload = resp.json()
                return payload if isinstance(payload, dict) else {}
            except Exception as exc:
                last_err = exc
                time.sleep(self.backoff_sec * attempt)
        if last_err:
            print(f"[UpstoxMarketDataBot] Request failed for {url}: {last_err}")
        return {}

    def _extract_candles(self, payload: dict) -> list:
        data = payload.get("data")
        if isinstance(data, dict) and isinstance(data.get("candles"), list):
            return data["candles"]
        if isinstance(data, list):
            return data
        return []

    def get_intraday_candles(self, instrument_key: str, interval: str = "1minute") -> pd.DataFrame:
        encoded = urllib.parse.quote(instrument_key, safe="")
        cols = ["timestamp", "open", "high", "low", "close", "volume", "oi"]

        payload = self._request_json(
            "GET",
            f"{self.BASE_V3}/historical-candle/intraday/{encoded}/minutes/1",
        )
        candles = self._extract_candles(payload)
        if not candles:
            payload = self._request_json(
                "GET",
                f"{self.BASE_V2}/historical-candle/intraday/{encoded}/{interval}",
            )
            candles = self._extract_candles(payload)

        if not candles:
            return pd.DataFrame(columns=cols)

        normalized = []
        for row in candles:
            if isinstance(row, (list, tuple)) and len(row) >= 6:
                ts, o, h, l, c, v = row[:6]
                oi = row[6] if len(row) > 6 else 0
                normalized.append([ts, o, h, l, c, v, oi])
        if not normalized:
            return pd.DataFrame(columns=cols)

        df = pd.DataFrame(normalized, columns=cols)
        for col in ("open", "high", "low", "close", "volume", "oi"):
            df[col] = pd.to_numeric(df[col], errors="coerce")
        df = df.dropna(subset=["open", "high", "low", "close"]).reset_index(drop=True)
        if len(df) >= 2 and str(df["timestamp"].iloc[0]) > str(df["timestamp"].iloc[-1]):
            df = df.iloc[::-1].reset_index(drop=True)
        return df

    def get_ltp_quotes(self, instrument_keys: list[str]) -> dict[str, dict]:
        if not instrument_keys:
            return {}
        joined = ",".join(instrument_keys)
        for url in (
            f"{self.BASE_V3}/market-quote/ltp",
            f"{self.BASE_V2}/market-quote/ltp",
        ):
            payload = self._request_json("GET", url, params={"instrument_key": joined})
            data = payload.get("data")
            if isinstance(data, dict) and data:
                return data
        return {}

    def get_option_chain(self, instrument_key: str, expiry_date: str) -> list[dict]:
        payload = self._request_json(
            "GET",
            f"{self.BASE_V2}/option/chain",
            params={"instrument_key": instrument_key, "expiry_date": expiry_date},
        )
        data = payload.get("data")
        return data if isinstance(data, list) else []

    def get_option_greeks(self, instrument_key: str) -> dict:
        payload = self._request_json(
            "GET",
            f"{self.BASE_V3}/market-quote/option-greek",
            params={"instrument_key": instrument_key},
        )
        data = payload.get("data")
        return data if isinstance(data, dict) else {}
