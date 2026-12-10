"""One-off probe: how expired/sold-out deals look on each site."""
import re, json, urllib.request, urllib.error
H = {"User-Agent": "Mozilla/5.0 (meh-deal-tracker personal)"}
def get(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=20)
        return r.status, r.geturl(), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, u, ""
def ctx(t, word, n=3):
    return [" ".join(re.sub(r"<[^>]+>", " ", t[max(0, m.start()-120):m.end()+80]).split())[:200] for m in re.finditer(word, t, re.I)][:n]
s = json.load(open("state.json"))
out = []
for i in s["seen"]["slickdeals"][:12]:
    st, u, t = get(f"https://slickdeals.net/f/{i}")
    title = re.search(r"<title>(.*?)</title>", t, re.S)
    out.append(f"SD {i} {st} {u[:80]} | {title.group(1).strip()[:90] if title else ''} | expired:{len(re.findall('expired', t, re.I))} {ctx(t,'expired',2)}")
for slug in s["seen"]["sidedeal"][:3] + ["not-a-real-deal-xyz"]:
    st, u, t = get(f"https://sidedeal.com/deals/{slug}")
    out.append(f"SIDE {slug[:40]} {st} {u[:70]} soldout:{ctx(t,'sold out',2)} ended:{ctx(t,'ended|no longer',2)}")
st, u, t = get("https://forums.woot.com/t/2735144.json")
try:
    j = json.loads(t); post = j["post_stream"]["posts"][0]["cooked"]
    links = re.findall(r'href="(https?://[^"]*woot\.com/(?:offers|plus)/[^"]*)"', post)
    out.append(f"WOOT topic links {links[:3]}")
    for l in links[:1]:
        st2, u2, t2 = get(l)
        out.append(f"WOOT offer {st2} {u2[:90]} soldout:{ctx(t2,'sold out',2)} ended:{ctx(t2,'ended|expired',2)} len {len(t2)}")
except Exception as e:
    out.append(f"WOOT err {e} {st} {t[:200]}")
open("probe.txt", "w").write("\n".join(out))
