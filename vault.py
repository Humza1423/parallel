"""One encrypted local database; includes private weights, reviews and run events."""

import json
import secrets
from pathlib import Path
from threading import RLock

from sqlcipher3 import dbapi2 as sql

from examples import examples


def unlock():
    from keyring.backends.macOS import Keyring

    folder = Path.home() / "Library/Application Support/Parallel Studio"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / "studio.sqlite"
    ring = Keyring()
    user = "studio-v1"
    secret = ring.get_password("Parallel Studio", user)
    if not secret:
        if path.exists():
            raise RuntimeError(
                "Unlock Parallel Studio in Keychain before opening your archive"
            )
        secret = secrets.token_hex(32)
        ring.set_password("Parallel Studio", user, secret)
    return Vault(path, bytes.fromhex(secret))


class Vault:
    def __init__(self, path=":memory:", key=None):
        self.lock = RLock()
        self.persistent = str(path) != ":memory:"
        if self.persistent and (not key or len(key) != 32):
            raise ValueError("A 256-bit vault key is required")
        self.conn = sql.connect(str(path), check_same_thread=False)
        if key:
            self.conn.execute(f"""PRAGMA key = "x'{key.hex()}'" """)
        if not self.conn.execute("PRAGMA cipher_version").fetchone():
            raise RuntimeError("SQLCipher required")
        self.conn.executescript("""
        PRAGMA temp_store=MEMORY;
        PRAGMA secure_delete=ON;
        CREATE TABLE IF NOT EXISTS records(kind TEXT, id TEXT, owner TEXT, value BLOB,
            PRIMARY KEY(kind,id));
        """)
        for c in examples():
            if not self.get("conversation", c["id"]):
                self.put("conversation", c)
        for kind in ("run", "job"):
            for item in self.all(kind):
                if item["status"] in ("queued", "running"):
                    item.update(
                        status="failed",
                        error="Mac service restarted. Start a new run to continue.",
                    )
                    for branch in item.get("branches", []):
                        if branch["status"] in ("running", "queued"):
                            branch["status"] = "failed"
                    self.put(kind, item)

    def get(self, kind, id):
        with self.lock:
            row = self.conn.execute(
                "SELECT value FROM records WHERE kind=? AND id=?", (kind, id)
            ).fetchone()
            if row:
                return row[0] if kind == "weights" else json.loads(row[0])

    def all(self, kind, owner=None):
        with self.lock:
            return [
                json.loads(r[0])
                for r in self.conn.execute(
                    "SELECT value FROM records WHERE kind=? AND (? IS NULL OR owner=?) ORDER BY rowid DESC",
                    (kind, owner, owner),
                )
            ]

    def put(self, kind, obj, *, blob=None):
        with self.lock, self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO records VALUES(?,?,?,?)",
                (
                    kind,
                    obj["id"],
                    obj.get("conversationId", obj["id"]),
                    blob if blob is not None else json.dumps(obj, allow_nan=False),
                ),
            )

    def replace(self, conversation, *, wipe=False, revoke=False, delete=False):
        with self.lock, self.conn:
            cid = conversation["id"]
            if wipe or delete:
                self.conn.execute("DELETE FROM records WHERE owner=?", (cid,))
            elif revoke:
                self.conn.execute(
                    "DELETE FROM records WHERE owner=? AND kind IN ('weights','review','job')",
                    (cid,),
                )
            if not delete:
                self.conn.execute(
                    "INSERT OR REPLACE INTO records VALUES('conversation',?,?,?)",
                    (cid, cid, json.dumps(conversation)),
                )
