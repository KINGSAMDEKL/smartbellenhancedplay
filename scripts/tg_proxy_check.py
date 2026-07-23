import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(HERE, "..", "backend")
os.chdir(BACKEND)
sys.path.insert(0, BACKEND)
os.environ.setdefault("DATABASE_URL", "sqlite:///./smartbell.db")
try:
    import socksio
    print("socksio:", "installed")
except Exception as e:
    print("socksio: NOT installed -", e)
from app.core.config import settings
from app.services import app_settings as A
from app.db.session import session_scope
db = session_scope()
A.apply_overrides(db)
db.close()
from app.services import telegram as t
active = settings.TELEGRAM_PROXY or ""
print("active proxy:", active or "(direct)")
print("token set:", bool(settings.TELEGRAM_BOT_TOKEN))
cands = [p.strip() for p in (settings.TELEGRAM_PROXIES or "").replace(",", "\n").split("\n") if p.strip()]
if active and active not in cands:
    cands.insert(0, active)
for p in cands:
    r = t.test_proxy(p, timeout=12.0)
    print(("OK " if r.get("ok") else "FAIL"), p, "-", (r.get("bot") or r.get("error")), r.get("latency_ms"), "ms")
