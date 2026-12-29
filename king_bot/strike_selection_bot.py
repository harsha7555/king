class StrikeSelectionBot:
    def select(
        self,
        options: list[dict],
        spot: float,
        option_type: str,
        preference: str = "Slight ITM",
    ) -> dict | None:
        if not options:
            return None
        sorted_opts = sorted(options, key=lambda x: x["strike"])

        if preference == "Slight ITM":
            if option_type == "CE":
                itm = [o for o in sorted_opts if o["strike"] <= spot]
                return itm[-1] if itm else sorted_opts[0]
            itm = [o for o in sorted_opts if o["strike"] >= spot]
            return itm[0] if itm else sorted_opts[-1]

        return min(sorted_opts, key=lambda o: abs(o["strike"] - spot))
