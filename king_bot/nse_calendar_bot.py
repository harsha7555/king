from datetime import date


class NSECalendarBot:
    def __init__(self, holidays: set[str] | None = None, events: dict[str, list[str]] | None = None):
        self.holidays = holidays or set()
        self.events = events or {}

    def check(self, today: date) -> dict:
        key = today.isoformat()
        is_weekend = today.weekday() >= 5
        is_holiday = is_weekend or (key in self.holidays)
        return {
            "date": key,
            "holiday": is_holiday,
            "expiry": today.weekday() == 3,
            "events": self.events.get(key, []),
        }
