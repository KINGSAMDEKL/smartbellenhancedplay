"""One-off: clear any stored TELEGRAM_PROXY / TELEGRAM_PROXIES rows from the
app_settings table so the fresh defaults in backend/app/core/config.py take
effect. Run on the Pi after pulling a new proxy list."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(HERE, "..", "backend")
os.chdir(BACKEND)
sys.path.insert(0, BACKEND)
os.environ.setdefault("DATABASE_URL", "sqlite:///./smartbell.db")
from sqlalchemy import select, delete
from app.db.session import session_scope
from app.models.db_models import AppSetting
db = session_scope()
try:
    keys = ["TELEGRAM_PROXY", "TELEGRAM_PROXIES"]
    rows = db.scalars(select(AppSetting).where(AppSetting.key.in_(keys))).all()
    n = len(rows)
    for r in rows:
        db.delete(r)
    db.commit()
    print("Removed", n, "stored proxy override row(s). The defaults from config.py will now apply on next restart.")
finally:
    db.close()
