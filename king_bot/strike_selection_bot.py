from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def _log(msg: str) -> None:
    ts = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
    print(f"[{ts}] [StrikeSelectionBot] {msg}", flush=True)


class StrikeSelectionBot:
    """Selects an option strike around spot using LTP, OI, volume, and fallback rules."""

    def select(
        self,
        chain_rows: list[dict[str, Any]],
        spot: float,
        option_type: str,
        preference: str = "Slight ITM",
        min_ltp: float = 0.05,
        min_volume: int = 0,
        min_oi: int = 0,
    ) -> dict[str, Any] | None:
        opt_type = (option_type or "CE").upper().strip()

        if not chain_rows:
            _log(f"NO_STRIKE: empty chain_rows for {opt_type} at spot={spot:.2f}")
            return None

        if spot <= 0.0:
            _log(f"NO_STRIKE: invalid spot={spot} for {opt_type}")
            return None

        matching = [r for r in chain_rows if str(r.get("option_type", "")).upper() == opt_type]
        if not matching:
            _log(f"NO_STRIKE: no {opt_type} rows in {len(chain_rows)} contracts at spot={spot:.2f}")
            return None

        valid_ltp = [r for r in matching if float(r.get("ltp") or 0.0) >= min_ltp]
        if not valid_ltp:
            nearest = [
                f"{int(r['strike'])}{opt_type}(ltp={r.get('ltp')},vol={r.get('volume')},oi={r.get('oi')})"
                for r in sorted(matching, key=lambda x: abs(float(x.get("strike", 0.0)) - spot))[:5]
            ]
            _log(
                f"NO_STRIKE: all {len(matching)} {opt_type} strikes have ltp<{min_ltp} "
                f"at spot={spot:.2f} | nearest={nearest}"
            )
            return None

        candidates = valid_ltp
        if min_oi > 0:
            oi_filtered = [r for r in candidates if int(r.get("oi") or 0) >= min_oi]
            if oi_filtered:
                candidates = oi_filtered
            else:
                _log(f"WARN: min_oi={min_oi} filtered out all {opt_type} strikes; keeping LTP-valid set")

        if min_volume > 0:
            vol_filtered = [r for r in candidates if int(r.get("volume") or 0) >= min_volume]
            if vol_filtered:
                candidates = vol_filtered
            else:
                _log(f"WARN: min_volume={min_volume} filtered out all {opt_type} strikes; keeping current set")

        pref = (preference or "Slight ITM").strip().lower()
        if "itm" in pref:
            if opt_type == "CE":
                pool = [r for r in candidates if float(r["strike"]) <= spot]
                if not pool:
                    _log(f"FALLBACK_ATM: no CE <= spot={spot:.2f}; using nearest strike")
                    pool = list(candidates)
                pool.sort(
                    key=lambda r: (
                        abs(spot - float(r["strike"])),
                        -int(r.get("oi") or 0),
                        -int(r.get("volume") or 0),
                    )
                )
            else:
                pool = [r for r in candidates if float(r["strike"]) >= spot]
                if not pool:
                    _log(f"FALLBACK_ATM: no PE >= spot={spot:.2f}; using nearest strike")
                    pool = list(candidates)
                pool.sort(
                    key=lambda r: (
                        abs(float(r["strike"]) - spot),
                        -int(r.get("oi") or 0),
                        -int(r.get("volume") or 0),
                    )
                )
        else:
            pool = sorted(
                candidates,
                key=lambda r: (
                    abs(float(r["strike"]) - spot),
                    -int(r.get("oi") or 0),
                    -int(r.get("volume") or 0),
                ),
            )

        chosen = pool[0]
        _log(
            f"SELECTED {int(chosen['strike'])} {opt_type} ({preference}) | spot={spot:.2f} | "
            f"ltp={chosen.get('ltp')} | oi={chosen.get('oi')} | volume={chosen.get('volume')} | "
            f"exp={chosen.get('expiry') or 'n/a'}"
        )
        return chosen
