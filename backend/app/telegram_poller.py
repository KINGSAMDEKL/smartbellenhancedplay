"""
Standalone Telegram long-poll runner.

Runs the Telegram bot's ``getUpdates`` loop in its own process, independent of
the web backend, so it can be started/stopped and its logs watched on their own:

    python -m app.telegram_poller          # from the backend/ directory
    # or:  bash scripts/run_telegram_poll.sh

Only ONE poller may consume ``getUpdates`` per bot token, so when this runs the
web backend must have ``TELEGRAM_POLL_IN_PROCESS=false`` (the systemd backend
unit sets this automatically).

The bot token may live in ``backend/.env`` (``TELEGRAM_BOT_TOKEN``) or in the
database (Admin → Messaging). This runner applies the DB-backed overrides on
start; if you change the token in the admin UI, restart this process.
"""
from __future__ import annotations

import logging
import signal
import threading

from app.core.logging import setup_logging

setup_logging()
log = logging.getLogger("telegram.poller")

_stop = threading.Event()


def main() -> int:
    from app.services import telegram
    # Load DB-backed settings (token/proxy/admin ids) onto the live config.
    try:
        from app.services import app_settings
        from app.db.session import session_scope
        db = session_scope()
        try:
            app_settings.apply_overrides(db)
        finally:
            db.close()
    except Exception:
        log.exception("could not apply DB setting overrides (continuing with env config)")

    if not telegram.enabled():
        log.warning(
            "Telegram is not enabled — no bot token found in the environment or "
            "database. Set TELEGRAM_BOT_TOKEN (backend/.env) or configure it in "
            "Admin > Messaging, then restart this poller."
        )
        # Stay alive so the service doesn't crash-loop; restart after configuring.
    else:
        telegram.start_polling()
        log.info("Telegram poller started. Watching for updates… (Ctrl+C to stop)")

    def _handle_signal(signum, _frame):
        log.info("signal %s received — stopping Telegram poller", signum)
        _stop.set()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    _stop.wait()
    try:
        telegram.stop_polling()
    except Exception:
        pass
    log.info("Telegram poller stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
