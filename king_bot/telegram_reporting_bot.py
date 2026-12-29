import io
import requests
from PIL import Image, ImageDraw


class TelegramReportingBot:
    def __init__(self, bot_token: str, chat_id: str):
        self.bot_token = bot_token
        self.chat_id = chat_id

    def _render_png(self, title: str, lines: list[str]) -> io.BytesIO:
        img = Image.new("RGB", (680, 420), color=(20, 24, 34))
        draw = ImageDraw.Draw(img)
        draw.text((28, 24), title, fill=(255, 215, 0))
        y = 74
        for line in lines:
            draw.text((28, y), line, fill=(235, 240, 248))
            y += 32
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        return buf

    def send_png(self, title: str, lines: list[str]) -> None:
        if not self.bot_token or not self.chat_id:
            return
        buf = self._render_png(title, lines)
        url = f"https://api.telegram.org/bot{self.bot_token}/sendPhoto"
        requests.post(
            url,
            data={"chat_id": self.chat_id},
            files={"photo": ("report.png", buf, "image/png")},
            timeout=15,
        )

    def send_morning_report(
        self,
        date_str: str,
        ist_time: str,
        global_sentiment: str,
        watchlist: list[str],
    ) -> None:
        wl = (watchlist[:3] + ["", "", ""])[:3]
        self.send_png(
            "KING BOT MORNING REPORT",
            [
                f"Date: {date_str}",
                f"IST Time: {ist_time}",
                "Market Status: OPENING SOON",
                f"Global Sentiment: {global_sentiment}",
                "Top Watchlist:",
                f"1. {wl[0]}",
                f"2. {wl[1]}",
                f"3. {wl[2]}",
            ],
        )

    def send_trade_report(self, trade: dict) -> None:
        self.send_png(
            "KING BOT PAPER TRADE",
            [
                f"IST Time: {trade['ist_time']}",
                f"Stock: {trade['stock']}",
                f"Option: {trade['option']}",
                f"Strike: {trade['strike']}",
                f"Strategy: {trade['strategy']}",
                f"Risk: {trade['risk']}",
                f"Status: {trade['status']}",
            ],
        )

    def send_eod_report(
        self,
        trades: int,
        max_trades: int,
        winning: int,
        loss: int,
        pnl: float,
        best_strategy: str,
    ) -> None:
        self.send_png(
            "KING BOT DAILY REPORT",
            [
                f"Trades: {trades}/{max_trades}",
                f"Winning: {winning}",
                f"Loss: {loss}",
                f"Paper P&L: +Rs.{pnl:,.0f}" if pnl >= 0 else f"Paper P&L: Rs.{pnl:,.0f}",
                f"Best Strategy: {best_strategy}",
            ],
        )
