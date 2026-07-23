# Database migrations (Alembic)

SmartBell uses [Alembic](https://alembic.sqlalchemy.org/) for versioned schema
changes. The migration environment reads `DATABASE_URL` from the application
settings (`app/core/config.py`), so migrations always target the same database
the app uses — SQLite in development, PostgreSQL in production.

## Common commands

Run these from the `backend/` directory (with the virtualenv active):

```bash
# Apply all pending migrations (use this on deploy)
alembic upgrade head

# Create a new migration after changing the ORM models
alembic revision --autogenerate -m "describe the change"

# Roll back the most recent migration
alembic downgrade -1

# Show the current DB revision / history
alembic current
alembic history
```

## Development vs production

- **Development (SQLite):** `app/main.py` auto-creates tables on boot for a
  zero-setup start, so you don't strictly need to run migrations locally.
- **Production:** the app does **not** auto-create or alter the schema. Run
  `alembic upgrade head` as part of every deploy (the provided Docker image and
  `docker-compose` do this automatically via the entrypoint).

## Adopting Alembic on an existing (already-seeded) database

If you have a database that predates Alembic (its tables were created by the old
`create_all` + `_ensure_*` logic), mark it as already at the initial revision
**without** re-running the migration, then upgrade normally afterwards:

```bash
alembic stamp head      # tell Alembic this DB already matches the initial schema
# ... future migrations then apply cleanly with: alembic upgrade head
```
