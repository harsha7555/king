import os
import time
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd

from king_bot.charges_bot import UpstoxChargesBot
from king_bot.config import KingConfig
from king_bot.database_analytics_bot import DatabaseAnalyticsBot
from king_bot.eligibility_gate_bot import EligibilityGateBot
from king_bot.global_market_bot import GlobalMarketBot
from king_bot.greeks_analysis_bot import GreeksAnalysisBot
from king_bot.historical_context_bot import HistoricalContextBot
from king_bot.ist_timing_controller import ISTTimingController, SessionMode
from king_bot.news_intelligence_bot import NewsIntelligenceBot
from king_bot.nse_calendar_bot import NSECalendarBot
from king_bot.nse_heatmap_bot import NSEHeatMapBot
from king_bot.option_chain_bot import OptionChainBot
from king_bot.paper_trading_engine import PaperTradingEngine
from king_bot.position_sizing_bot import PositionSizingBot
from king_bot.risk_permission_bot import RiskPermissionBot
from king_bot.stock_scanner_bot import StockScannerBot
from king_bot.strategy_engine_bot import StrategyEngineBot
from king_bot.strike_selection_bot import StrikeSelectionBot
from king_bot.sudden_event_bot import SuddenEventBot
from king_bot.technical_analysis_bot import TechnicalAnalysisBot
from king_bot.telegram_reporting_bot import TelegramReportingBot
from king_bot.universe_loader_bot import MIDCAP_FO_KEYS, UniverseLoaderBot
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
        max_sym = max(int(getattr(cfg, "max_scan_symbols", 32) or 32), 28)
        self.cfg.fo_stocks = self.universe_loader.build_universe(
            base_map=cfg.fo_stocks,
            extra_symbols=cfg.nifty50_symbols,
            mode=cfg.universe_mode,
            max_symbols=max_sym,
        )
        self.calendar_bot = NSECalendarBot()
        self.heatmap_bot = NSEHeatMapBot()
        self.history_bot = HistoricalContextBot(self.data_bot)
        self.eligibility_bot = EligibilityGateBot()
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
        self.sizing_bot = PositionSizingBot(cfg.paper_capital)
        self.paper_engine = PaperTradingEngine(cfg.paper_capital, charges_bot=self.charges_bot)

        extra_ids: list[str] = []
        for key in ("TELEGRAM_CHAT_ID", "TELEGRAM_GROUP_ID", "TELEGRAM_CHANNEL_ID"):
            for part in (os.getenv(key, "") or "").split(","):
                cid = part.strip()
                if cid and cid not in extra_ids:
                    extra_ids.append(cid)

        token = (cfg.telegram_bot_token or os.getenv("TELEGRAM_BOT_TOKEN", "")).strip()
        primary_cid = (
            cfg.telegram_chat_id or os.getenv("TELEGRAM_CHAT_ID", "") or os.getenv("TELEGRAM_GROUP_ID", "")
        ).strip()
        self.telegram_bot = TelegramReportingBot(token, primary_cid, chat_ids=extra_ids or None)
        _log(f"Telegram targets configured: {self.telegram_bot.chat_ids}")

        os.makedirs(os.path.dirname(os.path.abspath(cfg.db_path)), exist_ok=True)
        self.db_bot = DatabaseAnalyticsBot(cfg.db_path)
        self._last_zero_ltp_alert_ts = 0.0
        self._last_scan_ping_ts = 0.0
        self._eod_sent_date: str | None = None
        self._startup_ping_sent_date: str | None = None
        self._gate_date: str | None = None
        self.session_polls = 0
        self.session_gate_counts: Counter[str] = Counter()

    def _reset_gate_tally_if_new_day(self, today_str: str) -> None:
        if self._gate_date != today_str:
            self._gate_date = today_str
            self.session_polls = 0
            self.session_gate_counts = Counter()

    def _gate_summary_str(self, top_n: int = 5) -> str:
        if not self.session_gate_counts:
            return f"polls={self.session_polls} (none)"
        parts = ", ".join(f"{k}={v}" for k, v in self.session_gate_counts.most_common(top_n))
        return f"polls={self.session_polls} | {parts}"

    def _day_marker_path(self, name: str) -> str:
        return os.path.join(os.path.dirname(os.path.abspath(self.cfg.db_path)), name)

    def _has_marker_today(self, name: str, today_str: str) -> bool:
        path = self._day_marker_path(name)
        if not os.path.exists(path):
            return False
        try:
            with open(path, "r", encoding="utf-8") as f:
                return f.read().strip() == today_str
        except OSError:
            return False

    def _write_marker_today(self, name: str, today_str: str) -> None:
        path = self._day_marker_path(name)
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(today_str)
        except OSError as exc:
            _log(f"Warning: could not write marker {name}: {exc}")

    def _send_news_brief(self, now, news_items: list[dict]) -> None:
        titles = [(n.get("title") or "").strip()[:85] for n in (news_items or []) if (n.get("title") or "").strip()][:6]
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
            f"IST Time: {now.strftime('%H:%M:%S')} | Cap: Rs.{self.cfg.paper_capital:,.2f}",
            "Severity: RED ALERT",
            "Reason: LTP IS 0 — PROGRAM ERROR (option chain / feed)",
            f"Affected Contracts ({len(affected)}):",
        ] + [f"• {item}" for item in affected[:5]]
        self.telegram_bot.send_png("RED ALERT: LTP IS 0", lines, badge="ALERT", accent=(239, 68, 68))

    def _maybe_send_scan_ping(self, now, mode: SessionMode, summary_lines: list[str]) -> None:
        enabled = os.getenv("KING_TELEGRAM_LOG_PING", "1").strip().lower() in ("1", "true", "yes")
        if not enabled or (time.time() - self._last_scan_ping_ts) < SCAN_PING_INTERVAL_SECONDS:
            return
        self._last_scan_ping_ts = time.time()
        lines = [f"Time: {now.strftime('%H:%M:%S')} IST | Mode: {mode.name}"] + summary_lines[:4]
        self.telegram_bot.send_png("KING BOT SCAN LOG", lines, badge="SCAN", accent=(56, 189, 248))

    def _fetch_open_position_ltps(self, expiry_date: str = "") -> dict[str, float]:
        ltp_by_option: dict[str, float] = {}
        if not self.cfg.upstox_access_token:
            return ltp_by_option
        for pos in list(self.paper_engine.open_positions):
            sym = pos.get("stock") or pos.get("symbol")
            opt_label = pos.get("option") or pos.get("option_label") or ""
            inst_key = self.cfg.fo_stocks.get(sym)
            if not inst_key or not opt_label:
                continue
            exp_meta = self.data_bot.resolve_expiry_meta(inst_key, preferred_expiry=pos.get("expiry") or expiry_date)
            chain_raw = self.data_bot.get_option_chain(inst_key, exp_meta["expiry"])
            opt_type = "CE" if opt_label.endswith("CE") else "PE"
            for row in self.option_chain_bot.parse_chain(chain_raw, opt_type) or []:
                if f"{int(row['strike'])} {row['option_type']}" == opt_label:
                    val = float(row.get("ltp") or 0.0)
                    if val > 0.0:
                        ltp_by_option[opt_label] = val
                    break
        return ltp_by_option

    def run_once(self, expiry_date: str = "") -> None:
        now = self.timer.now_ist()
        today_str = now.strftime("%Y-%m-%d")
        self._reset_gate_tally_if_new_day(today_str)
        mode = self.timer.get_session(now)

        if self._startup_ping_sent_date != today_str:
            self._startup_ping_sent_date = today_str
            _log(f"Session start | mode={mode.name} | targets={len(self.telegram_bot.chat_ids)}")
            if os.getenv("KING_TELEGRAM_STARTUP_PING", "1").strip().lower() in ("1", "true", "yes"):
                self.telegram_bot.send_png(
                    "KING BOT ONLINE",
                    [
                        f"Date: {today_str} | {now.strftime('%H:%M:%S')} IST",
                        f"Mode: {mode.name} | Symbols: {len(self.cfg.fo_stocks)}",
                        f"Targets: {len(self.telegram_bot.chat_ids)} | Cap: Rs.{self.cfg.paper_capital:,.2f}",
                    ],
                    badge="LIVE",
                    accent=(34, 197, 94),
                )

        if mode == SessionMode.PRE_MARKET_INTEL:
            if self.calendar_bot.check(now.date())["holiday"]:
                return
            if not self._has_marker_today("morning_report_sent.txt", today_str):
                news_res = self.news_bot.analyze() or {}
                glob = self.global_bot.analyze()
                watchlist = self.scanner_bot.build_watchlist({})["top_watchlist"]
                hm = self.heatmap_bot.fetch_nse_movers()
                hm_note = ", ".join(f"{x['symbol']}{x['pChange']:+.1f}%" for x in (hm.get("gainers") or [])[:3])
                self.telegram_bot.send_morning_report(
                    today_str,
                    now.strftime("%H:%M:%S"),
                    glob["global_sentiment"],
                    watchlist,
                    capital=self.cfg.paper_capital,
                    heatmap_note=hm_note,
                )
                self._send_news_brief(now, news_res.get("moneycontrol_news", []))
                self._write_marker_today("morning_report_sent.txt", today_str)
            return

        if mode == SessionMode.PRE_OPEN_ANALYSIS:
            return

        if mode == SessionMode.TRADING_SHUTDOWN:
            eod_ltps = self._fetch_open_position_ltps()
            for closed_trade in self.paper_engine.square_off_all(eod_ltps, reason="EOD_SQUAREOFF"):
                self.db_bot.record_trade(closed_trade)
                self.telegram_bot.send_exit_report(closed_trade, capital=self.cfg.paper_capital)
            gate_summary = self._gate_summary_str()
            _log(f"[GATE-SUMMARY] {today_str} | {gate_summary}")
            if self._eod_sent_date != today_str and not self._has_marker_today("eod_report_sent.txt", today_str):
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
                    capital=self.cfg.paper_capital,
                    gate_summary=gate_summary,
                )
                self._eod_sent_date = today_str
                self._write_marker_today("eod_report_sent.txt", today_str)
            return

        open_ltps = self._fetch_open_position_ltps()
        for closed_trade in self.paper_engine.evaluate_exits(open_ltps):
            self.db_bot.record_trade(closed_trade)
            self.telegram_bot.send_exit_report(closed_trade, capital=self.cfg.paper_capital)

        if now.hour == 12 and 30 <= now.minute <= 35 and not self._has_marker_today("midday_pnl_sent.txt", today_str):
            s = self.db_bot.daily_summary(today_str)
            self.telegram_bot.send_pnl_snapshot(
                "12:30 IST",
                today_str,
                now.strftime("%H:%M:%S"),
                s["open_count"],
                s["closed_count"],
                s["gross_pnl"],
                s["charges"],
                s["gst"],
                s["pnl"],
                capital=self.cfg.paper_capital,
                used_capital=s["used_capital"],
            )
            self._write_marker_today("midday_pnl_sent.txt", today_str)

        trades_today = len(self.paper_engine.open_positions) + len(self.paper_engine.closed_trades)
        perm = self.risk_bot.check(mode, trades_today, self.cfg.allowed_instrument_type)
        if perm["permission"] in ("WAIT", "NEW TRADE BLOCKED", "BLOCKED") or not self.cfg.upstox_access_token:
            code = "NO_TOKEN" if not self.cfg.upstox_access_token else f"RISK_{perm['permission'].replace(' ', '_')}"
            self.session_gate_counts[code] += 1
            _log(f"Skip entry scan | permission={perm['permission']} | has_token={bool(self.cfg.upstox_access_token)}")
            return

        active = self.timer.active_strategies(mode)
        news_items = (self.news_bot.analyze() or {}).get("moneycontrol_news", [])
        headlines = [n["title"] for n in news_items if n.get("title")]
        ltp_map = self.data_bot.get_ltp_quotes(list(self.cfg.fo_stocks.values()))
        ranked_stocks, heatmap_pct = self.heatmap_bot.rank_symbols(
            self.cfg.fo_stocks,
            ltp_map=ltp_map,
            top_n=len(self.cfg.fo_stocks),
        )

        reason_cutoff = (os.getenv("KING_REASON_TAGS_AFTER_IST", "12:30") or "12:30").strip()
        show_reason_tags = now.strftime("%H:%M") >= reason_cutoff
        midcap_chain_cap = max(1, int(os.getenv("KING_MIDCAP_CHAIN_CAP", "3") or "3"))
        midcap_chains_used = 0

        zero_ltp_contracts: list[str] = []
        scan_notes: list[str] = []
        reason_counts: Counter[str] = Counter()

        for symbol, inst_key in ranked_stocks:
            self.session_polls += 1
            is_midcap = symbol in MIDCAP_FO_KEYS
            raw_candles = self.data_bot.get_intraday_candles(inst_key)
            src_tag = "LIVE"
            ta_out = self.ta_bot.compute(raw_candles)
            df = ta_out if isinstance(ta_out, pd.DataFrame) else pd.DataFrame(ta_out or [])
            hist_ctx = self.history_bot.get_context(symbol, inst_key, fallback_df=df)
            if df.empty and not hist_ctx["seed_df"].empty:
                df = self.ta_bot.compute(hist_ctx["seed_df"].to_dict("records"))
                df = df if isinstance(df, pd.DataFrame) else pd.DataFrame(df or [])
                src_tag = "SEED"
            if df.empty:
                reason_counts["NO_CANDLES"] += 1
                self.session_gate_counts["NO_CANDLES"] += 1
                scan_notes.append(f"{symbol}:NO_CANDLES({src_tag})" if show_reason_tags else f"{symbol}: NO_CANDLES")
                continue

            event_sig = self.sudden_bot.detect(symbol, df, headlines)
            signal, veto_reason = self.strategy_bot.evaluate_with_reason(symbol, df, active)
            signal = event_sig or signal
            if not signal or signal["option_type"] not in self.cfg.allowed_option_types:
                code = veto_reason if show_reason_tags else "NO_SIGNAL"
                reason_counts[code] += 1
                self.session_gate_counts[veto_reason or "NO_SIGNAL"] += 1
                scan_notes.append(f"{symbol}:{code}/{src_tag}" if show_reason_tags else f"{symbol}: NO_SIGNAL")
                continue

            if not self.heatmap_bot.bias_aligned(
                symbol, signal["option_type"], heatmap_pct, is_event_signal=bool(event_sig)
            ):
                reason_counts["HM_BIAS_SKIP"] += 1
                self.session_gate_counts["HM_BIAS_SKIP"] += 1
                scan_notes.append(f"{symbol}:HM_BIAS_SKIP")
                continue

            if is_midcap and midcap_chains_used >= midcap_chain_cap:
                reason_counts["MIDCAP_CAP"] += 1
                self.session_gate_counts["MIDCAP_CAP"] += 1
                scan_notes.append(f"{symbol}:MIDCAP_CAP")
                continue

            exp_meta = self.data_bot.resolve_expiry_meta(inst_key)
            eff_expiry = exp_meta["expiry"]
            chain_raw = self.data_bot.get_option_chain(inst_key, eff_expiry)
            if is_midcap:
                midcap_chains_used += 1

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
                reason_counts["NO_STRIKE"] += 1
                self.session_gate_counts["NO_STRIKE"] += 1
                scan_notes.append(f"{symbol}:NO_STRIKE")
                continue

            entry_price = float(chosen.get("ltp") or 0.0)
            option_label = f"{int(chosen['strike'])} {chosen['option_type']}"
            if entry_price <= 0.0:
                self.session_gate_counts["ZERO_OPTION_LTP"] += 1
                zero_ltp_contracts.append(f"{symbol} {option_label}")
                continue

            eligible, gate_note = self.eligibility_bot.evaluate(
                symbol=symbol,
                option_type=signal["option_type"],
                spot=spot,
                heatmap_pct=heatmap_pct,
                hist_ctx=hist_ctx,
                headlines=headlines,
                chosen_strike=chosen,
                min_oi=self.cfg.min_oi,
                min_volume=self.cfg.min_volume,
                is_event_signal=bool(event_sig),
            )
            if not eligible:
                reason_counts[gate_note] += 1
                self.session_gate_counts[gate_note] += 1
                scan_notes.append(f"{symbol}:{gate_note}")
                continue

            lot_size = int(chosen.get("lot_size") or chosen.get("qty") or 1)
            sizing = self.sizing_bot.size_trade(
                entry_price, lot_size, self.paper_engine.open_positions, self.charges_bot
            )
            if not sizing.get("allowed"):
                reason_code = str(sizing.get("reason") or "SIZE_BLOCK")
                reason_counts[reason_code] += 1
                self.session_gate_counts[reason_code] += 1
                scan_notes.append(f"{symbol}:{reason_code}")
                continue

            _greeks = self.greeks_bot.evaluate(chosen)
            chosen_expiry = chosen.get("expiry") or eff_expiry
            raw_trade = self.paper_engine.open_paper_trade(
                symbol=symbol,
                option_label=option_label,
                strike_type="Slight ITM",
                strategy=signal["strategy"],
                risk=perm["risk"],
                entry_price=entry_price,
                qty=sizing["qty"],
                expiry=chosen_expiry,
                oi=int(chosen.get("oi") or 0),
                volume=int(chosen.get("volume") or 0),
            )
            trade = dict(raw_trade or {})
            hms = now.strftime("%H:%M:%S")
            trade.setdefault("id", f"{symbol}-{option_label}-{today_str}-{hms}")
            trade.setdefault("ist_time", hms)
            trade.setdefault("entry_time", hms)
            trade.setdefault("stock", symbol)
            trade.setdefault("option", option_label)
            trade.setdefault("strategy", signal["strategy"])
            trade["expiry"] = f"{chosen_expiry} ({exp_meta['dte']}d)"
            trade["qty"] = sizing["qty"]
            trade["used_capital"] = sizing["used_capital"]
            trade["gate_note"] = gate_note
            trade.setdefault("status", "OPEN")

            self.session_gate_counts["TRADES_OPENED"] += 1
            self.db_bot.record_trade(trade)
            self.telegram_bot.send_trade_report(
                trade, capital=self.cfg.paper_capital, capital_left=sizing["capital_left"]
            )

        if scan_notes:
            tally = ", ".join(f"{k}={v}" for k, v in reason_counts.most_common(6))
            suffix = f" | tally: {tally}" if (show_reason_tags and tally) else ""
            _log("Scan summary: " + " | ".join(scan_notes[:10]) + suffix)
        if len(zero_ltp_contracts) >= ZERO_LTP_ALERT_THRESHOLD:
            self._send_zero_ltp_red_alert(now, zero_ltp_contracts)
        ping_lines = scan_notes[:3] + ([f"Tally: {', '.join(f'{k}={v}' for k, v in reason_counts.most_common(4))}"] if reason_counts else [])
        self._maybe_send_scan_ping(now, mode, ping_lines)

    def run_until_eod(self, expiry_date: str = "", interval_seconds: int = 60) -> None:
        while True:
            now = datetime.now(IST)
            today_str = now.strftime("%Y-%m-%d")
            if self.calendar_bot.check(now.date()).get("holiday"):
                return
            mode = self.timer.get_session(now)
            minutes_ist = now.hour * 60 + now.minute
            if mode == SessionMode.TRADING_SHUTDOWN and minutes_ist >= (15 * 60 + 30):
                if self._eod_sent_date != today_str and not self._has_marker_today("eod_report_sent.txt", today_str):
                    self.run_once()
                return
            try:
                self.run_once()
            except Exception as exc:
                _log(f"Loop error: {exc}")
            time.sleep(max(10, int(interval_seconds)))


if __name__ == "__main__":
    cfg = KingConfig()
    bot = KingBot(cfg)
    if os.getenv("KING_CONTINUOUS", "1").strip().lower() in ("1", "true", "yes"):
        bot.run_until_eod(interval_seconds=int(os.getenv("KING_LOOP_SECONDS", "60")))
    else:
        bot.run_once()
