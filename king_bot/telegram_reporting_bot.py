import io
import os
import textwrap
import requests
from PIL import Image, ImageDraw, ImageFont


class TelegramReportingBot:
    BOLD_FONT_CANDIDATES = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "C:\\Windows\\Fonts\\segoeuib.ttf",
        "C:\\Windows\\Fonts\\arialbd.ttf",
    ]
    REGULAR_FONT_CANDIDATES = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "C:\\Windows\\Fonts\\segoeui.ttf",
        "C:\\Windows\\Fonts\\arial.ttf",
    ]

    def __init__(self, bot_token: str, chat_id: str = "", chat_ids: list[str] | None = None):
        self.bot_token = (bot_token or "").strip()
        targets: list[str] = []

        raw_sources = [
            chat_id,
            os.getenv("TELEGRAM_CHAT_ID", ""),
            os.getenv("TELEGRAM_GROUP_ID", ""),
            os.getenv("TELEGRAM_CHANNEL_ID", ""),
        ]
        for src in raw_sources:
            for part in (src or "").split(","):
                item = part.strip()
                if item and item not in targets:
                    targets.append(item)

        if chat_ids:
            for part in chat_ids:
                item = str(part).strip()
                if item and item not in targets:
                    targets.append(item)

        self.chat_ids = targets
        self.chat_id = self.chat_ids[0] if self.chat_ids else ""

    def _load_font(self, size: int, bold: bool = False) -> ImageFont.ImageFont:
        candidates = self.BOLD_FONT_CANDIDATES if bold else self.REGULAR_FONT_CANDIDATES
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
        width, height = 1080, 680
        bg = (11, 16, 26)
        panel = (20, 28, 43)
        border = (45, 62, 92)
        text_primary = (238, 244, 255)
        text_muted = (148, 166, 196)

        img = Image.new("RGB", (width, height), bg)
        draw = ImageDraw.Draw(img)

        draw.rectangle([0, 0, width, 10], fill=accent)
        draw.rounded_rectangle(
            [28, 28, width - 28, height - 28],
            radius=22,
            fill=panel,
            outline=border,
            width=2,
        )

        f_title = self._load_font(34, bold=True)
        f_sub = self._load_font(20, bold=False)
        f_badge = self._load_font(18, bold=True)
        f_kpi_lbl = self._load_font(16, bold=True)
        f_kpi_val = self._load_font(28, bold=True)
        f_body = self._load_font(22, bold=False)
        f_foot = self._load_font(16, bold=False)

        draw.text((62, 56), title.upper(), font=f_title, fill=text_primary)
        draw.text((62, 102), subtitle, font=f_sub, fill=text_muted)

        badge_text = badge.upper()
        bbox = draw.textbbox((0, 0), badge_text, font=f_badge)
        bw = (bbox[2] - bbox[0]) + 32
        bh = (bbox[3] - bbox[1]) + 16
        bx0, by0 = width - 62 - bw, 62
        draw.rounded_rectangle(
            [bx0, by0, bx0 + bw, by0 + bh],
            radius=12,
            fill=accent,
            outline=accent,
            width=1,
        )
        draw.text((bx0 + 16, by0 + 8), badge_text, font=f_badge, fill=(10, 14, 22))

        if kpis:
            tile_gap = 18
            tile_w = (width - 124 - tile_gap * (len(kpis) - 1)) // len(kpis)
            ty0, ty1 = 152, 256
            for idx, (label, val, val_color) in enumerate(kpis):
                tx0 = 62 + idx * (tile_w + tile_gap)
                tx1 = tx0 + tile_w
                draw.rounded_rectangle(
                    [tx0, ty0, tx1, ty1],
                    radius=14,
                    fill=(15, 22, 35),
                    outline=border,
                    width=1,
                )
                draw.text((tx0 + 18, ty0 + 14), label.upper(), font=f_kpi_lbl, fill=text_muted)
                draw.text((tx0 + 18, ty0 + 48), str(val), font=f_kpi_val, fill=val_color)

        y = 294 if kpis else 166
        max_y = height - 84
        for raw_line in lines:
            wrapped = textwrap.wrap(str(raw_line), width=78) or [""]
            for wline in wrapped:
                if y > max_y:
                    break
                draw.text((64, y), wline, font=f_body, fill=text_primary)
                y += 34

        draw.line([62, height - 68, width - 62, height - 68], fill=border, width=1)
        draw.text((62, height - 54), "KING BOT  •  NSE PAPER ENGINE", font=f_foot, fill=text_muted)
        draw.text((width - 230, height - 54), "LIVE TELEMETRY", font=f_foot, fill=accent)

        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        buf.seek(0)
        return buf

    def _render_png(self, title: str, lines: list[str]) -> io.BytesIO:
        return self._render_card(
            title=title,
            subtitle="Automated Market Intelligence",
            badge="BRIEF",
            accent=(255, 215, 0),
            kpis=[],
            lines=lines,
        )

    def send_png(self, title: str, lines: list[str], caption: str = "") -> None:
        if not self.bot_token or not self.chat_ids:
            print("[Telegram] SKIPPED: TELEGRAM_BOT_TOKEN or chat IDs missing")
            return

        url = f"https://api.telegram.org/bot{self.bot_token}/sendPhoto"
        for target_id in self.chat_ids:
            buf = self._render_png(title, lines)
            try:
                data = {"chat_id": target_id}
                if caption:
                    data["caption"] = caption[:1024]
                resp = requests.post(
                    url,
                    data=data,
                    files={"photo": ("report.png", buf, "image/png")},
                    timeout=20,
                )
                print(f"[Telegram -> {target_id}] HTTP {resp.status_code}: {resp.text[:300]}")
                resp.raise_for_status()
            except Exception as exc:
                print(f"[Telegram -> {target_id}] ERROR: {exc}")

    def send_morning_report(
        self,
        date_str: str,
        ist_time: str,
        global_sentiment: str,
        watchlist: list[str],
    ) -> None:
        wl = (watchlist[:3] + ["", "", ""])[:3]
        sentiment_upper = (global_sentiment or "NEUTRAL").upper()
        accent = (
            (34, 197, 94)
            if "BULL" in sentiment_upper
            else (239, 68, 68)
            if "BEAR" in sentiment_upper
            else (56, 189, 248)
        )
        kpis = [
            ("Session", "PRE-MKT", (56, 189, 248)),
            ("Global", sentiment_upper[:10], accent),
            ("Watchlist", str(len([x for x in watchlist if x])), (238, 244, 255)),
        ]
        lines = [
            f"Date: {date_str}",
            f"IST Time: {ist_time}",
            "Market Status: OPENING SOON",
            f"Global Sentiment: {global_sentiment}",
            "Top Watchlist:",
            f"1. {wl[0]}",
            f"2. {wl[1]}",
            f"3. {wl[2]}",
        ]
        buf = self._render_card(
            title="KING BOT MORNING REPORT",
            subtitle=f"{date_str}  •  {ist_time} IST",
            badge="READY",
            accent=accent,
            kpis=kpis,
            lines=lines,
        )
        url = f"https://api.telegram.org/bot{self.bot_token}/sendPhoto"
        for target_id in self.chat_ids:
            try:
                buf.seek(0)
                resp = requests.post(
                    url,
                    data={"chat_id": target_id},
                    files={"photo": ("report.png", buf, "image/png")},
                    timeout=20,
                )
                print(f"[Telegram -> {target_id}] HTTP {resp.status_code}: {resp.text[:300]}")
                resp.raise_for_status()
            except Exception as exc:
                print(f"[Telegram -> {target_id}] ERROR: {exc}")

    def send_trade_report(self, trade: dict) -> None:
        ist_time = trade.get("ist_time", "")
        stock = trade.get("stock") or trade.get("symbol", "")
        option = trade.get("option") or trade.get("option_label", "")
        strike = trade.get("strike") or trade.get("strike_type", "")
        strategy = trade.get("strategy", "")
        risk = trade.get("risk", "")
        status = trade.get("status", "OPEN")
        entry_price = trade.get("entry_price")

        kpis = [
            ("Stock", str(stock or "N/A")[:10], (56, 189, 248)),
            ("Option", str(option or "N/A")[:10], (238, 244, 255)),
            ("Risk", str(risk or "NORMAL")[:10], (250, 204, 21)),
        ]
        lines = [
            f"IST Time: {ist_time}",
            f"Stock: {stock}",
            f"Option: {option}",
            f"Strike: {strike}",
            f"Strategy: {strategy}",
            f"Risk: {risk}",
            f"Status: {status}",
        ]
        if entry_price is not None:
            lines.append(f"Entry Price: Rs.{entry_price}")

        buf = self._render_card(
            title="KING BOT PAPER TRADE",
            subtitle=f"{stock}  •  {strike}".strip(" •"),
            badge="PAPER",
            accent=(34, 197, 94),
            kpis=kpis,
            lines=lines,
        )
        url = f"https://api.telegram.org/bot{self.bot_token}/sendPhoto"
        for target_id in self.chat_ids:
            try:
                buf.seek(0)
                resp = requests.post(
                    url,
                    data={"chat_id": target_id},
                    files={"photo": ("report.png", buf, "image/png")},
                    timeout=20,
                )
                print(f"[Telegram -> {target_id}] HTTP {resp.status_code}: {resp.text[:300]}")
                resp.raise_for_status()
            except Exception as exc:
                print(f"[Telegram -> {target_id}] ERROR: {exc}")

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
        pnl_text = f"+Rs.{pnl_val:,.0f}" if pnl_val >= 0 else f"Rs.{pnl_val:,.0f}"
        accent = (34, 197, 94) if pnl_val > 0 else (239, 68, 68) if pnl_val < 0 else (148, 166, 196)
        kpis = [
            ("Trades", f"{trades}/{max_trades}", (56, 189, 248)),
            ("Win / Loss", f"{winning} / {loss}", (238, 244, 255)),
            ("Paper P&L", pnl_text, accent),
        ]
        lines = [
            f"Trades: {trades}/{max_trades}",
            f"Winning: {winning}",
            f"Loss: {loss}",
            f"Paper P&L: {pnl_text}",
            f"Best Strategy: {best_strategy}",
        ]
        buf = self._render_card(
            title="KING BOT DAILY REPORT",
            subtitle="End-of-Day Paper Trading Summary",
            badge="EOD",
            accent=accent,
            kpis=kpis,
            lines=lines,
        )
        url = f"https://api.telegram.org/bot{self.bot_token}/sendPhoto"
        for target_id in self.chat_ids:
            try:
                buf.seek(0)
                resp = requests.post(
                    url,
                    data={"chat_id": target_id},
                    files={"photo": ("report.png", buf, "image/png")},
                    timeout=20,
                )
                print(f"[Telegram -> {target_id}] HTTP {resp.status_code}: {resp.text[:300]}")
                resp.raise_for_status()
            except Exception as exc:
                print(f"[Telegram -> {target_id}] ERROR: {exc}")
