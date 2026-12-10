"""One-off probe, round 3."""
import re, urllib.request, html, json
H = {"User-Agent": "Mozilla/5.0 (meh-deal-tracker personal)"}
def get(u):
    r = urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=20)
    return r.read().decode("utf-8", "replace")
out = []
try:
    cats = json.loads(get("https://forums.woot.com/categories.json"))["category_list"]["categories"]
    for c in cats:
        out.append(f"woot cat {c['id']} {c['slug']} topics {c.get('topic_count')} subs {c.get('subcategory_ids')}")
except Exception as e:
    out.append(f"woot cats ERROR {e}")
try:
    t = get("https://forums.woot.com/latest.rss")
    for it in re.findall(r"<item>(.*?)</item>", t, re.S)[:8]:
        ti = re.search(r"<title>(.*?)</title>", it, re.S).group(1)
        cat = re.search(r"<category>(.*?)</category>", it, re.S)
        lk = re.search(r"<link>(.*?)</link>", it, re.S).group(1)
        out.append(f"woot latest: {ti} | {cat.group(1) if cat else ''} | {lk}")
except Exception as e:
    out.append(f"woot latest ERROR {e}")
for u in ["https://sidedeal.com/categories/toys-and-games", "https://sidedeal.com/"]:
    try:
        t = get(u)
        hrefs = re.findall(r'href="(/(?:deals|products|p|d|offers)/[^"#?]+)"', t)
        out.append(f"## {u} deal-ish hrefs {len(hrefs)}: {list(dict.fromkeys(hrefs))[:15]}")
        allh = list(dict.fromkeys(h for h in re.findall(r'href="(/[^"#?]+)"', t) if not h.startswith('/categories')))
        out.append(f"other hrefs: {allh[:40]}")
        i = t.find('$')
        out.append("around first $: " + " ".join(re.sub(r'<[^>]+>', ' ', t[max(0,i-1500):i+300]).split())[:700])
    except Exception as e:
        out.append(f"{u} ERROR {e}")
open("probe.txt", "w").write("\n".join(out))
