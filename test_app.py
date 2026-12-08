import http.client
import re
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

import app


class FakeCursor:
    def __init__(self, db):
        self.db = db
        self.result = None

    def execute(self, sql, params=None):
        if self.db.fail:
            raise RuntimeError("database down")
        self.db.statements.append(sql)
        if sql.strip().upper().startswith("INSERT INTO VISITS"):
            self.db.visits += 1
        if "COUNT(*)" in sql.upper():
            self.result = (self.db.visits,)
        elif sql.strip().upper() == "SELECT 1":
            self.result = (1,)

    def fetchone(self):
        return self.result

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeConnection:
    def __init__(self, db):
        self.db = db

    def cursor(self):
        return FakeCursor(self.db)

    def commit(self):
        pass

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeDb:
    def __init__(self, fail=False):
        self.fail = fail
        self.visits = 0
        self.statements = []

    def connect(self):
        if self.fail:
            raise RuntimeError("database down")
        return FakeConnection(self)


def serve(db, greeting="Hello from We.Simplify staging"):
    handler = app.make_handler(db.connect, greeting)
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def get(server, path):
    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1])
    conn.request("GET", path)
    resp = conn.getresponse()
    body = resp.read().decode()
    conn.close()
    return resp.status, body


class AppTests(unittest.TestCase):
    def run_server(self, db, greeting="Hello from We.Simplify staging"):
        server = serve(db, greeting)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def test_health_200_when_database_answers(self):
        status, _ = get(self.run_server(FakeDb()), "/health")
        self.assertEqual(status, 200)

    def test_health_503_when_database_fails(self):
        status, _ = get(self.run_server(FakeDb(fail=True)), "/health")
        self.assertEqual(status, 503)

    def test_root_records_visit_and_shows_count_and_greeting(self):
        db = FakeDb()
        server = self.run_server(db, "Hi there")
        get(server, "/")
        status, body = get(server, "/")
        self.assertEqual(status, 200)
        self.assertEqual(db.visits, 2)
        self.assertIn("Hi there", body)
        self.assertIn("Visits: 2", body)

    def test_greeting_is_html_escaped(self):
        server = self.run_server(FakeDb(), "<script>alert(1)</script>")
        _, body = get(server, "/")
        self.assertNotIn("<script>", body)
        self.assertIn("&lt;script&gt;", body)

    def test_unknown_path_is_404(self):
        status, _ = get(self.run_server(FakeDb()), "/nope")
        self.assertEqual(status, 404)

    def test_init_db_creates_table(self):
        db = FakeDb()
        app.init_db(db.connect)
        self.assertTrue(any("CREATE TABLE IF NOT EXISTS visits" in s for s in db.statements))

    def test_no_outbound_hosts_in_source(self):
        source = Path(app.__file__).read_text()
        self.assertEqual(re.findall(r"https?://", source), [])
        self.assertEqual(re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", source.replace("0.0.0.0", "")), [])
        for banned in ("urllib", "requests", "socket", "smtplib", "ftplib"):
            self.assertNotIn("import " + banned, source)
        self.assertEqual(re.findall(r"os\.environ[^\n]*", source).__len__(), 2)
        self.assertIn("DATABASE_URL", source)


if __name__ == "__main__":
    unittest.main()
