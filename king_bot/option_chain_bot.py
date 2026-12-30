from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def _log(msg: str) -> None:
    ts = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
    print(f"[{ts}] [OptionChainBot] {msg}", flush=True)


def _to_float(val: Any, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _to_int(val: Any, default: int = 0) -> int:
    if val is None or val == "":
        return default
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return default


class OptionChainBot:
    """Parses Upstox option-chain payloads (list or dict) into normalized CE/PE rows with LTP, OI & volume."""

    def _extract_leg(self, leg_data: dict[str, Any]) -> dict[str, Any]:
        market_data = leg_data.get("market_data") or leg_data.get("marketData") or {}
        greeks = leg_data.get("option_greeks") or leg_data.get("greeks") or {}

        ltp = _to_float(
            market_data.get("ltp")
            if market_data.get("ltp") is not None
            else leg_data.get("ltp", leg_data.get("last_price", 0.0))
        )
        volume = _to_int(
            market_data.get("volume")
            if market_data.get("volume") is not None
            else market_data.get("vtt", leg_data.get("volume", leg_data.get("vtt", 0)))
        )
        oi = _to_int(
            market_data.get("oi")
            if market_data.get("oi") is not None
            else market_data.get("open_interest", leg_data.get("oi", 0))
        )
        prev_oi = _to_int(market_data.get("prev_oi", leg_data.get("prev_oi", 0)))
        bid = _to_float(market_data.get("bid_price", leg_data.get("bid_price", 0.0)))
        ask = _to_float(market_data.get("ask_price", leg_data.get("ask_price", 0.0)))

        return {
            "ltp": ltp,
            "volume": volume,
            "oi": oi,
            "prev_oi": prev_oi,
            "bid": bid,
            "ask": ask,
            "delta": _to_float(greeks.get("delta", leg_data.get("delta", 0.0))),
            "iv": _to_float(greeks.get("iv", leg_data.get("iv", 0.0))),
            "instrument_key": (
                leg_data.get("instrument_key")
                or market_data.get("instrument_key")
                or ""
            ),
            "expiry": str(leg_data.get("expiry") or leg_data.get("expiry_date") or ""),
        }

    def parse_chain(self, chain_raw: Any, option_type: str) -> list[dict[str, Any]]:
        opt_type = (option_type or "CE").upper().strip()
        rows: list[dict[str, Any]] = []

        if isinstance(chain_raw, list):
            entries = chain_raw
        elif isinstance(chain_raw, dict):
            data = chain_raw.get("data")
            if isinstance(data, dict):
                entries = data.get("data") or data.get("option_chain") or data.get("records") or []
            elif isinstance(data, list):
                entries = data
            else:
                entries = chain_raw.get("option_chain") or chain_raw.get("records") or []
        else:
            _log(f"parse_chain({opt_type}): unsupported chain_raw type={type(chain_raw).__name__}")
            return rows

        if not isinstance(entries, list) or not entries:
            _log(f"parse_chain({opt_type}): empty option chain entries")
            return rows

        zero_ltp_count = 0
        zero_vol_count = 0
        zero_oi_count = 0

        for item in entries:
            if not isinstance(item, dict):
                continue

            strike = _to_float(
                item.get("strike_price")
                if item.get("strike_price") is not None
                else item.get("strike", 0.0)
            )
            if strike <= 0.0:
                continue

            call_leg = item.get("call_options") or item.get("CE")
            put_leg = item.get("put_options") or item.get("PE")

            if isinstance(call_leg, dict) or isinstance(put_leg, dict):
                leg = call_leg if opt_type == "CE" else put_leg
                if not isinstance(leg, dict):
                    continue
                metrics = self._extract_leg(leg)
                if not metrics["expiry"]:
                    metrics["expiry"] = str(item.get("expiry") or item.get("expiry_date") or "")
                row = {"strike": strike, "option_type": opt_type, **metrics}
            else:
                row_type = str(item.get("option_type") or item.get("instrument_type") or "").upper()
                if row_type and row_type != opt_type:
                    continue
                metrics = self._extract_leg(item)
                row = {"strike": strike, "option_type": opt_type, **metrics}

            if row["ltp"] <= 0.0:
                zero_ltp_count += 1
            if row["volume"] <= 0:
                zero_vol_count += 1
            if row["oi"] <= 0:
                zero_oi_count += 1
            rows.append(row)

        rows.sort(key=lambda r: r["strike"])
        sample = [
            f"{int(r['strike'])}{r['option_type']}(ltp={r['ltp']},vol={r['volume']},oi={r['oi']})"
            for r in rows[:3]
        ]
        _log(
            f"parse_chain({opt_type}): parsed={len(rows)} | zero_ltp={zero_ltp_count} | "
            f"zero_vol={zero_vol_count} | zero_oi={zero_oi_count} | sample={sample}"
        )
        return rows
