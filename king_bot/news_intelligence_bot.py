import xml.etree.ElementTree as ET
import requests


class NewsIntelligenceBot:
    MONEYCONTROL_RSS = "https://www.moneycontrol.com/rss/latestnews.xml"

    def fetch_moneycontrol_news(self, limit: int = 10) -> list[dict]:
        try:
            resp = requests.get(self.MONEYCONTROL_RSS, timeout=10)
            resp.raise_for_status()
            root = ET.fromstring(resp.content)
            items = []
            for item in root.findall("./channel/item")[:limit]:
                items.append({
                    "title": item.findtext("title", ""),
                    "source": "Moneycontrol",
                })
            return items
        except Exception:
            return []

    def analyze(self) -> dict:
        news = self.fetch_moneycontrol_news()
        return {
            "moneycontrol_news": news,
            "company_announcements": [],
            "market_news": news[:5],
        }
