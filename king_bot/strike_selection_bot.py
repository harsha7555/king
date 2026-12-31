from typing import Any


class StrikeSelectionBot:
    def select(
        self,
        parsed_chain: list[dict[str, Any]],
        spot: float,
        option_type: str,
        preference: str = "Slight ITM",
        min_ltp: float = 0.50,
        min_volume: int = 500,
        min_oi: int = 10000,
    ) -> dict[str, Any] | None:
        if not parsed_chain:
            return None
        opt_type = (option_type or "CE").upper()
        candidates = []
        for row in parsed_chain:
            row_type = str(row.get("option_type") or "").upper()
            if row_type != opt_type:
                continue
            strike = float(row.get("strike") or 0.0)
            ltp = float(row.get("ltp") or 0.0)
            oi = int(row.get("oi") or 0)
            vol = int(row.get("volume") or 0)
            if ltp < float(min_ltp):
                continue
            if oi < int(min_oi) and vol < int(min_volume):
                continue
            is_itm = (opt_type == "CE" and strike <= spot) or (opt_type == "PE" and strike >= spot)
            pref_penalty = 0 if (preference != "Slight ITM" or is_itm) else 1
            distance = abs(strike - spot)
            candidates.append((pref_penalty, distance, -oi, row))

        if not candidates:
            return None
        candidates.sort(key=lambda item: (item[0], item[1], item[2]))
        chosen = dict(candidates[0][3])
        chosen.setdefault("lot_size", int(chosen.get("qty") or 1))
        return chosen
