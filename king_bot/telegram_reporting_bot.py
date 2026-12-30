import io
import os
import requests
from PIL import Image, ImageDraw, ImageFont


class TelegramReportingBot:
    def __init__(self, bot_token: str, chat_id: str, chat_ids: list[str] | None = None):
        self.bot_token = (bot_token or "").strip()
        raw_ids: list[str] = []
        for src in (chat_ids or []):
            raw_ids.extend(str(src).split(","))
        raw_ids.extend(str(chat_id or "").split(","))
        for env_key in ("TELEGRAM_CHAT_ID", "TELEGRAM_GROUP_ID", "TELEGRAM_CHANNEL_ID"):
            raw_ids.extend((os.getenv(env_key, "") or "").split(","))
        self.chat_ids: list[str] = []
        for cid in raw_ids:
            c = cid.strip()
            if c and c not in self.chat_ids:
                self.chat_ids.append(c)

    def _load_font(self, size: int, bold: bool = False):
        candidates = (
            [
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "C:\\Windows\\Fonts\\segoeuib.ttf",
                "C:\\Windows\\Fonts\\arialbd.ttf",
            ]
            if bold
            else [
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "C:\\Windows\\Fonts\\segoeui.ttf",
                "C:\\Windows\\Fonts\\arial.ttf",
            ]
        )
        for path in candidates:
            if os.path.exists(path):
                try:
                    return ImageFont.truetype(path, size=size)
                except Exception:
                    pass
        return ImageFont.load_default()

    def _render_card(
        self,
        title: str,
        subtitle: str,
        badge: str,
        accent: tuple[int, int, int],
        kpis: list[tuple[str, str, tuple[int, int, int]]],
        lines: list[str],
    ) -> io.BytesIO:
        width = 1280
        line_h = 40
        height = max(560, 340 + len(lines) * line_h + 90)
        bg = (11, 17, 26)
        panel = (18, 27, 40)
        border = (42, 58, 82)
        text_main = (236, 242, 248)
        text_muted = (148, 166, 196)

        img = Image.new("RGB", (width, height), bg)
        draw = ImageDraw.Draw(img)

        draw.rounded_rectangle((28, 28, width - 28, height - 28), radius=24, fill=panel, outline=border, width=2)
        draw.rounded_rectangle((28, 28, width - 28, 42), radius=8, fill=accent)

        f_title = self._load_font(40, bold=True)
        f_sub = self._load_font(24, bold=False)
        f_badge = self._load_font(22, bold=True)
        f_kpi_lbl = self._load_font(18, bold=True)
        f_kpi_val = self._load_font(30, bold=True)
        f_body = self._load_font(26, bold=False)
        f_foot = self._load_font(20, bold=False)

        draw.text((68, 72), title[:48], font=f_title, fill=text_main)
        draw.text((68, 124), subtitle[:80], font=f_sub, fill=text_muted)

        bw = max(130, len(badge) * 16 + 44)
        draw.rounded_rectangle((width - 68 - bw, 74, width - 68, 126), radius=12, fill=accent)
        draw.text((width - 68 - bw + 22, 87), badge, font=f_badge, fill=(10, 15, 22))

        kpi_top = 176
        kpi_h = 112
        gap = 24
        kpi_w = (width - 136 - gap * max(0, len(kpis) - 1)) // max(1, len(kpis))
        for idx, (lbl, val, col) in enumerate(kpis[:3]):
            x0 = 68 + idx * (kpi_w + gap)
            x1 = x0 + kpi_w
            draw.rounded_rectangle((x0, kpi_top, x1, kpi_top + kpi_h), radius=16, fill=(14, 21, 32), outline=border, width=2)
            draw.text((x0 + 22, kpi_top + 16), lbl.upper(), font=f_kpi_lbl, fill=text_muted)
            draw.text((x0 + 22, kpi_top + 52), str(val)[:22], font=f_kpi_val, fill=col)

        y = kpi_top + kpi_h + 44
        for line in lines:
            draw.text((68, y), str(line)[:96], font=f_body, fill=text_main)
            y += line_h

        draw.text((68, height - 76), "KING BOT  •  NSE EQUITY OPTIONS PAPER ENGINE", font=f_foot, fill=text_muted)
        draw.text((width - 280, height - 76), "LIVE TELEMETRY", font=f_foot, fill=accent)

        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        return buf

    def _post_photo(self, buf: io.BytesIO, filename: str) -> None:
        if not self.bot_token or not self.chat_ids:
            print("[Telegram] Missing bot_token or chat_ids; skipping send.")
            return
        url = f"https://api.telegram.org/bot{self.bot_token}/sendPhoto"
        for target_id in self.chat_ids:
            try:
                buf.seek(0)
                resp = requests.post(
                    url,
                    data={"chat_id": target_id},
                    files={"photo": (filename, buf, "image/png")},
                    timeout=20,
                )
                print(f"[Telegram -> {target_id}] HTTP {resp.status_code}: {resp.text[:300]}")
                resp.raise_for_status()
            except Exception as exc:
                print(f"[Telegram -> {target_id}] ERROR: {exc}")

    def send_png(self, title: str, lines: list[str], badge: str = "INFO", accent=(56, 189, 248)) -> None:
        subtitle = lines[0] if lines else ""
        kpis = [("Status", badge, accent), ("Lines", str(len(lines)), (236, 242, 248))]
        buf = self._render_card(title, subtitle, badge, accent, kpis, lines)
        self._post_photo(buf, "report.png")

    def send_morning_report(
        self,
        date_str: str,
        ist_time: str,
        global_sentiment: str,
        watchlist: list[str],
    ) -> None:
        kpis = [
            ("Date", date_str, (56, 189, 248)),
            ("IST Time", ist_time, (250, 204, 21)),
            ("Sentiment", str(global_sentiment)[:16], (34, 197, 94)),
        ]
        lines = [f"Watchlist: {', '.join(watchlist[:8])}" if watchlist else "Watchlist: Default F&O"]
        buf = self._render_card("KING BOT MORNING BRIEF", "PRE-MARKET INTEL", "MORNING", (56, 189, 248), kpis, lines)
        self._post_photo(buf, "morning_brief.png")

    def send_trade_report(self, trade: dict) -> None:
        ist_time = trade.get("ist_time", "")
        stock = trade.get("stock") or trade.get("symbol", "")
        option = trade.get("option") or trade.get("option_label", "")
        strike = trade.get("strike") or trade.get("strike_type", "")
        strategy = trade.get("strategy", "")
        risk = trade.get("risk", "")
        entry_price = trade.get("entry_price", 0.0)
        kpis = [
            ("Stock", stock, (56, 189, 248)),
            ("Option", option, (236, 242, 248)),
            ("Risk", risk, (250, 204, 21)),
        ]
        lines = [
            f"IST Time: {ist_time}",
            f"Stock: {stock}",
            f"Option: {option}",
            f"Strike: {strike}",
            f"Strategy: {strategy}",
            f"Risk: {risk}",
            f"Status: {trade.get('status', 'OPEN')}",
            f"Entry Price: Rs.{entry_price}",
        ]
        buf = self._render_card(
            "KING BOT PAPER TRADE",
            f"{stock}  •  {strike}".strip(" •"),
            "PAPER",
            (34, 197, 94),
            kpis,
            lines,
        )
        self._post_photo(buf, "trade_entry.png")

    def send_exit_report(self, trade: dict) -> None:
        ist_time = trade.get("exit_time") or trade.get("ist_time", "")
        stock = trade.get("stock") or trade.get("symbol", "")
        option = trade.get("option") or trade.get("option_label", "")
        strategy = trade.get("strategy", "")
        reason = trade.get("exit_reason") or "CLOSED"
        entry_price = trade.get("entry_price", 0.0)
        exit_price = trade.get("exit_price", 0.0)
        pnl_val = float(trade.get("pnl") or 0.0)
        pnl_text = f"+Rs.{pnl_val:,.2f}" if pnl_val >= 0 else f"Rs.{pnl_val:,.2f}"
        accent = (34, 197, 94) if pnl_val > 0 else (239, 68, 68) if pnl_val < 0 else (148, 166, 196)
        kpis = [
            ("Exit", f"Rs.{exit_price}", (56, 189, 248)),
            ("Reason", str(reason)[:14], (250, 204, 21)),
            ("P&L", pnl_text, accent),
        ]
        lines = [
            f"Exit Time: {ist_time}",
            f"Stock: {stock}",
            f"Option: {option}",
            f"Strategy: {strategy}",
            f"Entry Price: Rs.{entry_price}",
            f"Exit Price: Rs.{exit_price}",
            f"Realized P&L: {pnl_text}",
            "Status: CLOSED",
        ]
        buf = self._render_card(
            "KING BOT TRADE CLOSED",
            f"{stock}  •  {option}".strip(" •"),
            "EXIT",
            accent,
            kpis,
            lines,
        )
        self._post_photo(buf, "exit_report.png")

    def send_eod_report(
        self,
        trades: int,
        max_trades: int,
        winning: int,
        loss: int,
        pnl: float,
        best_strategy: str,
    ) -> None:
        pnl_val = float(pnl or 0.0)
        pnl_text = f"+Rs.{pnl_val:,.2f}" if pnl_val >= 0 else f"Rs.{pnl_val:,.2f}"
        accent = (34, 197, 94) if pnl_val >= 0 else (239, 68, 68)
        kpis = [
            ("Trades", f"{trades}/{max_trades}", (56, 189, 248)),
            ("W / L", f"{winning} / {loss}", (250, 204, 21)),
            ("Net P&L", pnl_text, accent),
        ]
        lines = [
            f"Total Trades: {trades}",
            f"Winning Trades: {winning}",
            f"Losing Trades: {loss}",
            f"Best Strategy: {best_strategy}",
            f"Net P&L: {pnl_text}",
        ]
        buf = self._render_card("KING BOT EOD SUMMARY", "NSE SESSION CLOSED", "EOD", accent, kpis, lines)
        self._post_photo(buf, "eod_report.png")
