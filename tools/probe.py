"""One-off probe: does ntfy.sh accept publish-with-sequence-ID and DELETE? Uses a throwaway topic."""
import urllib.request, secrets, json
topic = "probe-" + secrets.token_hex(8)
out = []
def call(method, url, data=None):
    r = urllib.request.urlopen(urllib.request.Request(url, data=data, method=method, headers={"User-Agent": "meh-deal-tracker probe"}), timeout=20)
    return r.status, r.read().decode()[:300]
try:
    out.append(str(call("POST", f"https://ntfy.sh/{topic}/toy-test123", b"hello")))
    out.append(str(call("DELETE", f"https://ntfy.sh/{topic}/toy-test123")))
    out.append(str(call("GET", f"https://ntfy.sh/{topic}/json?poll=1&since=all")))
except Exception as e:
    out.append(f"ERROR {e} {getattr(e, 'read', lambda: b'')()[:300]}")
open("probe.txt", "w").write("\n".join(out))
