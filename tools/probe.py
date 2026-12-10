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
out = []
for slug in ["6-pack-tommy-john-men-s-360-sport-micro-boxer-briefs-trunks-gid"]:
    st, u, t = get(f"https://sidedeal.com/deals/{slug}")
    out.append(f"SIDE {st} markers: " + str({w: ctx(t, w, 2) for w in ["availability", "InStock", "OutOfStock", "soldOut", "sold_out", "Buy it", "Add to cart", "Sold out"]}))
    i = t.find('<h1'); out.append("SIDE h1 region: " + " ".join(re.sub(r"<[^>]+>", " ", t[i:i+3000]).split())[:700])
for tid in ["2735132", "2700000", "2650000"]:
    st, u, t = get(f"https://forums.woot.com/t/{tid}.json")
    try:
        j = json.loads(t); post = j["post_stream"]["posts"][0]["cooked"]
        links = re.findall(r'href="(https?://[^"]*woot\.com/offers/[^"]*)"', post)
        for l in links[:1]:
            st2, u2, t2 = get(l)
            out.append(f"WOOT {tid} {st2} {u2[:90]} left:{ctx(t2,'left - OR',1)} soldout:{ctx(t2,'sold out',3)} ended:{ctx(t2,'ended|expired|no longer',2)}")
        if not links: out.append(f"WOOT {tid} no offer link")
    except Exception as e:
        out.append(f"WOOT {tid} err {e} {st}")
open("probe.txt", "w").write("\n".join(out))
