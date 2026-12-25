from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path

from anichapters.media.media import atomic, Track, choose
from anichapters.core.season import Hit
from anichapters.core.episode import extract_episode_number

VERSION = "7.0"
ENGINE = "spectral-1"
HOME = Path(
    os.environ.get("ANICHAPTERS_HOME")
    or Path(os.environ.get("APPDATA") or Path.home() / ".config") / "AniChapters"
)
HOME.mkdir(exist_ok=True, parents=True)
ROLES = ("cold_open", "opening", "episode", "ending", "after_credits", "custom")
THRESHOLD = 85


def read(path, default):
    try:
        return json.loads(path.read_text("utf8"))
    except (OSError, ValueError):
        return default


def save(path, data):
    atomic(path, json.dumps(data, ensure_ascii=False, indent=2).encode())


def stamp(path):
    s = Path(path).stat()
    return f"{s.st_size}:{s.st_mtime_ns}"


def validate(rows, duration):
    last = -1
    if not rows or rows[0][0] != 0:
        raise ValueError("The first chapter must start at 00:00:00.000")
    for t, name, role in rows:
        if type(t) != int or not last < t < duration:
            raise ValueError("Times must be ordered, unique and inside the episode")
        if not name.strip() or role not in ROLES or any(ord(c) < 32 for c in name):
            raise ValueError("Invalid chapter name or type")
        last = t
    labels = [r for _, _, r in rows if r != "custom"]
    if labels != sorted(set(labels), key=ROLES.index):
        raise ValueError("Check chapter types and order")
    if "episode" not in labels:
        raise ValueError("Keep an Episode chapter after the opening")
    if "after_credits" in labels and "ending" not in labels:
        raise ValueError("After credits requires an ending")


@dataclass
class Episode:
    path: str
    duration: int = 0
    tracks: list = field(default_factory=list)
    selected: int | None = None
    op: Hit | None = None
    ed: Hit | None = None
    rows: list = field(default_factory=list)
    signature: str = ""
    file_stamp: str = ""
    verified: bool = False
    error: str = ""
    origin: str = ""
    number: int | None = None
    absent: list = field(default_factory=list)
    series: str = ""
    release: str = "Unknown"
    omitted: list = field(default_factory=list)
    anime_id: int | None = None
    anime_title: str = ""
    season_number: int | None = None

    @property
    def track(self):
        return choose(self.tracks, self.selected)

    @property
    def reasons(self):
        if self.error:
            return [self.error]
        if not self.rows:
            return ["Pending"]
        if self.verified:
            return []
        problems = []
        for key, hit in (("OP", self.op), ("ED", self.ed)):
            if not hit and key not in self.absent:
                problems.append(key + " missing")
            elif hit and hit.score < THRESHOLD and self.origin != "Community":
                problems.append(key + " uncertain")
        if self.origin == "Watch review":
            problems.append("Confirm watched episode")
        if self.origin == "Community":
            problems.append("Community timing")
        return problems

    def unchanged(self):
        return self.file_stamp == stamp(self.path)

    def build(self, names):
        rows = []

        def add(t, r):
            rows.append((t, names[r], r))

        if self.op:
            if self.op.start > 0:
                add(0, "cold_open")
            add(self.op.start, "opening")
        add(self.op.end if self.op else 0, "episode")
        if self.ed:
            add(self.ed.start, "ending")
            if self.duration - self.ed.end >= 500:
                add(self.ed.end, "after_credits")
        validate(rows, self.duration)
        self.rows = rows

    def confirm(self, rows):
        validate(rows, self.duration)

        def update(role, old):
            for i, (t, _, r) in enumerate(rows):
                if r == role:
                    end = rows[i + 1][0] if i + 1 < len(rows) else self.duration
                    if old and (old.start, old.end) == (t, end):
                        return old
                    return Hit(t, end, 0, "manual")

        self.op = update("opening", self.op)
        self.ed = update("ending", self.ed)
        self.absent = [k for k, v in (("OP", self.op), ("ED", self.ed)) if not v]
        self.rows = list(rows)
        self.omitted = []
        self.verified = True
        self.error = ""
        self.origin = "Reviewed"

    def timing(self):
        return {
            k: asdict(v) if v else None for k, v in (("op", self.op), ("ed", self.ed))
        } | {"absent": self.absent, "omitted": self.omitted}

    def load_timing(self, data, names):
        def decode(v):
            if v is None:
                return None
            h = Hit(**v)
            if any(type(n) != int for n in [h.start, h.end, h.score]) or not (
                0 <= h.start < h.end <= self.duration and 0 <= h.score <= 100
            ):
                raise ValueError("Invalid interval")
            if h.source not in ("manual", "theme", "season", "credits"):
                raise ValueError("Invalid source")
            if h.source == "credits" and h.title == "Rolling credits":
                raise ValueError("Legacy credit marker")
            return h

        if type(data) is not dict or not isinstance(data.get("absent"), list):
            raise ValueError("Invalid payload")
        op, ed = decode(data["op"]), decode(data["ed"])
        if any(k not in ("OP", "ED") for k in data["absent"]):
            raise ValueError("Invalid labels")
        if (op and "OP" in data["absent"]) or (ed and "ED" in data["absent"]):
            raise ValueError("Conflicting data")
        if (ed and ed.start == 0) or (
            op and (op.end >= self.duration or (ed and op.end >= ed.start))
        ):
            raise ValueError("Overlapping chapters")
        if not op and not ed and set(data["absent"]) != {"OP", "ED"}:
            raise ValueError("Empty")
        self.op, self.ed, self.absent = op, ed, list(data["absent"])
        self.omitted = [tag for tag in self.absent if tag in data.get("omitted", [])]
        self.build(names)

    @classmethod
    def from_dict(cls, d):
        e = cls(**d)
        e.tracks = [Track(**t) for t in e.tracks]
        for key in ("op", "ed"):
            if d[key]:
                setattr(e, key, Hit(**d[key]))
        if any(h and (h.source == "embedded" or (h.source == "credits" and h.title == "Rolling credits"))
               for h in (e.op, e.ed)):
            return cls(e.path, selected=e.selected, number=e.number)
        if e.rows:
            validate(e.rows, e.duration)
        if not Path(e.path).is_file() or not e.unchanged():
            return new_episode(e.path)
        return e


def new_episode(path):
    return Episode(str(Path(path).resolve()), number=extract_episode_number(path))
