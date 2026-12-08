"""Throwaway test app for We.Simplify staging deploys.

Holds no secrets and makes no outbound calls: the only connection it opens is
to the database named by DATABASE_URL.
"""
import os
import time
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DEFAULT_GREETING = "Hello from We.Simplify staging"


def real_connect():
    import psycopg

    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=5)


def init_db(connect):
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "CREATE TABLE IF NOT EXISTS visits ("
                "id serial PRIMARY KEY, at timestamptz NOT NULL DEFAULT now())"
            )
        conn.commit()
    finally:
        conn.close()


def record_visit(connect):
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO visits DEFAULT VALUES")
            cur.execute("SELECT COUNT(*) FROM visits")
            count = cur.fetchone()[0]
        conn.commit()
        return count
    finally:
        conn.close()


def check_database(connect):
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
            return cur.fetchone()[0] == 1
    finally:
        conn.close()


def make_handler(connect, greeting):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status, body, content_type="text/html; charset=utf-8"):
            data = body.encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/health":
                try:
                    ok = check_database(connect)
                except Exception:
                    ok = False
                self._send(200 if ok else 503, "ok" if ok else "database unavailable", "text/plain")
            elif self.path == "/":
                try:
                    count = record_visit(connect)
                except Exception:
                    self._send(503, "database unavailable", "text/plain")
                    return
                self._send(
                    200,
                    "<!doctype html><title>We.Simplify test app</title>"
                    f"<h1>{escape(greeting)}</h1><p>Visits: {count}</p>",
                )
            else:
                self._send(404, "not found", "text/plain")

        def log_message(self, fmt, *args):
            pass

    return Handler


def main():
    greeting = os.environ.get("GREETING", DEFAULT_GREETING)
    for attempt in range(30):
        try:
            init_db(real_connect)
            break
        except Exception:
            if attempt == 29:
                raise
            time.sleep(2)
    ThreadingHTTPServer(("0.0.0.0", 8080), make_handler(real_connect, greeting)).serve_forever()


if __name__ == "__main__":
    main()
