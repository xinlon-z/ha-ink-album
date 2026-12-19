"""Import a trusted, standalone Ink Album database once, before first startup."""

import hashlib
import json
import logging
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from .images import params
from .storage import Album, valid_interval

logger = logging.getLogger(__name__)
PHOTO_COLUMNS = "id, name, pos, crop, src, thumb"
PREFERENCES = ("style", "mode", "queue", "last", "pick", "interval")


def copy_album(source: sqlite3.Connection, target: Album) -> int:
    source.execute("PRAGMA trusted_schema=OFF")
    if source.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("Source database failed integrity check")
    preferences = {
        k: json.loads(v) for k, v in source.execute("SELECT k,v FROM prefs") if k in PREFERENCES
    }
    if preferences.get("style", "B2") not in ("B1", "B2") or preferences.get(
        "mode", "order"
    ) not in ("order", "shuffle"):
        raise ValueError("Invalid display preferences")
    if not valid_interval(preferences.get("interval", 5)):
        raise ValueError("Invalid interval")
    count = 0
    # Copy data, never database triggers, views or connection credentials.
    with target.db:
        for row in source.execute(f"SELECT {PHOTO_COLUMNS} FROM photos ORDER BY id"):
            params(json.loads(row[3]))
            target.db.execute(f"INSERT INTO photos({PHOTO_COLUMNS}) VALUES(?,?,?,?,?,?)", row)
            count += 1
    target.put(
        **preferences,
        initialized=True,
        enabled=False,
        pending=None,
        result="Imported. Frame paused",
    )
    # Compare every column, including both image blobs, after committing.
    for row in source.execute(f"SELECT {PHOTO_COLUMNS} FROM photos"):
        saved = target.db.execute(
            f"SELECT {PHOTO_COLUMNS} FROM photos WHERE id=?", (row[0],)
        ).fetchone()
        if saved != row:
            raise ValueError("Photo verification failed")
    settings = target.settings()
    if any(settings[k] != v for k, v in preferences.items()):
        raise ValueError("Preference verification failed")
    if target.db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("Destination database failed integrity check")
    return count


def import_once(folder: Path, destination: Path) -> None:
    source = folder / "import.sqlite"
    checksum = folder / "import.sha256"
    if destination.exists() or not (source.exists() or checksum.exists()):
        return
    if (
        not source.is_file()
        or not checksum.is_file()
        or source.is_symlink()
        or checksum.is_symlink()
    ):
        raise ValueError("Expected import.sqlite and import.sha256 as regular files")
    with source.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != checksum.read_text().strip():
        raise ValueError("Import checksum mismatch")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        snapshot = Path(tmp) / "album.sqlite"
        target = Album(snapshot)
        with (
            closing(target.db),
            closing(sqlite3.connect(source.as_uri() + "?mode=ro&immutable=1", uri=True)) as db,
        ):
            count = copy_album(db, target)
        # Atomic no-clobber installation, even if a second process started.
        os.link(snapshot, destination)
    logger.info(
        "Verified %d photos, crops, order and playback settings. Source SHA256 %s. Playback paused.",
        count,
        digest,
    )
