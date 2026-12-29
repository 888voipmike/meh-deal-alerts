"""Keyword watchers: alert when a new deal on Slickdeals, SideDeal or Woot matches keywords.txt.

The first time a watcher runs it only records what's already listed, so you don't get a flood.
"""
import hashlib
import html
import json
import os
import time
import urllib.error
import re
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_SEEN = 600
MAX_ALERTS_PER_CHECK = 15  # safety cap per site per check

SLICKDEALS_FEEDS = [
    "https://slickdeals.net/newsearch.php?mode=frontpage&searcharea=deals&searchin=first&rss=1",
    "https://slickdeals.net/newsearch.php?mode=popdeals&searcharea=deals&searchin=first&rss=1",
    "https://slickdeals.net/forums/external.php?type=rss&forumids=9",
]
WOOT_FORUM_FEED = "https://forums.woot.com/latest.rss"
WOOT_SKIP_CATEGORIES = {"information desk", "everything but woot", "shenanigans", "announcements",
                        "artists central", "mortimer & monte info desk"}
SIDEDEAL_PAGE = "https://sidedeal.com/"
EXPIRY_CHECK_SECONDS = 20 * 60      # re-check alerted deals every 20 minutes
MAX_ALERT_AGE_SECONDS = 7 * 86400   # clear any alert after a week regardless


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


def sidedeal_listing(page):
    """slug -> sold out? from the SideDeal home page (a 'Sold out' badge follows its item's link)."""
    status = {}
    parts = re.split(r'href="/deals/([a-z0-9\-]+)"', page)
    for i in range(1, len(parts), 2):
        slug, chunk = parts[i], parts[i + 1] if i + 1 < len(parts) else ""
        status[slug] = status.get(slug, False) or bool(re.search(r">\s*Sold out\s*<", chunk, re.I))
    return status


def sidedeal_items(fetch):
    page = fetch(SIDEDEAL_PAGE)
    for slug in sidedeal_listing(page):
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


def seq_for(site, item_id):
    return "toy-" + hashlib.sha1(f"{site}|{item_id}".encode()).hexdigest()[:16]


def status_code(fetch, url):
    """Return (http_status, page_text). 404/410 come back as a status, not an exception."""
    try:
        return 200, fetch(url)
    except urllib.error.HTTPError as e:
        return e.code, ""


def deal_gone(alert, fetch, cache):
    """True when the deal's page is gone, expired or sold out. Errors count as 'still there'."""
    site, url = alert["site"], alert["url"]
    if site == "slickdeals":
        code, t = status_code(fetch, url)
        return code in (404, 410) or '"isExpiredDeal":"Yes"' in t
    if site == "sidedeal":
        if "sidedeal_home" not in cache:
            cache["sidedeal_home"] = sidedeal_listing(fetch(SIDEDEAL_PAGE))
        listing = cache["sidedeal_home"]
        if alert["id"] in listing:
            return listing[alert["id"]]  # True if marked Sold out
        return True  # no longer listed on SideDeal
    if site == "woot":
        offer = alert.get("offer_url")
        if not offer:
            m = re.search(r"/t/[^/]+/(\d+)|topic-(\d+)", url + " " + alert["id"])
            if not m:
                return False
            topic = m.group(1) or m.group(2)
            j = json.loads(fetch(f"https://forums.woot.com/t/{topic}.json"))
            links = re.findall(r'href="(https?://[^"]*woot\.com/offers/[^"]*)"', j["post_stream"]["posts"][0]["cooked"])
            if not links:
                return False
            offer = alert["offer_url"] = links[0]
        code, t = status_code(fetch, offer)
        if code in (404, 410):
            return True
        return "left - OR - until sold out" not in t and re.search(r">\s*Sold Out\s*<", t) is not None
    return False


def expire_alerts(state, fetch, delete_push, force=False):
    alerts = state.setdefault("alerts", [])
    now = time.time()
    if not force and now - state.get("last_expiry_check", 0) < EXPIRY_CHECK_SECONDS:
        return
    state["last_expiry_check"] = int(now)
    cache, keep = {}, []
    for a in alerts:
        try:
            gone = now - a.get("sent", now) > MAX_ALERT_AGE_SECONDS or deal_gone(a, fetch, cache)
        except Exception as e:
            print(f"Could not re-check {a['url']}: {e}")
            gone = False
        if gone:
            try:
                delete_push(a["seq"])
                print(f"Removed expired alert: {a['title']}")
            except Exception as e:
                print(f"Could not remove alert {a['seq']}: {e}")
                keep.append(a)
                continue
        else:
            keep.append(a)
    state["alerts"] = keep


def clear_all_alerts(state, delete_push):
    """Toy alerts are switched off: remove any still on the phone, a few dozen per check."""
    alerts = state.get("alerts", [])
    keep = []
    for i, a in enumerate(alerts):
        if i >= 60:
            keep.append(a)
            continue
        try:
            delete_push(a["seq"])
        except Exception as e:
            print(f"Could not remove alert {a['seq']}: {e}")
            keep.append(a)
    if alerts:
        print(f"Toy alerts off: removed {len(alerts) - len(keep)} old alerts, {len(keep)} left")
    state["alerts"] = keep
    # Forget what was seen, so turning toy alerts back on starts fresh instead of alerting on a backlog.
    state.pop("seen", None)
    state.pop("health", None)


def run_all(state, send_push, fetch, delete_push=None):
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
        # One notification per deal, so each one opens its own link when tapped.
        for it, kw in hits[:MAX_ALERTS_PER_CHECK]:
            seq = seq_for(name, it["id"])
            send_push(f"{label} toy deal: {kw}", it["title"], "4", "gift", it["url"] or "https://slickdeals.net/", seq=seq)
            state.setdefault("alerts", []).append({"seq": seq, "site": name, "id": it["id"], "url": it["url"],
                                                   "title": it["title"][:120], "sent": int(time.time())})
        print(f"{label}: {len(items)} listed, {len(new)} new, {len(hits)} toy alerts"
              + (" (first run: recorded only)" if first_run else ""))
    if delete_push:
        try:
            expire_alerts(state, fetch, delete_push)
        except Exception as e:
            errors.append(f"expiry: {e}")
    return errors
