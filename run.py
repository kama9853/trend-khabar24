import os
import re
import json
import time
import hashlib
import pathlib
import datetime
import urllib.request
import urllib.error
import urllib.parse
import xml.etree.ElementTree as ET
import unicodedata

from zoneinfo import ZoneInfo

# =====================================
# CONFIGURATION
# =====================================

P = pathlib.Path(__file__).resolve().parent

C = json.loads(
    (P / "config.json").read_text(encoding="utf-8")
)

D = P / "content"
D.mkdir(exist_ok=True)

MODEL = C.get("model", "gemini-3.1-flash-lite")

API_KEY = os.environ.get("GEMINI_API_KEY", "")

IST = ZoneInfo("Asia/Kolkata")

DAILY_LIMIT = int(C.get("daily_limit", 0))

TOPICS_LIMIT = int(C.get("topics_per_country", 0))

MIN_SOURCES = max(2, int(C.get("minimum_sources", 2)))

AUTO_PUBLISH = C.get("auto_publish", False)

COUNTRIES = C.get("countries", [
    {"geo": "IN", "language": "hi", "name": "India"}
])

if not C.get("global_news", False):
    COUNTRIES = [
        {"geo": "IN", "language": "hi", "name": "India"}
    ]

LANGUAGES = {
    "hi": "Hindi",
    "en": "English",
    "de": "German",
    "fr": "French",
    "es": "Spanish",
    "pt": "Portuguese",
    "ar": "Arabic",
    "ja": "Japanese",
    "bn": "Bengali"
}


class QuotaError(Exception):
    pass


# =====================================
# NETWORK REQUEST
# =====================================

def fetch(url, data=None, headers=None):

    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "User-Agent": "Mozilla/5.0 TrendKhabar24/3.0",
            **(headers or {})
        }
    )

    for attempt in range(3):

        try:

            with urllib.request.urlopen(
                req, timeout=60
            ) as response:

                return response.read()

        except urllib.error.HTTPError as e:

            detail = e.read().decode(
                "utf-8", errors="replace"
            )

            if e.code == 429:

                if "generativelanguage.googleapis.com" in url:
                    raise QuotaError(
                        "Gemini API quota exhausted"
                    )

                raise RuntimeError("RSS rate limit")

            if (
                e.code in (500, 502, 503, 504)
                and attempt < 2
            ):

                time.sleep(5 * (attempt + 1))
                continue

            raise RuntimeError(
                f"HTTP {e.code}: {detail[:300]}"
            ) from None

        except (urllib.error.URLError, TimeoutError):

            if attempt == 2:
                raise

            time.sleep(5 * (attempt + 1))


# =====================================
# GOOGLE GLOBAL TRENDS
# =====================================

def trends(country):

    geo = country["geo"]

    url = (
        "https://trends.google.com/trending/rss?geo="
        + urllib.parse.quote(geo)
    )

    root = ET.fromstring(fetch(url))

    ns = {
        "h": "https://trends.google.com/trending/rss"
    }

    items = []

    for item in root.findall("./channel/item"):

        topic = item.findtext("title", "").strip()

        if not topic:
            continue

        news = []

        for n in item.findall("h:news_item", ns):

            news.append({
                "title": n.findtext(
                    "h:news_item_title", "", ns
                ),
                "url": n.findtext(
                    "h:news_item_url", "", ns
                ),
                "source": n.findtext(
                    "h:news_item_source", "", ns
                )
            })

        items.append({
            "topic": topic,
            "news": news,
            "geo": geo,
            "language": country["language"],
            "country": country["name"]
        })

    if TOPICS_LIMIT > 0:
        return items[:TOPICS_LIMIT]

    return items


# =====================================
# GOOGLE NEWS SEARCH
# =====================================

def search_news(topic, geo, language):

    params = urllib.parse.urlencode({
        "q": topic + " when:2d",
        "hl": language + "-" + geo,
        "gl": geo,
        "ceid": geo + ":" + language
    })

    url = (
        "https://news.google.com/rss/search?"
        + params
    )

    root = ET.fromstring(fetch(url))

    results = []

    for item in root.findall("./channel/item"):

        results.append({
            "title": item.findtext("title", ""),
            "url": item.findtext("link", ""),
            "source": item.findtext("source", ""),
            "date": item.findtext("pubDate", "")
        })

    return results


# =====================================
# SOURCE COLLECTION
# =====================================

def collect_sources(topic_data):

    sources = list(topic_data.get("news", []))

    try:

        sources.extend(
            search_news(
                topic_data["topic"],
                topic_data["geo"],
                topic_data["language"]
            )
        )

    except Exception as e:

        print("RSS warning:", str(e)[:200])

    unique = []
    seen = set()

    for source in sources:

        name = source.get("source", "").strip()
        title = source.get("title", "").strip()
        url = source.get("url", "").strip()

        if not name or not title:
            continue

        if not url.startswith("https://"):
            continue

        key = name.casefold()

        if key in seen:
            continue

        seen.add(key)

        unique.append({
            "title": title,
            "url": url,
            "source": name
