#!/usr/bin/env python3
"""Meh deal tracker: checks meh.com and pushes a phone alert (ntfy) when the deal changes.
Also runs the keyword watchers in watchers.py (Slickdeals, SideDeal, Woot).

Needs only the Python standard library.

Environment variables:
  NTFY_TOPIC   (required) your private ntfy topic, e.g. meh-mike-xxxxxxxxxx
  NTFY_SERVER  (optional) default https://ntfy.sh
  MEH_API_KEY  (optional) key from https://meh.com/api ; most precise source if set
  STATE_FILE   (optional) default state.json next to this script
  LOOP_SECONDS (optional) if set, keep running and check every N seconds (for a home computer)

Alert rules:
  - A new deal that shows up just after midnight Eastern is the normal daily deal: normal priority.
  - A deal that changes at any other time is almost always Meh-a-thon: urgent priority (loud).
"""
import html
import json
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

UA = "meh-deal-tracker/1.0 (personal use)"
ET_ZONE = ZoneInfo("America/New_York")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def from_api(key):
    data = json.loads(fetch(f"https://meh.com/api/1/current.json?apikey={key}"))
    d = data["deal"]
    prices = sorted({i.get("price") for i in d.get("items", []) if i.get("price") is not None})
    price = ""
    if prices:
        price = f"${prices[0]:g}" if len(prices) == 1 else f"${prices[0]:g}-${prices[-1]:g}"
    return {
        "id": d.get("id") or d.get("title"),
        "title": d.get("title", "").strip(),
        "price": price,
        "url": d.get("url") or "https://meh.com/",
        "sold_out": bool(d.get("soldOutAt")),
        "source": "api",
    }


def parse_rss(text):
    root = ET.fromstring(text)
    item = root.find("./channel/item")
    if item is None:
        raise ValueError("no <item> in RSS")
    title = html.unescape((item.findtext("title") or "").strip())
    link = (item.findtext("link") or "https://meh.com/").strip()
    guid = (item.findtext("guid") or link or title).strip()
    desc = html.unescape(item.findtext("description") or "")
    m = re.search(r"\$\s?\d[\d,]*(?:\.\d{2})?", title + " " + desc)
    return {"id": guid, "title": title, "price": m.group(0).replace(" ", "") if m else "",
            "url": link, "sold_out": False, "source": "rss"}


def from_rss():
    return parse_rss(fetch("https://meh.com/deals.rss"))


def parse_home(text):
    def meta(prop):
        m = re.search(r'<meta[^>]+property=["\']%s["\'][^>]+content=["\']([^"\']*)' % re.escape(prop), text, re.I)
        if not m:
            m = re.search(r'<meta[^>]+content=["\']([^"\']*)["\'][^>]+property=["\']%s["\']' % re.escape(prop), text, re.I)
        return html.unescape(m.group(1)).strip() if m else ""
    title = meta("og:title")
    if not title:
        m = re.search(r"<title>(.*?)</title>", text, re.I | re.S)
        title = html.unescape(m.group(1)).strip() if m else ""
    title = re.sub(r"^\s*Meh\s*[:\-|]\s*", "", title)
    if not title:
        raise ValueError("no title on meh.com page")
    m = re.search(r"\$\s?\d[\d,]*(?:\.\d{2})?", text)
    return {"id": meta("og:url") + "|" + title, "title": title,
            "price": m.group(0).replace(" ", "") if m else "",
            "url": "https://meh.com/", "sold_out": False, "source": "page"}


def from_home():
    return parse_home(fetch("https://meh.com/"))


def current_deal():
    errors = []
    sources = []
    if os.environ.get("MEH_API_KEY"):
        sources.append(lambda: from_api(os.environ["MEH_API_KEY"]))
    sources += [from_rss, from_home]
    for src in sources:
        try:
            deal = src()
            if deal.get("title"):
                return deal
        except Exception as e:  # try the next source
            errors.append(f"{getattr(src, '__name__', 'api')}: {e}")
    raise RuntimeError("could not read meh.com: " + "; ".join(errors))


def is_daily_rollover(now_et):
    # Meh's daily deal launches at 12:00 AM Eastern. Allow for scheduler delays.
    return now_et.hour == 0 and now_et.minute < 45


def ntfy_url(seq=None):
    server = os.environ.get("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
    base = f"{server}/{os.environ['NTFY_TOPIC']}"
    return f"{base}/{seq}" if seq else base


def delete_push(seq):
    """Remove a notification sent with this sequence ID from your phone (ntfy message_delete)."""
    req = urllib.request.Request(ntfy_url(seq), headers={"User-Agent": UA}, method="DELETE")
    with urllib.request.urlopen(req, timeout=20) as r:
        r.read()


def send_push(title, body, priority="3", tags="", url="https://meh.com/", seq=None):
    headers = {"User-Agent": UA, "Title": title, "Priority": priority, "Click": url,
               "Actions": f"view, Open deal, {url}"}
    if tags:
        headers["Tags"] = tags
    # HTTP headers must be latin-1; ntfy accepts RFC 2047 encoded titles.
    try:
        title.encode("latin-1")
    except UnicodeEncodeError:
        import base64
        headers["Title"] = "=?UTF-8?B?" + base64.b64encode(title.encode()).decode() + "?="
    req = urllib.request.Request(ntfy_url(seq), data=body.encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        r.read()


def notify(deal, urgent, seq=None):
    price = f" for {deal['price']}" if deal.get("price") else ""
    if urgent:
        send_push("MEH-A-THON: new item!", f"{deal['title']}{price}", "5", "rotating_light,shopping_cart",
                  deal.get("url") or "https://meh.com/", seq=seq)
    else:
        send_push("Today's Meh deal", f"{deal['title']}{price}", "3", "shopping_cart",
                  deal.get("url") or "https://meh.com/", seq=seq)


def load_state(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(path, state):
    with open(path, "w") as f:
        json.dump(state, f, indent=2, sort_keys=True)
        f.write("\n")


def load_settings():
    defaults = {"mehathon_alerts": True, "toy_alerts": True}
    try:
        with open(os.path.join(HERE, "settings.json")) as f:
            defaults.update(json.load(f))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"settings.json not used: {e}")
    return defaults


def check_meh(state, settings):
    deal = current_deal()
    now = datetime.now(timezone.utc)
    now_et = now.astimezone(ET_ZONE)
    key = f"{deal['title']}|{deal['id']}"
    if key == state.get("last_key"):
        print(f"Meh: no change: {deal['title']} ({deal['source']})")
        return False
    first_run = "last_key" not in state
    # Meh-a-thon = a second product on the same Eastern-time day. The first change of a new day is the daily deal.
    same_day = False
    if state.get("last_change_utc"):
        prev_et = datetime.fromisoformat(state["last_change_utc"]).astimezone(ET_ZONE)
        same_day = prev_et.date() == now_et.date()
    urgent = not first_run and same_day and not is_daily_rollover(now_et)
    today = now_et.date().isoformat()
    if urgent and not settings.get("mehathon_alerts", True) and state.get("last_alert_date_et", today) == today:
        # Meh-a-thon alerts are off: remember the new item quietly, no alert.
        state.update({"last_key": key, "last_title": deal["title"], "last_price": deal["price"],
                      "last_change_utc": now.isoformat(timespec="seconds"), "source": deal["source"]})
        print(f"Meh: changed again today, Meh-a-thon alerts off: {deal['title']}")
        return False
    if not settings.get("mehathon_alerts", True):
        urgent = False
    state["last_alert_date_et"] = today
    import hashlib
    seq = "meh-" + hashlib.sha1(key.encode()).hexdigest()[:16]
    notify(deal, urgent, seq)
    if state.get("seq"):  # the previous Meh deal is gone now, so clear its alert
        try:
            delete_push(state["seq"])
        except Exception as e:
            print(f"Meh: could not remove old alert: {e}")
    state["seq"] = seq
    state.update({"last_key": key, "last_title": deal["title"], "last_price": deal["price"],
                  "last_change_utc": now.isoformat(timespec="seconds"), "source": deal["source"]})
    print(f"Meh: alert sent ({'urgent' if urgent else 'normal'}): {deal['title']} {deal['price']}")
    return True


def check_once(state_path):
    state = load_state(state_path)
    if "last_key" in state and "meh" not in state:  # migrate the original flat format
        state = {"meh": state}
    state.setdefault("meh", {})
    errors = []
    settings = load_settings()
    try:
        check_meh(state["meh"], settings)
    except Exception as e:
        errors.append(f"meh: {e}")
    try:
        import watchers
        if settings.get("toy_alerts", True):
            errors += watchers.run_all(state, send_push, fetch, delete_push)
        else:
            watchers.clear_all_alerts(state, delete_push)
    except Exception as e:
        errors.append(f"watchers: {e}")
    save_state(state_path, state)
    if errors:
        print("Problems: " + "; ".join(errors), file=sys.stderr)
    return errors


def main():
    if not os.environ.get("NTFY_TOPIC"):
        sys.exit("Set NTFY_TOPIC first.")
    state_path = os.environ.get("STATE_FILE", os.path.join(HERE, "state.json"))
    loop = int(os.environ.get("LOOP_SECONDS", "0") or 0)
    while True:
        try:
            errors = check_once(state_path)
        except Exception as e:
            errors = [str(e)]
            print(f"Check failed: {e}", file=sys.stderr)
        if errors and not loop and any(e.startswith("meh") for e in errors):
            sys.exit(1)
        if not loop:
            return
        time.sleep(max(60, loop))


if __name__ == "__main__":
    main()
