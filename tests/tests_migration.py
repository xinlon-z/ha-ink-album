"""Verify migration using the packaged application and an isolated copy."""

import hashlib
import sqlite3
from contextlib import closing


def verify_import(root, album):
    from ink_album.migration import import_once
    from ink_album.storage import Album

    original = root / "import.sqlite"
    checksum = root / "import.sha256"
    dest = root / "restored" / "album.sqlite"
    album.put(enabled=True, pending=2, pick=3, style="B1", mode="shuffle", queue=[2, 1])
    with closing(sqlite3.connect(original)) as source:
        album.db.backup(source)
    legacy = root / "legacy.sqlite"
    with closing(sqlite3.connect(legacy)) as db:
        album.db.backup(db)
        db.execute("PRAGMA user_version=0")
        db.execute("DELETE FROM prefs WHERE k='interval'")
        db.commit()
    upgraded = Album(legacy)
    with closing(upgraded.db):
        assert upgraded.settings()["interval"] == 5
        assert upgraded.photos() == album.photos()
        assert upgraded.settings()["queue"] == [2, 1]
        assert upgraded.settings()["enabled"]
        assert upgraded.db.execute("PRAGMA user_version").fetchone()[0] == 1
    checksum.write_text("wrong")
    try:
        import_once(root, dest)
    except ValueError:
        assert not dest.exists()
    else:
        raise AssertionError("Accepted a bad checksum")
    checksum.write_text(hashlib.sha256(original.read_bytes()).hexdigest())
    import_once(root, dest)
    restored = Album(dest)
    with closing(restored.db):
        assert restored.photos() == album.photos()
        for row in album.photos():
            assert restored.entry(row["id"]) == album.entry(row["id"])
        state = restored.settings()
        assert not state["enabled"] and state["pending"] is None
        for key in ("interval", "pick", "last", "mode", "queue", "style"):
            assert state[key] == album.settings()[key]
        restored.put(style="B2")
        import_once(root, dest)
        assert restored.settings()["style"] == "B2"
    assert checksum.read_text() == hashlib.sha256(original.read_bytes()).hexdigest()
