import hashlib
import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from anichapters.core.project import HOME, ENGINE, validate
from anichapters.database import cloud


def index_key(e):

    try:
        size = Path(e.path).stat().st_size
        key = hashlib.sha256(
            repr((ENGINE, e.path, e.file_stamp, e.track.index)).encode()
        )
        with open(e.path, "rb") as f:
            for pos in (0, size // 2, max(0, size - 32768)):
                f.seek(pos)
                key.update(f.read(32768))
        return key.hexdigest()
    except OSError:
        return ""


class Library:
    def __init__(self, root=HOME):
        self.db = Path(root) / "variants.sqlite"
        with self.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS variants(
             id TEXT PRIMARY KEY, timing TEXT, rows_json TEXT, verified INT, updated TEXT DEFAULT CURRENT_TIMESTAMP)""")

            db.execute("""CREATE TABLE IF NOT EXISTS audio_index(
                id TEXT PRIMARY KEY, signature TEXT NOT NULL)""")

    def indexed(self, key, signature=None):
        with self.connect() as db:
            if signature:
                db.execute(
                    "INSERT OR REPLACE INTO audio_index VALUES (?,?)", (key, signature)
                )
            else:
                row = db.execute(
                    "SELECT signature FROM audio_index WHERE id=?", (key,)
                ).fetchone()
                return row[0] if row else ""

    @contextmanager
    def connect(self):

        with closing(sqlite3.connect(self.db, timeout=10)) as conn, conn:
            yield conn

    def clear_automatic(self):
        with self.connect() as db:
            count = db.execute("DELETE FROM variants WHERE verified=0").rowcount
            db.execute("DELETE FROM audio_index")
            return count

    def stats(self):
        with self.connect() as db:
            return db.execute(
                "SELECT COUNT(*), COALESCE(SUM(verified),0) FROM variants"
            ).fetchone()

    def identity(self, e, file_key=None):

        signature = e.signature
        if not signature:
            key = file_key or index_key(e)
            if not key:
                return None
            signature = "file:" + key
        return json.dumps(
            [
                ENGINE,
                signature,
                e.duration,
                e.track.index,
                e.release,
                e.series,
                e.number,
            ]
        )

    def store(self, e):
        identity = self.identity(e)
        if (
            not identity
            or (not e.signature and not e.verified)
            or not (e.op or e.ed or e.verified or len(e.absent) == 2)
        ):
            return
        validate(e.rows, e.duration)
        with self.connect() as db:
            db.execute(
                """INSERT INTO variants(id,timing,rows_json,verified) VALUES(?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET timing=excluded.timing,rows_json=excluded.rows_json,
                verified=excluded.verified,updated=CURRENT_TIMESTAMP WHERE excluded.verified>=variants.verified""",
                (
                    identity,
                    json.dumps(e.timing()),
                    json.dumps(e.rows),
                    int(e.verified),
                ),
            )

    def load(self, e, names, file_key=None):
        with self.connect() as db:
            row = db.execute(
                "SELECT timing,rows_json,verified FROM variants WHERE id=?",
                (self.identity(e, file_key),),
            ).fetchone()
        if not row:
            return False
        try:
            payload = json.loads(row[0])
            rows = json.loads(row[1])
            validate(rows, e.duration)
            e.load_timing(payload, names)
            e.verified = bool(row[2])
            if e.verified:
                e.rows = rows
            e.origin = "Local"
            return True
        except (ValueError, KeyError, TypeError, AttributeError, IndexError):
            return False


def remote_fields(e):
    if not e.signature or not e.series or e.number is None:
        raise ValueError("Choose a series and episode first")
    return dict(
        series=e.series,
        episode=e.number,
        duration_ms=e.duration,
        fingerprint=e.signature,
        track=e.track.index,
        release_type=e.release,
        engine=ENGINE,
    )


def publish(e):
    if not e.verified or not e.unchanged():
        raise ValueError("Confirm current chapters before sharing")
    return cloud.insert_rows([cloud.submission(e, reviewed=True)])
