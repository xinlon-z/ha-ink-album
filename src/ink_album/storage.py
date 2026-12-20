"""SQLite album and playback cursor. Only the event loop accesses this connection."""

import json
import random
import shutil
import sqlite3


def valid_interval(value):
    return type(value) is int and 5 <= value <= 10080 and value % 5 == 0


class PhotoNotFound(LookupError):
    pass


class Album:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.directory = path.parent
        self.db = sqlite3.connect(path)
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version > 1:
            self.db.close()
            raise ValueError("Album requires a newer version of Ink Album")
        self.db.executescript("""CREATE TABLE IF NOT EXISTS photos(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT,pos INTEGER,crop TEXT,src BLOB,thumb BLOB);
CREATE TABLE IF NOT EXISTS prefs(k TEXT PRIMARY KEY,v TEXT);
""")

        if version == 0:
            # Upgrade unversioned 1.x databases in place without rewriting image blobs.
            with self.db:
                self.db.execute("INSERT OR IGNORE INTO prefs VALUES ('interval', '5')")
                self.db.execute("PRAGMA user_version = 1")

    def put(self, **items):
        with self.db:
            self.db.executemany(
                "INSERT OR REPLACE INTO prefs VALUES(?,?)",
                [(k, json.dumps(v)) for k, v in items.items()],
            )

    def settings(self):
        s = dict(
            style="B2",
            mode="order",
            last=None,
            queue=[],
            pick=None,
            reading=["23.6", "56.2"],
            result="Waiting for device",
            sent="",
            sampled="",
            refreshed_at=0,
            interval=5,
            enabled=False,
        )
        s.update({k: json.loads(v) for k, v in self.db.execute("SELECT * FROM prefs")})
        return s

    def ids(self):
        return [row[0] for row in self.db.execute("SELECT id FROM photos ORDER BY pos,id")]

    def contains(self, photo):
        return (
            self.db.execute("SELECT 1 FROM photos WHERE id=?", (photo,)).fetchone() is not None
        )

    def photo_bytes(self):
        # SQLite reads BLOB lengths without loading the images.
        return self.db.execute(
            "SELECT coalesce(sum(length(src) + length(thumb)), 0) FROM photos"
        ).fetchone()[0]

    def disk_space(self):
        try:
            usage = shutil.disk_usage(self.directory)
        except OSError:
            return None
        return dict(used=usage.used, free=usage.free)

    def photos(self):
        return [
            dict(id=i, name=n, crop=json.loads(c))
            for i, n, c in self.db.execute("SELECT id,name,crop FROM photos ORDER BY pos,id")
        ]

    def select(self, s, ids):
        if s["pick"] in ids:
            return s["pick"]
        if s["mode"] == "order":
            return ids[(ids.index(s["last"]) + 1) % len(ids)] if s["last"] in ids else ids[0]
        available = set(ids)
        q = [i for i in s["queue"] if i in available]
        if not q:
            q = ids.copy()
            random.shuffle(q)
            if len(q) > 1 and q[0] == s["last"]:
                q.reverse()
            self.put(queue=q)
        return q[0]

    def add(self, name, pair):
        with self.db:
            row = self.db.execute(
                "INSERT INTO photos(name,pos,crop,src,thumb) VALUES(?,(SELECT coalesce(max(pos),0)+1 FROM photos),'{}',?,?)",
                (name, *pair),
            )
        self.put(queue=[])
        return row.lastrowid

    def entry(self, i):
        r = self.db.execute("SELECT src,crop FROM photos WHERE id=?", (i,)).fetchone()
        if not r:
            raise PhotoNotFound(i)
        return r[0], json.loads(r[1])

    def asset(self, i, thumbnail):
        column = "thumb" if thumbnail else "src"
        row = self.db.execute(f"SELECT {column} FROM photos WHERE id=?", (i,)).fetchone()
        if not row:
            raise PhotoNotFound(i)
        return row[0]

    def edit(self, op, i, d):
        ids = self.ids()
        if i not in ids:
            raise PhotoNotFound(i)
        with self.db:
            if op == "pick":
                self.put(pick=i)
            elif op == "crop":
                self.db.execute(
                    "UPDATE photos SET crop=? WHERE id=?", (json.dumps(d["crop"]), i)
                )
            elif op == "remove":
                self.db.execute("DELETE FROM photos WHERE id=?", (i,))
                s = self.settings()
                self.put(
                    pick=None if s["pick"] == i else s["pick"],
                    queue=[item for item in s["queue"] if item != i],
                )
            elif op == "move":
                n = ids.index(i)
                ids.remove(i)
                ids.insert(max(0, min(len(ids), n + int(d["step"]))), i)
                self.db.executemany("UPDATE photos SET pos=? WHERE id=?", enumerate(ids))
            else:
                raise ValueError("Invalid operation")
