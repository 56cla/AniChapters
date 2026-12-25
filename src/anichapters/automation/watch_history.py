import hashlib
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from anichapters.core.project import HOME


def media_key(path):
    with Path(path).open("rb") as stream:
        before = os.fstat(stream.fileno())
        size = before.st_size
        block = 16384
        digest = hashlib.blake2b(digest_size=24)
        digest.update(size.to_bytes(8, "big"))
        if size <= 5 * block:
            digest.update(stream.read(size))
        else:
            for i in range(5):
                stream.seek((size - block) * i // 4)
                digest.update(stream.read(block))
        after = Path(path).stat()
        if not os.path.samestat(before, after) or (size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise OSError("File changed while checking watch history")
        return digest.digest()


class History:
    def __init__(self, folder=None):
        self.path = (folder or HOME) / "watch-history.sqlite"
        self.recent = set()

    def claim(self, key):
        if key in self.recent:
            return False
        try:
            with closing(sqlite3.connect(self.path, timeout=.15)) as db, db:
                db.execute("CREATE TABLE IF NOT EXISTS handled (token BLOB PRIMARY KEY) WITHOUT ROWID")
                first = db.execute("INSERT OR IGNORE INTO handled VALUES (?)", (key,)).rowcount == 1
        except sqlite3.Error:
            first = True
        self.recent.add(key)
        return first


history = History()


def remember_output(*paths):
    for path in paths:
        try:
            history.claim(media_key(path))
        except OSError:
            continue
