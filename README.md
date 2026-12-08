# We.Simplify test app

A throwaway app used to prove that We.Simplify can deploy, health-check and
back up a small PostgreSQL-backed application on a staging server.

- `GET /` records a row in the `visits` table and shows the greeting and visit count.
- `GET /health` returns 200 only if `SELECT 1` succeeds, otherwise 503.
- Configuration: `DATABASE_URL` (required) and `GREETING` (default `Hello from We.Simplify staging`).
- Listens on `0.0.0.0:8080`.

It holds no secrets and makes no outbound calls: the only connection it opens
is to the database named by `DATABASE_URL`.

Tests use the standard library only: `python3 -m unittest`.

MIT licensed.
