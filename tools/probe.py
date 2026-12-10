"""One-off probe, round 2: SideDeal page structure and Woot candidates."""
import re, urllib.request, html
H = {"User-Agent": "Mozilla/5.0 (meh-deal-tracker personal)"}
def get(u):
    r = urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=20)
    return r.status, r.headers.get("content-type"), r.read().decode("utf-8", "replace")
out = []
try:
    s, ct, t = get("https://sidedeal.com/")
    out.append("## sidedeal anchors to /deals/ or /products/:")
    links = re.findall(r'<a[^>]+href="(/[^"#?]{3,120})"[^>]*>(.{0,300}?)</a>', t, re.S)
    seen = set()
    for href, inner in links:
        txt = re.sub(r"<[^>]+>", " ", inner); txt = " ".join(html.unescape(txt).split())
        if href in seen or not txt: continue
        seen.add(href); out.append(f"{href} :: {txt[:120]}")
        if len(seen) > 60: break
    out.append("## sidedeal json-ish keys: " + str(sorted(set(re.findall(r'"(title|name|price|slug|url|id)"\s*:', t)))[:20]))
    m = re.search(r'<script[^>]+id="__NEXT_DATA__"[^>]*>(.{0,1500})', t, re.S)
    out.append("## next_data: " + (m.group(1)[:1500] if m else "none"))
except Exception as e:
    out.append(f"sidedeal ERROR {e}")
for u in ["https://www.woot.com/alldeals", "https://www.woot.com/sitemap.xml", "https://www.woot.com/robots.txt",
          "https://home.woot.com/", "https://www.woot.com/category/home", "https://www.woot.com/plus",
          "https://forums.woot.com/c/deals.rss", "https://forums.woot.com/c/daily-deal/1.rss", "https://forums.woot.com/categories.json"]:
    try:
        s, ct, t = get(u)
        snippet = " ".join(re.sub(r"<[^>]+>", " ", t).split())[:600]
        out.append(f"## {u}\nstatus {s} {ct} len {len(t)} items {t.count('<item')}\n{snippet}\n")
    except Exception as e:
        out.append(f"## {u}\nERROR {e}\n")
open("probe.txt", "w").write("\n".join(out))
