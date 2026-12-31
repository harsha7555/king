import io
import textwrap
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
    def __init__(self, bot_token: str, primary_chat_id: str, chat_ids: list[str] | None = None):
        self.bot_token = (bot_token or "").strip()
        bot_user_id = self.bot_token.split(":", 1)[0].strip() if ":" in self.bot_token else ""
        raw_targets: list[str] = []
        for item in [primary_chat_id] + list(chat_ids or []):
            for part in str(item or "").split(","):
                cid = part.strip()
                if cid:
                    raw_targets.append(cid)
        cleaned: list[str] = []
        for cid in raw_targets:
            if cid == bot_user_id or cid in cleaned:
                continue
            cleaned.append(cid)
        self.chat_ids = cleaned
        self._header_font = _load_font(26, bold=True)
        self._body_font = _load_font(22, bold=False)
        self._sent_entry_ids: set[str] = set()
        self._sent_exit_ids: set[str] = set()

    def _render_png(
        self,
        title: str,
        lines: list[str],
        badge: str = "INFO",
        accent: tuple[int, int, int] = (56, 189, 248),
    ) -> bytes:
        width = 960
        pad_x = 44
        line_h = 36
        wrapped_lines: list[str] = []
        for raw in lines or []:
            wrapped_lines.extend(textwrap.wrap(str(raw), width=68) or [""])
        wrapped_lines = wrapped_lines[:11]
        header_h = 68
        height = max(220, header_h + 24 + len(wrapped_lines) * line_h + 20)
        img = Image.new("RGB", (width, height), (15, 23, 42))
        draw = ImageDraw.Draw(img)
        draw.rectangle([0, 0, width, header_h], fill=accent)
        draw.text((pad_x, 20), f"[{badge}] {title}", fill=(15, 23, 42), font=self._header_font)
        y = header_h + 22
        for line in wrapped_lines:
            draw.text((pad_x, y), line, fill=(226, 232, 240), font=self._body_font)
            y += line_h
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    def _send_text_fallback(self, cid: str, text: str) -> None:
        if not self.bot_token:
            return
        try:
            requests.post(
                f"https://api.telegram.org/bot{self.bot_token}/sendMessage",
                data={"chat_id": cid, "text": text[:4000]},
                timeout=15,
            )
        except Exception as exc:
            print(f"[Telegram] fallback text error on {cid}: {exc}", flush=True)

    def send_png(
        self,
        title: str,
        lines: list[str],
        badge: str = "INFO",
        accent: tuple[int, int, int] = (56, 189, 248),
    ) -> None:
        if not self.bot_token or not self.chat_ids:
            print("[Telegram] Missing bot_token or chat_ids; skipping send.", flush=True)
            return
        png = self._render_png(title, lines, badge=badge, accent=accent)
        url = f"https://api.telegram.org/bot{self.bot_token}/sendPhoto"
        caption = f"[{badge}] {title}"
        for cid in list(self.chat_ids):
            try:
                resp = requests.post(
                    url,
                    data={"chat_id": cid, "caption": caption},
                    files={"photo": ("report.png", png, "image/png")},
                    timeout=20,
                )
                if resp.status_code == 403:
                    print(f"[Telegram] 403 forbidden on {cid}; removing target.", flush=True)
                    self.chat_ids.remove(cid)
                elif resp.status_code >= 400:
                    print(f"[Telegram] sendPhoto {resp.status_code} on {cid}: {resp.text[:200]}", flush=True)
                    self._send_text_fallback(cid, caption + "\n" + "\n".join(lines[:6]))
            except Exception as exc:
                print(f"[Telegram] send_png error on {cid}: {exc}", flush=True)
                self._send_text_fallback(cid, caption + "\n" + "\n".join(lines[:6]))

    def send_morning_report(
        self,
        date_str: str,
        ist_time: str,
        global_sentiment: str,
        watchlist: list[Any],
        capital: float = 100000.0,
        heatmap_note: str = "",
    ) -> None:
        lines = [
            f"Date: {date_str} | {ist_time} IST | Cap: Rs.{capital:,.2f}",
            f"Global: {global_sentiment}",
        ]
        if heatmap_note:
            lines.append(f"HeatMap: {heatmap_note}")
        lines.extend(f"• {w}" for w in (watchlist or [])[:5])
        self.send_png("MORNING BRIEF", lines, badge="OPEN", accent=(34, 197, 94))

    def send_trade_report(
        self,
        trade: dict[str, Any],
        capital: float = 100000.0,
        capital_left: float | None = None,
        allow_duplicate: bool = False,
    ) -> None:
        trade_id = str(trade.get("id") or "").strip()
        if trade_id and not allow_duplicate and trade_id in self._sent_entry_ids:
            return
        entry_time = trade.get("entry_time") or trade.get("ist_time") or "n/a"
        used = float(
            trade.get("used_capital") or (float(trade.get("entry_price") or 0.0) * int(trade.get("qty") or 1))
        )
        left = capital - used if capital_left is None else capital_left
        lines = [
            f"Stock: {trade.get('stock', '')} | Option: {trade.get('option', '')} | Qty: {trade.get('qty', 1)}",
            f"Taken: {entry_time} IST | Expiry: {trade.get('expiry', 'n/a')}",
            f"Entry: Rs.{trade.get('entry_price', 0)} | Used: Rs.{used:,.2f} | Left: Rs.{left:,.2f}",
            f"Gate: {trade.get('gate_note', 'ELIGIBLE')} | {trade.get('strategy', '')}",
        ]
        self.send_png("PAPER TRADE OPENED", lines, badge="ENTRY", accent=(56, 189, 248))
        if trade_id:
            self._sent_entry_ids.add(trade_id)

    def send_exit_report(
        self,
        trade: dict[str, Any],
        capital: float = 100000.0,
        allow_duplicate: bool = False,
    ) -> None:
        trade_id = str(trade.get("id") or "").strip()
        if trade_id and not allow_duplicate and trade_id in self._sent_exit_ids:
            return
        entry_time = trade.get("entry_time") or trade.get("ist_time") or "n/a"
        exit_time = trade.get("exit_time") or "n/a"
        used = float(
            trade.get("used_capital") or (float(trade.get("entry_price") or 0.0) * int(trade.get("qty") or 1))
        )
        lines = [
            f"Stock: {trade.get('stock', '')} | Option: {trade.get('option', '')}",
            f"Taken: {entry_time} IST | Exit: {exit_time} IST",
            f"Cap: Rs.{capital:,.2f} | Used: Rs.{used:,.2f} | Exit: Rs.{trade.get('exit_price', 0)}",
            f"Gross: Rs.{trade.get('gross_pnl', 0)} | Charges: Rs.{trade.get('charges', 0)} (GST Rs.{trade.get('gst', 0)})",
            f"Net PnL: Rs.{trade.get('pnl', 0)} | Reason: {trade.get('exit_reason', '')}",
        ]
        self.send_png("PAPER TRADE CLOSED", lines, badge="EXIT", accent=(250, 204, 21))
        if trade_id:
            self._sent_exit_ids.add(trade_id)

    def send_pnl_snapshot(
        self,
        label: str,
        date_str: str,
        ist_time: str,
        open_count: int,
        closed_count: int,
        gross_pnl: float,
        charges: float,
        gst: float,
        net_pnl: float,
        capital: float = 100000.0,
        used_capital: float = 0.0,
    ) -> None:
        lines = [
            f"Date: {date_str} | {ist_time} IST | Cap: Rs.{capital:,.2f} | Used: Rs.{used_capital:,.2f}",
            f"Open: {open_count} | Closed: {closed_count}",
            f"Gross: Rs.{gross_pnl:.2f} | Charges: Rs.{charges:.2f} (GST Rs.{gst:.2f})",
            f"Net P&L: Rs.{net_pnl:.2f}",
        ]
        self.send_png(f"P&L SNAPSHOT ({label})", lines, badge="PNL", accent=(34, 197, 94))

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
        trade_lines: list[str] | None = None,
        closed_count: int = 0,
        open_count: int = 0,
        date_str: str = "",
        capital: float = 100000.0,
    ) -> None:
        summary_lines = [
            f"Date: {date_str or 'EOD'} | Cap: Rs.{capital:,.2f} | Taken: {trades}/{max_trades} (Cl:{closed_count} Op:{open_count})",
            f"W: {winning} | L: {loss} | Best: {best_strategy}",
            f"Gross: Rs.{gross_pnl:.2f} | Charges: Rs.{charges:.2f} (GST Rs.{gst:.2f})",
            f"FINAL NET P&L: Rs.{pnl:.2f}",
        ]
        all_trades = list(trade_lines or [])
        if not all_trades:
            self.send_png("EOD FINAL REPORT", summary_lines, badge="EOD", accent=(168, 85, 247))
            return
        chunks = [all_trades[i : i + 6] for i in range(0, len(all_trades), 6)]
        self.send_png("EOD FINAL P&L", summary_lines + chunks[0], badge="EOD", accent=(168, 85, 247))
        for idx, chunk in enumerate(chunks[1:], start=2):
            self.send_png(f"EOD TRADES ({idx}/{len(chunks)})", chunk, badge="EOD", accent=(168, 85, 247))
