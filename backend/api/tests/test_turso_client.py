import unittest
from pathlib import Path
import tempfile

from turso_client import Database, decode_value, encode_value, split_statements


class TursoClientTests(unittest.TestCase):
    def test_value_roundtrip(self):
        for value in [None, 0, -42, 3.14, "hello", b"\x00\xff"]:
            self.assertEqual(decode_value(encode_value(value)), value)

    def test_split_statements_ignores_comments(self):
        sql = "-- comment\nCREATE TABLE a (x INT);\n-- another\nCREATE INDEX i ON a(x);"
        self.assertEqual(len(split_statements(sql)), 2)

    def test_schema_and_queries_on_local_libsql(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(f"file:{Path(tmp) / 'hush.db'}")
            try:
                self.assertEqual(db.backend_name, "sqlite")
                db.init_schema()
                rooms = db.rows("SELECT slug FROM rooms ORDER BY slug")
                self.assertEqual(len(rooms), 6)
                db.execute(
                    "INSERT INTO identities (pk, dh_pk, first_seen, last_seen) VALUES (?,?,?,?)",
                    ["pubkey", "dhkey", 100, 100],
                )
                self.assertEqual(
                    db.one("SELECT dh_pk FROM identities WHERE pk = ?", ["pubkey"])["dh_pk"],
                    "dhkey",
                )
                res = db.pipeline(
                    [
                        ("UPDATE identities SET last_seen = ? WHERE pk = ?", [200, "pubkey"]),
                        ("SELECT last_seen FROM identities WHERE pk = ?", ["pubkey"]),
                    ]
                )
                self.assertEqual(res[1]["rows"][0]["last_seen"], 200)
            finally:
                db.close()


if __name__ == "__main__":
    unittest.main()
