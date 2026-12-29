import xml.etree.ElementTree as ET
import requests


class NewsIntelligenceBot:
    HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept": "application/rss+xml, application/xml, text/xml, application/json, */*",
        "Accept-Language": "en-US,en;q=0.9",
    }

    MONEYCONTROL_FEEDS = [
        "https://www.moneycontrol.com/rss/latestnews.xml",
        "https://www.moneycontrol.com/rss/MCtopnews.xml",
        "https://www.moneycontrol.com/rss/marketreports.xml",
    ]

    NSE_CORP_API = "https://www.nseindia.com/api/corporate-announcements?index=equities"

    def _fetch_rss(self, url: str, limit: int = 10) -> list[dict]:
        try:
            resp = requests.get(url, headers=self.HEADERS, timeout=12)
            resp.raise_for_status()
            root = ET.fromstring(resp.content)
            items: list[dict] = []
            for item in root.findall(".//channel/item")[:limit]:
                title = (item.findtext("title") or "").strip()
                if title:
                    items.append({"title": title, "source": "Moneycontrol"})
            return items
        except Exception as exc:
            print(f"[NewsBot] Moneycontrol RSS error ({url}): {exc}")
            return []

    def fetch_moneycontrol_news(self, limit: int = 10) -> list[dict]:
        merged: list[dict] = []
        seen: set[str] = set()
        for url in self.MONEYCONTROL_FEEDS:
            for row in self._fetch_rss(url, limit=limit):
                key = row["title"].lower()
                if key not in seen:
                    seen.add(key)
                    merged.append(row)
                if len(merged) >= limit:
                    return merged
        return merged

    def fetch_nse_announcements(self, limit: int = 8) -> list[dict]:
        session = requests.Session()
        session.headers.update(self.HEADERS)
        try:
            session.get("https://www.nseindia.com", timeout=12)
            resp = session.get(
                self.NSE_CORP_API,
                headers={**self.HEADERS, "Referer": "https://www.nseindia.com/"},
                timeout=12,
            )
            resp.raise_for_status()
            data = resp.json()
            rows = data if isinstance(data, list) else data.get("data", [])
            items: list[dict] = []
            for row in rows[:limit]:
                symbol = (row.get("symbol") or "").strip()
                desc = (row.get("desc") or row.get("attText") or row.get("subject") or "").strip()
                title = f"{symbol}: {desc}".strip(": ") if (symbol or desc) else ""
                if title:
                    items.append({"title": title, "source": "NSE"})
            return items
        except Exception as exc:
            print(f"[NewsBot] NSE announcements error: {exc}")
            return []

    def analyze(self) -> dict:
        mc_news = self.fetch_moneycontrol_news()
        nse_news = self.fetch_nse_announcements()
        return {
            "moneycontrol_news": mc_news + nse_news,
            "company_announcements": nse_news,
            "market_news": mc_news[:5],
        }
