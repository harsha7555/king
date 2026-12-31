import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from king_bot.charges_bot import UpstoxChargesBot
from king_bot.config import KingConfig
from king_bot.database_analytics_bot import DatabaseAnalyticsBot
from king_bot.global_market_bot import GlobalMarketBot
from king_bot.greeks_analysis_bot import GreeksAnalysisBot
from king_bot.ist_timing_controller import ISTTimingController, SessionMode
from king_bot.news_intelligence_bot import NewsIntelligenceBot
from king_bot.nse_calendar_bot import NSECalendarBot
from king_bot.option_chain_bot import OptionChainBot
from king_bot.paper_trading_engine import PaperTradingEngine
from king_bot.risk_permission_bot import RiskPermissionBot
from king_bot.stock_scanner_bot import StockScannerBot
from king_bot.strategy_engine_bot import StrategyEngineBot
from king_bot.strike_selection_bot import StrikeSelectionBot
from king_bot.sudden_event_bot import SuddenEventBot
from king_bot.technical_analysis_bot import TechnicalAnalysisBot
from king_bot.telegram_reporting_bot import TelegramReportingBot
from king_bot.universe_loader_bot import UniverseLoaderBot
from king_bot.upstox_data_bot import UpstoxMarketDataBot

IST = ZoneInfo("Asia/Kolkata")
ZERO_LTP_ALERT_THRESHOLD = 2
ZERO_LTP_COOLDOWN_SECONDS = 600
SCAN_PING_INTERVAL_SECONDS = 900


def _log(msg: str) -> None:
    ts = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
    print(f"[{ts}] {msg}", flush=True)


class KingBot:
    def __init__(self, cfg: KingConfig):
        self.cfg = cfg
        self.timer = ISTTimingController()
        self.data_bot = UpstoxMarketDataBot(cfg.upstox_access_token)
        self.universe_loader = UniverseLoaderBot(cfg.upstox_access_token)
        self.cfg.fo_stocks = self.universe_loader.build_universe(
            base_map=cfg.fo_stocks,
            extra_symbols=cfg.nifty50_symbols,
            mode=cfg.universe_mode,
            max_symbols=cfg.max_scan_symbols,
        )
        self.calendar_bot = NSECalendarBot()
        self.news_bot = NewsIntelligenceBot()
        self.global_bot = GlobalMarketBot()
        self.scanner_bot = StockScannerBot(self.cfg.fo_stocks)
        self.ta_bot = TechnicalAnalysisBot()
        self.strategy_bot = StrategyEngineBot()
        self.sudden_bot = SuddenEventBot()
        self.option_chain_bot = OptionChainBot()
        self.greeks_bot = GreeksAnalysisBot()
        self.strike_bot = StrikeSelectionBot()
        self.risk_bot = RiskPermissionBot(cfg.paper_capital, cfg.max_trades_per_day)
        self.charges_bot = UpstoxChargesBot()
        self.paper_engine = PaperTradingEngine(cfg.paper_capital, charges_bot=self.charges_bot)
        extra_ids = [
            v.strip()
            for k in ("TELEGRAM_CHAT_ID", "TELEGRAM_GROUP_ID", "TELEGRAM_CHANNEL_ID")
            for v in (os.getenv(k, "") or "").split(",")
            if v.strip()
        ]
        self.telegram_bot = TelegramReportingBot(
            cfg.telegram_bot_token,
            cfg.telegram_chat_id,
            chat_ids=extra_ids or None,
        )
        self.db_bot = DatabaseAnalyticsBot(cfg.db_path)
        self._last_zero_ltp_alert_ts = 0.0
        self._last_scan_ping_ts = 0.0
        self._eod_sent_date: str | None = None

    def _eod_marker_path(self) -> str:
        return os.path.join(
            os.path.dirname(os.path.abspath(self.cfg.db_path)),
            "eod_report_sent.txt",
        )

    def _has_sent_eod_today(self, today_str: str) -> bool:
        if self._eod_sent_date == today_str:
            return True
        marker = self._eod_marker_path()
        if os.path.exists(marker):
            try:
                with open(marker, "r", encoding="utf-8") as f:
                    if f.read().strip() == today_str:
                        self._eod_sent_date = today_str
                        return True
            except OSError:
                return False
        return False

    def _mark_eod_sent_today(self, today_str: str) -> None:
        self._eod_sent_date = today_str
        marker = self._eod_marker_path()
        try:
            with open(marker, "w", encoding="utf-8") as f:
                f.write(today_str)
        except OSError as exc:
            _log(f"Warning: could not write EOD marker: {exc}")

    def _send_news_brief(self, now, news_items: list[dict]) -> None:
        titles = [
            (n.get("title") or "").strip()[:85]
            for n in (news_items or [])
            if (n.get("title") or "").strip()
        ][:6]
        if not titles:
            return
        lines = [f"Date: {now.strftime('%Y-%m-%d')} | {now.strftime('%H:%M:%S')} IST"]
        lines.extend(f"{i + 1}. {t}" for i, t in enumerate(titles))
        self.telegram_bot.send_png("KING BOT NEWS BRIEF", lines, badge="NEWS", accent=(250, 204, 21))

    def _send_zero_ltp_red_alert(self, now, affected: list[str]) -> None:
        now_ts = time.time()
        if (now_ts - self._last_zero_ltp_alert_ts) < ZERO_LTP_COOLDOWN_SECONDS:
            return
        self._last_zero_ltp_alert_ts = now_ts
        lines = [
            f"IST Time: {now.strftime('%H:%M:%S')}",
            "Severity: RED ALERT",
            "Reason: LTP IS 0 — PROGRAM ERROR (option chain / feed)",
            f"Affected Contracts ({len(affected)}):",
        ]
        lines.extend(f"• {item}" for item in affected[:5])
        self.telegram_bot.send_png("RED ALERT: LTP IS 0", lines, badge="ALERT", accent=(239, 68, 68))

    def _maybe_send_scan_ping(self, now, mode: SessionMode, summary_lines: list[str]) -> None:
        enabled = os.getenv("KING_TELEGRAM_LOG_PING", "0").strip().lower() in ("1", "true", "yes")
        if not enabled:
            return
        now_ts = time.time()
        if (now_ts - self._last_scan_ping_ts) < SCAN_PING_INTERVAL_SECONDS:
            return
        self._last_scan_ping_ts = now_ts
        lines = [
            f"Time: {now.strftime('%H:%M:%S')} IST | Mode: {mode.name}",
            f"Open: {len(self.paper_engine.open_positions)} | Closed: {len(self.paper_engine.closed_trades)}",
        ] + summary_lines[:4]
        self.telegram_bot.send_png("KING BOT SCAN LOG", lines, badge="SCAN", accent=(56, 189, 248))

    def _fetch_open_position_ltps(self, expiry_date: str) -> dict[str, float]:
        ltp_by_option: dict[str, float] = {}
        if not self.cfg.upstox_access_token:
            return ltp_by_option
        for pos in list(self.paper_engine.open_positions):
            sym = pos.get("stock") or pos.get("symbol")
            opt_label = pos.get("option") or pos.get("option_label") or ""
            inst_key = self.cfg.fo_stocks.get(sym)
            if not inst_key or not opt_label:
                continue
            eff_exp = pos.get("expiry") or self.data_bot.resolve_expiry(inst_key, expiry_date)
            chain_raw = self.data_bot.get_option_chain(inst_key, eff_exp)
            opt_type = "CE" if opt_label.endswith("CE") else "PE" if opt_label.endswith("PE") else "CE"
            parsed = self.option_chain_bot.parse_chain(chain_raw, opt_type)
            for row in parsed or []:
                row_label = f"{int(row['strike'])} {row['option_type']}"
                if row_label == opt_label:
                    ltp_val = float(row.get("ltp") or 0.0)
                    if ltp_val > 0.0:
                        ltp_by_option[opt_label] = ltp_val
                    break
        return ltp_by_option

    def _normalize_trade(
        self,
        trade: dict,
        now,
        symbol: str,
        option_label: str,
        strike_type: str,
        strategy: str,
        risk: str,
        expiry: str,
        oi: int,
        volume: int,
    ) -> dict:
        hms = now.strftime("%H:%M:%S")
        out = dict(trade or {})
        out.setdefault("ist_time", hms)
        out.setdefault("entry_time", out.get("ist_time") or hms)
        out.setdefault("exit_time", "")
        out.setdefault("stock", symbol)
        out.setdefault("symbol", symbol)
        out.setdefault("option", option_label)
        out.setdefault("option_label", option_label)
        out.setdefault("strike", strike_type)
        out.setdefault("strike_type", strike_type)
        out.setdefault("strategy", strategy)
        out.setdefault("risk", risk)
        out.setdefault("expiry", expiry)
        out.setdefault("oi", oi)
        out.setdefault("volume", volume)
        out.setdefault("status", "OPEN")
        return out

    def run_once(self, expiry_date: str) -> None:
        now = self.timer.now_ist()
        today_str = now.strftime("%Y-%m-%d")
        mode = self.timer.get_session(now)
        _log(
            f"Cycle start | mode={mode.name} | expiry={expiry_date} | "
            f"open={len(self.paper_engine.open_positions)} closed={len(self.paper_engine.closed_trades)}"
        )

        if mode == SessionMode.PRE_MARKET_INTEL:
            cal = self.calendar_bot.check(now.date())
            if cal["holiday"]:
                _log("NSE holiday; skipping pre-market intel.")
                return
            news_res = self.news_bot.analyze() or {}
            glob = self.global_bot.analyze()
            watchlist = self.scanner_bot.build_watchlist({})["top_watchlist"]
            self.telegram_bot.send_morning_report(
                date_str=today_str,
                ist_time=now.strftime("%H:%M:%S"),
                global_sentiment=glob["global_sentiment"],
                watchlist=watchlist,
            )
            self._send_news_brief(now, news_res.get("moneycontrol_news", []))
            return

        if mode == SessionMode.PRE_OPEN_ANALYSIS:
            _log("Pre-open gating; no paper entries.")
            return

        if mode == SessionMode.TRADING_SHUTDOWN:
            eod_ltps = self._fetch_open_position_ltps(expiry_date)
            squared = self.paper_engine.square_off_all(eod_ltps, reason="EOD_SQUAREOFF")
            _log(f"EOD shutdown | squared_off={len(squared)}")
            for closed_trade in squared:
                self.db_bot.record_trade(closed_trade)
                self.telegram_bot.send_exit_report(closed_trade)
            if not self._has_sent_eod_today(today_str):
                s = self.db_bot.daily_summary(today_str)
                self.telegram_bot.send_eod_report(
                    trades=s["trades"],
                    max_trades=self.cfg.max_trades_per_day,
                    winning=s["winning"],
                    loss=s["loss"],
                    pnl=s["pnl"],
                    best_strategy=s["best_strategy"],
                    gross_pnl=s["gross_pnl"],
                    charges=s["charges"],
                    gst=s["gst"],
                    trade_lines=s["trade_lines"],
                    closed_count=s["closed_count"],
                    open_count=s["open_count"],
                    date_str=today_str,
                )
                self._mark_eod_sent_today(today_str)
            return

        open_ltps = self._fetch_open_position_ltps(expiry_date)
        exits = self.paper_engine.evaluate_exits(open_ltps)
        if exits:
            exit_summary = [f"{t.get('stock')} {t.get('option')} ({t.get('exit_reason')})" for t in exits]
            _log(f"Exits triggered: {exit_summary}")
        for closed_trade in exits:
            self.db_bot.record_trade(closed_trade)
            self.telegram_bot.send_exit_report(closed_trade)

        trades_today = len(self.paper_engine.open_positions) + len(self.paper_engine.closed_trades)
        perm = self.risk_bot.check(mode, trades_today, self.cfg.allowed_instrument_type)
        _log(
            f"Risk check | trades_today={trades_today}/{self.cfg.max_trades_per_day} | "
            f"permission={perm['permission']} | risk={perm['risk']}"
        )
        if perm["permission"] in ("WAIT", "NEW TRADE BLOCKED", "BLOCKED"):
            return

        if not self.cfg.upstox_access_token:
            _log("SKIP ALL: UPSTOX_ACCESS_TOKEN missing.")
            return

        active = self.timer.active_strategies(mode)
        news_items = (self.news_bot.analyze() or {}).get("moneycontrol_news", [])
        headlines = [n["title"] for n in news_items if n.get("title")]
        ltp_map = self.data_bot.get_ltp_quotes(list(self.cfg.fo_stocks.values()))
        zero_ltp_contracts: list[str] = []
        scan_notes: list[str] = []

        for symbol, inst_key in self.cfg.fo_stocks.items():
            raw_candles = self.data_bot.get_intraday_candles(inst_key)
            ta_out = self.ta_bot.compute(raw_candles)
            if isinstance(ta_out, pd.DataFrame):
                df = ta_out
            elif isinstance(ta_out, list) and ta_out:
                df = pd.DataFrame(ta_out)
            else:
                df = pd.DataFrame()

            if df.empty:
                note = f"{symbol}: NO_CANDLES (skip)"
                _log(f"Scan -> {note}")
                scan_notes.append(note)
                continue

            signal = self.sudden_bot.detect(symbol, df, headlines) or self.strategy_bot.evaluate(symbol, df, active)
            if not signal:
                note = f"{symbol}: NO_SIGNAL"
                _log(f"Scan -> {note}")
                scan_notes.append(note)
                continue

            if signal["option_type"] not in self.cfg.allowed_option_types:
                note = f"{symbol}: SIGNAL_{signal['option_type']}_BLOCKED"
                _log(f"Scan -> {note}")
                scan_notes.append(note)
                continue

            eff_expiry = self.data_bot.resolve_expiry(inst_key, expiry_date)
            chain_raw = self.data_bot.get_option_chain(inst_key, eff_expiry)
            parsed = self.option_chain_bot.parse_chain(chain_raw, signal["option_type"])
            quote = ltp_map.get(inst_key, {}) if isinstance(ltp_map, dict) else {}
            spot = float(quote.get("last_price") or df["close"].iloc[-1])
            chosen = self.strike_bot.select(
                parsed,
                spot,
                signal["option_type"],
                preference="Slight ITM",
                min_ltp=self.cfg.min_ltp,
                min_volume=self.cfg.min_volume,
                min_oi=self.cfg.min_oi,
            )
            if not chosen:
                note = f"{symbol}: SIGNAL={signal['strategy']}({signal['option_type']}) exp={eff_expiry} spot={spot:.2f} -> NO_STRIKE"
                _log(f"Scan -> {note}")
                scan_notes.append(note)
                continue

            raw_ltp = chosen.get("ltp")
            try:
                entry_price = float(raw_ltp) if raw_ltp is not None else 0.0
            except (TypeError, ValueError):
                entry_price = 0.0

            oi_val = int(chosen.get("oi") or 0)
            vol_val = int(chosen.get("volume") or 0)
            row_exp = chosen.get("expiry") or eff_expiry
            option_label = f"{int(chosen['strike'])} {chosen['option_type']}"
            if entry_price <= 0.0:
                msg = f"{symbol} {option_label} exp={row_exp} (ltp={raw_ltp},oi={oi_val},vol={vol_val})"
                _log(f"Scan -> ZERO_LTP_SKIP: {msg}")
                scan_notes.append(f"{symbol}: ZERO_LTP {option_label}")
                zero_ltp_contracts.append(msg)
                continue

            _greeks = self.greeks_bot.evaluate(chosen)
            raw_trade = self.paper_engine.open_paper_trade(
                symbol=symbol,
                option_label=option_label,
                strike_type="Slight ITM",
                strategy=signal["strategy"],
                risk=perm["risk"],
                entry_price=entry_price,
                qty=1,
                expiry=row_exp,
                oi=oi_val,
                volume=vol_val,
            )
            trade = self._normalize_trade(
                raw_trade,
                now=now,
                symbol=symbol,
                option_label=option_label,
                strike_type="Slight ITM",
                strategy=signal["strategy"],
                risk=perm["risk"],
                expiry=row_exp,
                oi=oi_val,
                volume=vol_val,
            )
            _log(
                f"TRADE OPENED -> {symbol} {option_label} exp={row_exp} @ Rs.{entry_price} "
                f"| oi={oi_val} vol={vol_val} | strategy={signal['strategy']}"
            )
            scan_notes.append(f"{symbol}: OPENED {option_label} @ {entry_price}")
            self.db_bot.record_trade(trade)
            self.telegram_bot.send_trade_report(trade)

        if len(zero_ltp_contracts) >= ZERO_LTP_ALERT_THRESHOLD:
            self._send_zero_ltp_red_alert(now, zero_ltp_contracts)

        self._maybe_send_scan_ping(now, mode, scan_notes)

    def run_until_eod(self, expiry_date: str, interval_seconds: int = 60) -> None:
        while True:
            now = datetime.now(IST)
            today_str = now.strftime("%Y-%m-%d")
            cal = self.calendar_bot.check(now.date())
            if cal.get("holiday"):
                _log(f"NSE holiday on {now.date()}; exiting loop.")
                return

            mode = self.timer.get_session(now)
            if mode == SessionMode.TRADING_SHUTDOWN and now.hour >= 15 and now.minute >= 30:
                if not self._has_sent_eod_today(today_str):
                    self.run_once(expiry_date=expiry_date)
                _log("EOD reached; stopping continuous loop.")
                return

            try:
                self.run_once(expiry_date=expiry_date)
            except Exception as exc:
                _log(f"Loop error: {exc}")

            time.sleep(max(10, int(interval_seconds)))


if __name__ == "__main__":
    cfg = KingConfig()
    bot = KingBot(cfg)
    continuous = os.getenv("KING_CONTINUOUS", "1").strip().lower() in ("1", "true", "yes")
    interval_sec = int(os.getenv("KING_LOOP_SECONDS", "60"))
    _log(
        f"Starting KingBot | continuous={continuous} | interval={interval_sec}s | "
        f"stocks={list(cfg.fo_stocks.keys())}"
    )
    if continuous:
        bot.run_until_eod(expiry_date=cfg.expiry_date, interval_seconds=interval_sec)
    else:
        bot.run_once(expiry_date=cfg.expiry_date)
