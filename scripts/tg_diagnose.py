"""SmartBell Telegram connectivity diagnostic — run on the Pi to pinpoint what
is blocking the bot. Tests four things:
1. Direct HTTPS to api.telegram.org (no proxy)
2. Raw TCP reach to each proxy IP
3. HTTP-CONNECT tunnel through each HTTP proxy
4. SOCKS5 tunnel through each socks5 proxy
Prints a clear DIAGNOSIS at the end so you know what to fix."""
import os, sys, socket, time
HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(HERE, "..", "backend")
os.chdir(BACKEND)
sys.path.insert(0, BACKEND)
os.environ.setdefault("DATABASE_URL", "sqlite:///./smartbell.db")
import httpx
from app.core.config import settings
from app.services import app_settings as A
from app.db.session import session_scope
db = session_scope(); A.apply_overrides(db); db.close()
URL = "https://api.telegram.org/bot0:0/getMe"
TIMEOUT = 10.0

def _tcp_reach(host, port):
    t0 = time.time()
    try:
        s = socket.create_connection((host, int(port)), timeout=5.0)
        s.close()
        return True, int((time.time() - t0) * 1000), None
    except Exception as e:
        return False, int((time.time() - t0) * 1000), type(e).__name__ + ": " + str(e)[:60]

def _test_proxy(p):
    t0 = time.time()
    try:
        tr = httpx.HTTPTransport(retries=0, proxy=p) if p else httpx.HTTPTransport(retries=0)
        with httpx.Client(timeout=TIMEOUT, transport=tr) as c:
            r = c.get(URL)
        return True, r.status_code, int((time.time() - t0) * 1000), None
    except Exception as e:
        return False, 0, int((time.time() - t0) * 1000), type(e).__name__ + ": " + str(e)[:60]

def _parse_host_port(url):
    from urllib.parse import urlparse
    u = urlparse(url)
    return u.hostname, u.port or (1080 if u.scheme == "socks5" else 80)

print("=" * 60)
print("SmartBell Telegram connectivity diagnostic")
print("=" * 60)
print()
print("[1/4] Direct HTTPS to api.telegram.org (no proxy)...")
ok, code, ms, err = _test_proxy(None)
if ok:
    print(" OK - direct works! Telegram not blocked, HTTP", code, "in", ms, "ms")
    direct_works = True
else:
    print(" BLOCKED:", err, "in", ms, "ms")
    direct_works = False
print()
proxies = [p.strip() for p in (settings.TELEGRAM_PROXIES or "").replace(",", "\n").split("\n") if p.strip()]
active = (settings.TELEGRAM_PROXY or "").strip()
if active and active not in proxies:
    proxies.insert(0, active)
socks_proxies = [p for p in proxies if p.startswith("socks5://")]
http_proxies = [p for p in proxies if p.startswith("http://") or p.startswith("https://")]
print("[2/4] Raw TCP reach to each proxy IP...")
tcp_ok = 0
for p in proxies:
    host, port = _parse_host_port(p)
    ok, ms, err = _tcp_reach(host, port)
    mark = "OK " if ok else "FAIL"
    print(" ", mark, host + ":" + str(port), ms, "ms", "" if ok else "-- " + (err or ""))
    if ok: tcp_ok += 1
print(" ", tcp_ok, "/", len(proxies), "proxies reachable at TCP layer")
print()
print("[3/4] SOCKS5 tunnel to Telegram...")
socks_ok = []
for p in socks_proxies:
    ok, code, ms, err = _test_proxy(p)
    mark = "OK " if ok else "FAIL"
    note = "HTTP " + str(code) if ok else (err or "")
    print(" ", mark, p, ms, "ms", note)
    if ok: socks_ok.append(p)
print(" ", len(socks_ok), "/", len(socks_proxies), "SOCKS5 tunnels reached Telegram")
print()
print("[4/4] HTTP CONNECT tunnel to Telegram...")
http_ok = []
for p in http_proxies:
    ok, code, ms, err = _test_proxy(p)
    mark = "OK " if ok else "FAIL"
    note = "HTTP " + str(code) if ok else (err or "")
    print(" ", mark, p, ms, "ms", note)
    if ok: http_ok.append(p)
print(" ", len(http_ok), "/", len(http_proxies), "HTTP CONNECT tunnels reached Telegram")
print()
print("=" * 60)
print("DIAGNOSIS")
print("=" * 60)
if direct_works:
    print("Telegram is REACHABLE DIRECTLY - drop the proxy: set TELEGRAM_PROXY empty in Admin > Messaging.")
elif socks_ok:
    print("Telegram blocked directly, but SOCKS5 tunnels work. Working SOCKS5 proxies:")
    for p in socks_ok: print(" -", p)
    print("Set TELEGRAM_PROXY to the fastest above (Admin > Messaging).")
elif http_ok:
    print("SOCKS5 fails but HTTP CONNECT proxies work. Working HTTP proxies:")
    for p in http_ok: print(" -", p)
elif tcp_ok > 0:
    print("Proxies are TCP-reachable but every TLS handshake to Telegram times out.")
    print("This is classic DPI/SNI filtering of api.telegram.org from your Pi network.")
    print("Fixes:")
    print(" a) Deploy a Cloudflare Worker relay for Telegram Bot API - see scripts/tg_worker.js.")
    print(" b) Route the Pi through WireGuard / a VPN.")
    print(" c) Try a fresh residential proxy pool that has never handled Telegram.")
else:
    print("The Pi cant even reach the proxy IPs at TCP layer. Check outbound firewall / NAT rules.")
