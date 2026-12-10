"""One-off probe: which deal feeds respond, and what their first items look like."""
import re, urllib.request, html
URLS = [
 "https://sidedeal.com/deals.rss", "https://sidedeal.com/",
 "https://morningsave.com/deals.rss",
 "https://www.woot.com/", "https://api.woot.com/1/sales/current.rss",
 "https://forums.woot.com/c/daily-deal.rss", "https://forums.woot.com/latest.rss",
 "https://www.woot.com/category/toys", "https://www.woot.com/blog/feed",
 "https://slickdeals.net/newsearch.php?mode=frontpage&searcharea=deals&searchin=first&rss=1",
 "https://slickdeals.net/newsearch.php?mode=popdeals&searcharea=deals&searchin=first&rss=1",
 "https://slickdeals.net/forums/external.php?type=rss&forumids=9",
 "https://slickdeals.net/newsearch.php?q=lego&searcharea=deals&searchin=first&rss=1",
]
out = []
for u in URLS:
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (meh-deal-tracker personal)"}), timeout=20)
        t = r.read().decode("utf-8", "replace")
        titles = [html.unescape(x).strip() for x in re.findall(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", t, re.S)][:4]
        og = re.findall(r'property="og:title"\s+content="([^"]*)"', t)[:2]
        out.append(f"## {u}\nstatus {r.status} type {r.headers.get('content-type')} len {len(t)} items {t.count('<item')}\ntitles {titles}\nog {og}\n")
    except Exception as e:
        out.append(f"## {u}\nERROR {e}\n")
open("probe.txt", "w").write("\n".join(out))
print("\n".join(out))
