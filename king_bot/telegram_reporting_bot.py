import io
import os
import textwrap
from typing import Iterable, Optional
from PIL import Image, ImageDraw, ImageFont
import requests


class TelegramReportingBot:
    def __init__(
        self,
        bot_token: str,
        chat_id: str,
        chat_ids: Optional[Iterable[str]] = None,
        timeout: int = 15,
    ):
        self.bot_token = (bot_token or "").strip()
        self.timeout = timeout
        self.thread_id = (os.getenv("TELEGRAM_MESSAGE_THREAD_ID", "") or "").strip()
        self.chat_ids: list[str] = []

        raw_targets: list[str] = []
        if chat_ids:
            for item in chat_ids:
                for part in str(item or "").split(","):
                    cid = part.strip()
                    if cid:
                        raw_targets.append(cid)
        if chat_id:
            for part in str(chat_id or "").split(","):
                cid = part.strip()
                if cid:
                    raw_targets.append(cid)

        bot_user_id = self.bot_token.split(":", 1)[0].strip() if ":" in self.bot_token else ""
        for cid in raw_targets:
            if bot_user_id and cid == bot_user_id:
                print(f"[Telegram] Skipping bot user ID as chat target: {cid}", flush=True)
                continue
            if cid not in self.chat_ids:
                self.chat_ids.append(cid)

        self.chat_id = self.chat_ids[0] if self.chat_ids else ""

    @staticmethod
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
            if os.path.exists(path):
                try:
                    return ImageFont.truetype(path, size=size)
                except OSError:
                    pass
        return ImageFont.load_default()

    def _render_card_png(
        self,
        title: str,
        lines: list[str],
        badge: str = "INFO",
        accent: tuple[int, int, int] = (56, 189, 248),
    ) -> bytes:
        # Mobile-friendly portrait/near-square ratio so Telegram doesn't crop edges.
        width = 720
        pad_x = 36
        row_h = 40
        wrapped_lines: list[str] = []
        for raw in lines:
            chunks = textwrap.wrap(str(raw), width=36) or [""]
            wrapped_lines.extend(chunks)

        header_h = 128
        footer_h = 48
        height = max(560, header_h + len(wrapped_lines) * row_h + footer_h)

        img = Image.new("RGB", (width, height), (15, 23, 42))
        draw = ImageDraw.Draw(img)

        # Top accent bar & outer subtle border
        draw.rectangle([0, 0, width, 12], fill=accent)
        draw.rectangle([12, 24, width - 12, height - 18], outline=(30, 41, 59), width=2)

        # Badge pill
        badge_text = badge[:10].upper()
        badge_font = self._load_font(22, bold=True)
        draw.rounded_rectangle([pad_x, 42, pad_x + 140, 82], radius=8, fill=accent)
        draw.text((pad_x + 18, 50), badge_text, fill=(15, 23, 42), font=badge_font)

        # Title (wrapped cleanly below badge if long)
        title_font = self._load_font(28, bold=True)
        draw.text((pad_x + 160, 46), title[:26], fill=(248, 250, 252), font=title_font)

        # Divider line
        draw.line([(pad_x, 102), (width - pad_x, 102)], fill=(51, 65, 85), width=2)

        # Body lines
        body_font = self._load_font(24, bold=False)
        y = 124
        for line in wrapped_lines:
            color = (226, 232, 240)
            upper = line.upper()
            if "PROFIT" in upper or "WIN" in upper or "+RS." in upper or "+₹" in upper:
                color = (74, 222, 128)
            elif "LOSS" in upper or "RED ALERT" in upper or "ERROR" in upper:
                color = (248, 113, 113)
            draw.text((pad_x, y), line, fill=color, font=body_font)
            y += row_h

        # Footer brand line
        footer_font = self._load_font(18, bold=False)
        draw.text((pad_x, height - 42), "KING BOT • Paper Trading • IST", fill=(100, 116, 139), font=footer_font)

        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        return buf.getvalue()

    def _post_text_fallback(self, cid: str, text: str) -> bool:
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        payload: dict[str, str] = {"chat_id": cid, "text": text[:4000]}
        if self.thread_id:
            payload["message_thread_id"] = self.thread_id
        try:
            r = requests.post(url, data=payload, timeout=self.timeout)
            if r.ok:
                print(f"[Telegram] Text fallback sent to {cid}", flush=True)
                return True
            print(f"[Telegram] sendMessage failed ({cid}) HTTP {r.status_code}: {r.text[:240]}", flush=True)
            return False
        except Exception as exc:
            print(f"[Telegram] sendMessage exception ({cid}): {exc}", flush=True)
            return False

    def send_png(
        self,
        title: str,
        lines: list[str],
        badge: str = "INFO",
        accent: tuple[int, int, int] = (56, 189, 248),
    ) -> bool:
        if not self.bot_token or not self.chat_ids:
            print(
                f"[Telegram] Missing token/targets (token={bool(self.bot_token)}, targets={len(self.chat_ids)}).",
                flush=True,
            )
            return False

        png_bytes = self._render_card_png(title, lines, badge=badge, accent=accent)
        url = f"https://api.telegram.org/bot{self.bot_token}/sendPhoto"
        any_ok = False
        caption = f"{title}\n" + "\n".join(lines[:6])

        for cid in list(self.chat_ids):
            data: dict[str, str] = {"chat_id": cid, "caption": caption[:950]}
            if self.thread_id:
                data["message_thread_id"] = self.thread_id
            files = {"photo": ("king_card.png", io.BytesIO(png_bytes), "image/png")}
            try:
                resp = requests.post(url, data=data, files=files, timeout=self.timeout)
                if resp.ok:
                    print(f"[Telegram] PNG sent to {cid} ({badge})", flush=True)
                    any_ok = True
                    continue
                print(f"[Telegram] sendPhoto failed ({cid}) HTTP {resp.status_code}: {resp.text[:240]}", flush=True)
                if self._post_text_fallback(cid, caption):
                    any_ok = True
            except Exception as exc:
                print(f"[Telegram] sendPhoto exception ({cid}): {exc}", flush=True)
                if self._post_text_fallback(cid, caption):
                    any_ok = True
        return any_ok

    def send_morning_report(
        self,
        date_str: str,
        time_str: str,
        global_sentiment: str,
        watchlist: list[str],
        capital: float = 100000.0,
        heatmap_note: str = "",
    ) -> bool:
        lines = [
            f"Date: {date_str} | {time_str} IST",
            f"Capital: Rs.{capital:,.2f}",
            f"Global Sentiment: {global_sentiment}",
            f"Watchlist: {', '.join(watchlist[:8]) or 'NIFTY50'}",
        ]
        if heatmap_note:
            lines.append(f"NSE Movers: {heatmap_note}")
        return self.send_png("MORNING BRIEF", lines, badge="MORNING", accent=(56, 189, 248))

    def send_trade_report(self, trade: dict, capital: float = 100000.0, capital_left: float = 0.0) -> bool:
        lines = [
            f"Time: {trade.get('ist_time', '')} IST",
            f"Contract: {trade.get('stock', '')} {trade.get('option', '')}",
            f"Strategy: {trade.get('strategy', '')}",
            f"Expiry: {trade.get('expiry', '')}",
            f"Entry: Rs.{float(trade.get('entry_price') or 0):.2f} | Qty: {trade.get('qty', 0)}",
            f"Used: Rs.{float(trade.get('used_capital') or 0):,.2f}",
            f"Left: Rs.{float(capital_left or 0):,.2f}",
            f"Cap Base: Rs.{capital:,.2f}",
            f"Gate: {trade.get('gate_note', 'OK')}",
        ]
        return self.send_png("PAPER ENTRY", lines, badge="ENTRY", accent=(34, 197, 94))

    def send_exit_report(self, trade: dict, capital: float = 100000.0) -> bool:
        pnl = float(trade.get("net_pnl") or trade.get("pnl") or 0.0)
        lines = [
            f"Time: {trade.get('exit_time') or trade.get('ist_time', '')} IST",
            f"Contract: {trade.get('stock', '')} {trade.get('option', '')}",
            f"Reason: {trade.get('exit_reason', 'EXIT')}",
            f"Net P&L: Rs.{pnl:+,.2f}",
            f"Charges: Rs.{float(trade.get('charges') or 0):.2f}",
            f"Cap Base: Rs.{capital:,.2f}",
        ]
        return self.send_png("PAPER EXIT", lines, badge="EXIT", accent=(251, 146, 60))

    def send_pnl_snapshot(
        self,
        label: str,
        date_str: str,
        time_str: str,
        open_count: int,
        closed_count: int,
        gross_pnl: float,
        charges: float,
        gst: float,
        pnl: float,
        capital: float = 100000.0,
        used_capital: float = 0.0,
    ) -> bool:
        lines = [
            f"{label} | {date_str} {time_str} IST",
            f"Open: {open_count} | Closed: {closed_count}",
            f"Used: Rs.{used_capital:,.2f}",
            f"Gross: Rs.{gross_pnl:+,.2f}",
            f"Charges: Rs.{charges:.2f} | GST: Rs.{gst:.2f}",
            f"Net P&L: Rs.{pnl:+,.2f}",
            f"Cap: Rs.{capital:,.2f}",
        ]
        return self.send_png("P&L SNAPSHOT", lines, badge="PNL", accent=(168, 85, 247))

    def send_eod_report(
        self,
        trades: int,
        max_trades: int,
        winning: int,
        loss: int,
        pnl: float,
        best_strategy: str,
        gross_pnl: float,
        charges: float,
        gst: float,
        trade_lines: list[str],
        closed_count: int,
        open_count: int,
        date_str: str,
        capital: float = 100000.0,
    ) -> bool:
        lines = [
            f"Date: {date_str}",
            f"Trades: {trades}/{max_trades} (W:{winning} / L:{loss})",
            f"Closed: {closed_count} | Open: {open_count}",
            f"Best: {best_strategy or 'N/A'}",
            f"Gross: Rs.{gross_pnl:+,.2f}",
            f"Charges: Rs.{charges:.2f} | GST: Rs.{gst:.2f}",
            f"Net P&L: Rs.{pnl:+,.2f}",
            f"Cap: Rs.{capital:,.2f}",
        ] + [f"• {x}" for x in (trade_lines or [])[:5]]
        return self.send_png("EOD REPORT", lines, badge="EOD", accent=(59, 130, 246))
