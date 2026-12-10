"""Keyword watchers: alert when a new deal on Slickdeals, SideDeal or Woot matches keywords.txt.

The first time a watcher runs it only records what's already listed, so you don't get a flood.
"""
import html
import os
import re
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_SEEN = 600
MAX_SINGLE_ALERTS = 4

SLICKDEALS_FEEDS = [
    "https://slickdeals.net/newsearch.php?mode=frontpage&searcharea=deals&searchin=first&rss=1",
    "https://slickdeals.net/newsearch.php?mode=popdeals&searcharea=deals&searchin=first&rss=1",
    "https://slickdeals.net/forums/external.php?type=rss&forumids=9",
]
WOOT_FORUM_FEED = "https://forums.woot.com/latest.rss"
WOOT_SKIP_CATEGORIES = {"information desk", "everything but woot", "shenanigans", "announcements",
                        "artists central", "mortimer & monte info desk"}
SIDEDEAL_PAGE = "https://sidedeal.com/"


def load_keywords(path=os.path.join(HERE, "keywords.txt")):
    words = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if line:
                words.append(line)
    return words


def keyword_regex(words):
    parts = []
    for w in words:
        p = re.escape(w.lower())
        p = p.replace(r"\ ", r"[\s\-]*").replace(r"\-", r"[\s\-]*")
        parts.append(p)
    return re.compile(r"(?<![a-z0-9])(" + "|".join(parts) + r")(?![a-z0-9])", re.I)


def rss_items(text):
    root = ET.fromstring(text)
    for item in root.iter("item"):
        title = html.unescape((item.findtext("title") or "").strip())
        link = (item.findtext("link") or "").strip()
        guid = (item.findtext("guid") or link or title).strip()
        cats = [c.text.strip().lower() for c in item.findall("category") if c.text]
        yield {"id": guid, "title": title, "url": link, "categories": cats}


def slickdeals_items(fetch):
    seen = set()
    for url in SLICKDEALS_FEEDS:
        for it in rss_items(fetch(url)):
            key = re.sub(r"[?#].*$", "", it["url"]) or it["id"]
            m = re.search(r"/f/(\d+)", key)
            key = m.group(1) if m else key
            if key in seen:
                continue
            seen.add(key)
            it["id"] = key
            yield it


def woot_items(fetch):
    for it in rss_items(fetch(WOOT_FORUM_FEED)):
        if any(c in WOOT_SKIP_CATEGORIES for c in it["categories"]):
            continue
        yield it


def sidedeal_items(fetch):
    page = fetch(SIDEDEAL_PAGE)
    for slug in dict.fromkeys(re.findall(r'href="/deals/([a-z0-9\-]+)"', page)):
        words = slug.split("-")
        if len(words) > 2 and len(words[-1]) <= 3 and not words[-1].isdigit():
            words = words[:-1]  # drop SideDeal's short random suffix
        title = " ".join(words).replace(" s ", "'s ").title()
        yield {"id": slug, "title": title, "url": f"https://sidedeal.com/deals/{slug}", "categories": []}


WATCHERS = [
    ("slickdeals", "Slickdeals", slickdeals_items),
    ("sidedeal", "SideDeal", sidedeal_items),
    ("woot", "Woot", woot_items),
]


def run_all(state, send_push, fetch):
    errors = []
    rx = keyword_regex(load_keywords())
    seen_all = state.setdefault("seen", {})
    health = state.setdefault("health", {})
    for name, label, source in WATCHERS:
        try:
            items = list(source(fetch))
            if not items:
                raise ValueError("no items found")
        except Exception as e:
            health[name] = f"error: {str(e)[:150]}"
            errors.append(f"{name}: {e}")
            continue
        health[name] = "ok"
        first_run = name not in seen_all
        seen = seen_all.setdefault(name, [])
        seen_set = set(seen)
        new = [it for it in items if it["id"] not in seen_set]
        hits = []
        for it in new:
            m = rx.search(it["title"])
            if m and not first_run:
                hits.append((it, m.group(0)))
            seen.append(it["id"])
        del seen[:-MAX_SEEN]
        if len(hits) > MAX_SINGLE_ALERTS:
            body = "\n".join(f"- {it['title']}" for it, _ in hits[:10])
            send_push(f"{label}: {len(hits)} new toy deals", body, "4", "gift", hits[0][0]["url"])
        else:
            for it, kw in hits:
                send_push(f"{label} toy deal: {kw}", it["title"], "4", "gift", it["url"] or "https://slickdeals.net/")
        print(f"{label}: {len(items)} listed, {len(new)} new, {len(hits)} toy alerts"
              + (" (first run: recorded only)" if first_run else ""))
    return errors
