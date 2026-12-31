import io
from typing import Any

import requests
from PIL import Image, ImageDraw, ImageFont


def _load_font(size: int, bold: bool = False):
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


class TelegramReportingBot:
    """Sends readable 900x360 PNG cards to valid Telegram targets and drops 403/self IDs."""

    def __init__(
        self,
        bot_token: str,
        primary_chat_id: str,
        chat_ids: list[str] | None = None,
    ):
        self.bot_token = (bot_token or "").strip()
        bot_user_id = self.bot_token.split(":", 1)[0].strip() if ":" in self.bot_token else ""
        raw_targets = [primary_chat_id] + list(chat_ids or [])
        cleaned: list[str] = []
        for raw in raw_targets:
            cid = (raw or "").strip()
            if not cid or cid == bot_user_id or cid in cleaned:
                continue
            cleaned.append(cid)
        self.chat_ids = cleaned
        self._header_font = _load_font(26, bold=True)
        self._body_font = _load_font(22, bold=False)

    def _render_png(
        self,
        title: str,
        lines: list[str],
        badge: str = "INFO",
        accent: tuple[int, int, int] = (56, 189, 248),
    ) -> bytes:
        visible_lines = lines[:7]
        height = max(260, 110 + len(visible_lines) * 38)
        height = min(height, 360)
        img = Image.new("RGB", (900, height), (15, 23, 42))
        draw = ImageDraw.Draw(img)
        draw.rectangle([0, 0, 900, 68], fill=accent)
        draw.text((24, 20), f"[{badge}] {title}", fill=(15, 23, 42), font=self._header_font)
        y = 92
        for line in visible_lines:
            draw.text((28, y), str(line)[:76], fill=(226, 232, 240), font=self._body_font)
            y += 38
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    def send_png(
        self,
        title: str,
        lines: list[str],
        badge: str = "INFO",
        accent: tuple[int, int, int] = (56, 189, 248),
    ) -> None:
        if not self.bot_token or not self.chat_ids:
            return
        png = self._render_png(title, lines, badge=badge, accent=accent)
        url = f"https://api.telegram.org/bot{self.bot_token}/sendPhoto"
        for cid in list(self.chat_ids):
            try:
                resp = requests.post(
                    url,
                    data={"chat_id": cid},
                    files={"photo": ("report.png", png, "image/png")},
                    timeout=15,
                )
                if resp.status_code == 403:
                    print(f"[Telegram] 403 on {cid}; dropping invalid target for session.", flush=True)
                    self.chat_ids.remove(cid)
                else:
                    resp.raise_for_status()
            except Exception as exc:
                print(f"[Telegram] send_png error on {cid}: {exc}", flush=True)

    def send_morning_report(
        self,
        date_str: str,
        ist_time: str,
        global_sentiment: str,
        watchlist: list[Any],
    ) -> None:
        lines = [f"Date: {date_str} | Time: {ist_time} IST", f"Global: {global_sentiment}"]
        lines.extend(f"• {w}" for w in (watchlist or [])[:5])
        self.send_png("MORNING BRIEF", lines, badge="OPEN", accent=(34, 197, 94))

    def send_trade_report(self, trade: dict[str, Any]) -> None:
        entry_time = trade.get("entry_time") or trade.get("ist_time") or "n/a"
        lines = [
            f"Stock: {trade.get('stock', '')} | Option: {trade.get('option', '')}",
            f"Taken Time: {entry_time} IST | Expiry: {trade.get('expiry', 'n/a')}",
            f"Entry: Rs.{trade.get('entry_price', 0)} | OI: {trade.get('oi', 0)} | Vol: {trade.get('volume', 0)}",
            f"Strategy: {trade.get('strategy', '')} | Risk: {trade.get('risk', '')}",
        ]
        self.send_png("PAPER TRADE OPENED", lines, badge="ENTRY", accent=(56, 189, 248))

    def send_exit_report(self, trade: dict[str, Any]) -> None:
        entry_time = trade.get("entry_time") or trade.get("ist_time") or "n/a"
        exit_time = trade.get("exit_time") or "n/a"
        lines = [
            f"Stock: {trade.get('stock', '')} | Option: {trade.get('option', '')}",
            f"Taken: {entry_time} IST | Exit: {exit_time} IST",
            f"Expiry: {trade.get('expiry', 'n/a')} | Exit Px: Rs.{trade.get('exit_price', 0)}",
            f"Gross: Rs.{trade.get('gross_pnl', 0)} | Charges: Rs.{trade.get('charges', 0)} (GST Rs.{trade.get('gst', 0)})",
            f"Net PnL: Rs.{trade.get('pnl', 0)} | Reason: {trade.get('exit_reason', '')}",
        ]
        self.send_png("PAPER TRADE CLOSED", lines, badge="EXIT", accent=(250, 204, 21))

    def send_eod_report(
        self,
        trades: int,
        max_trades: int,
        winning: int,
        loss: int,
        pnl: float,
        best_strategy: str,
        gross_pnl: float = 0.0,
        charges: float = 0.0,
        gst: float = 0.0,
    ) -> None:
        lines = [
            f"Trades: {trades}/{max_trades} | W: {winning} | L: {loss}",
            f"Gross: Rs.{gross_pnl} | Charges: Rs.{charges} (GST Rs.{gst})",
            f"Net PnL: Rs.{pnl} | Best Strategy: {best_strategy}",
        ]
        self.send_png("EOD SUMMARY", lines, badge="EOD", accent=(168, 85, 247))
