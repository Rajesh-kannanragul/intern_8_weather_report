"""International and Indian headlines: Currents API, with publisher RSS as backup."""

import logging
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import requests

NEWS_URL = "https://api.currentsapi.services/v1/latest-news"
MAX_AGE = timedelta(hours=36)
WORLD_FEED = "https://feeds.bbci.co.uk/news/world/rss.xml"
INDIA_FEED = "https://www.thehindu.com/news/national/feeder/default.rss"


def clean(item, zone):
    """Return a tidy article, or None if it is incomplete or stale."""
    try:
        published = datetime.strptime(item["published"], "%Y-%m-%d %H:%M:%S %z")
        title = item["title"].strip()
        description = " ".join(item["description"].split())
        url = item["url"]
    except (KeyError, ValueError, TypeError, AttributeError):
        return None
    if not title or not description or not url.startswith(("http://", "https://")):
        return None
    if datetime.now(timezone.utc) - published > MAX_AGE:
        return None
    if len(description) > 220:
        description = description[:220].rsplit(" ", 1)[0] + "..."
    return {
        "title": title,
        "description": description,
        "url": url,
        "source": urlparse(url).netloc.removeprefix("www."),
        "published": published.astimezone(ZoneInfo(zone)).strftime("%d %b %Y, %H:%M"),
    }


def read_feed(url):
    """Return RSS items in the same shape as the Currents API."""
    response = requests.get(url, timeout=30, headers={"User-Agent": "weather-agent/1.0"})
    response.raise_for_status()
    items = []
    for entry in ET.fromstring(response.content).iter("item"):
        try:
            published = parsedate_to_datetime(entry.findtext("pubDate"))
            items.append({
                "title": entry.findtext("title"),
                "description": entry.findtext("description"),
                "url": (entry.findtext("link") or "").strip(),
                "published": published.strftime("%Y-%m-%d %H:%M:%S %z"),
            })
        except (TypeError, ValueError):
            continue
    return items


def usable(items, zone, skip_word):
    found = {}
    for item in items:
        article = clean(item, zone)
        if article is None:
            continue
        text = f"{article['title']} {article['description']}".lower()
        if skip_word and skip_word in text:
            continue
        found.setdefault(article["title"].lower(), article)
    return list(found.values())


def fetch_section(name, api_key, zone, request_json, choose, params, feed, skip_word=None):
    articles = []
    try:
        data = request_json(
            "GET", NEWS_URL,
            headers={"Authorization": api_key},
            params={"language": "en", "page_size": 30, **params},
        )
        received = data.get("news", [])
        articles = usable(received, zone, skip_word)
        logging.info("%s: Currents sent %d stories, %d usable",
                     name, len(received), len(articles))
    except (requests.RequestException, ValueError) as error:
        logging.warning("%s: Currents request failed: %s", name, error)

    if len(articles) < 2:
        try:
            known = {a["title"].lower() for a in articles}
            backup = usable(read_feed(feed), zone, skip_word)
            articles += [a for a in backup if a["title"].lower() not in known]
            logging.info("%s: added stories from the backup feed", name)
        except (requests.RequestException, ET.ParseError) as error:
            logging.warning("%s: backup feed failed: %s", name, error)

    return choose(articles) if len(articles) > 2 else articles


def fetch_news(api_key, zone, request_json, choose):
    world = fetch_section("International", api_key, zone, request_json, choose,
                          {"category": "world"}, WORLD_FEED, skip_word="india")
    india = fetch_section("India", api_key, zone, request_json, choose,
                          {"country": "IN"}, INDIA_FEED)
    return world, india
