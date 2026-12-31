from typing import Any


class EligibilityGateBot:
    """Runs all-basis pre-trade eligibility checks before option selection/entry."""

    def evaluate(
        self,
        symbol: str,
        option_type: str,
        spot: float,
        heatmap_pct: dict[str, float],
        hist_ctx: dict[str, Any],
        headlines: list[str],
        chosen_strike: dict[str, Any] | None,
        min_oi: int = 10000,
        min_volume: int = 500,
        is_event_signal: bool = False,
    ) -> tuple[bool, str]:
        reasons: list[str] = []

        pct = heatmap_pct.get(symbol)
        if pct is not None and not is_event_signal:
            if option_type == "CE" and pct < -0.50:
                return False, f"HEATMAP_MISMATCH(CE vs {pct:+.2f}%)"
            if option_type == "PE" and pct > 0.50:
                return False, f"HEATMAP_MISMATCH(PE vs {pct:+.2f}%)"
            reasons.append(f"HM:{pct:+.2f}%")

        trend = (hist_ctx or {}).get("trend") or {}
        regime = trend.get("regime", "UNKNOWN")
        if regime == "RANGE" and not is_event_signal:
            return False, "HTF_CHOPPY_RANGE"
        reasons.append(f"HTF:{regime}")

        levels = (hist_ctx or {}).get("levels") or {}
        if spot > 0:
            for key in ("PDH", "1M_HIGH", "3M_HIGH"):
                lvl = levels.get(key)
                if option_type == "CE" and lvl and abs(spot - lvl) / lvl <= 0.0025:
                    return False, f"AT_RESISTANCE_{key}"
            for key in ("PDL", "1M_LOW", "3M_LOW"):
                lvl = levels.get(key)
                if option_type == "PE" and lvl and abs(spot - lvl) / lvl <= 0.0025:
                    return False, f"AT_SUPPORT_{key}"

        sym_upper = symbol.upper()
        risk_words = ("fraud", "ban", "sebi probe", "default", "halt", "circuit")
        for h in headlines or []:
            hl = h.lower()
            if sym_upper.lower() in hl and any(w in hl for w in risk_words):
                return False, "NEWS_RISK_BLOCK"

        if chosen_strike:
            oi = int(chosen_strike.get("oi") or 0)
            vol = int(chosen_strike.get("volume") or 0)
            ltp = float(chosen_strike.get("ltp") or 0.0)
            if ltp <= 0.0:
                return False, "ZERO_OPTION_LTP"
            if oi < min_oi and vol < min_volume:
                return False, f"LOW_LIQUIDITY(OI={oi},VOL={vol})"

        return True, " | ".join(reasons) or "ELIGIBLE"
