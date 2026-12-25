import re
import unicodedata
from rapidfuzz.fuzz import ratio as similarity
from pathlib import PurePosixPath
from anichapters.api.api_animethemes import suggest_title, search_anime

ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth".split()
SEASON = re.compile(
    r"(?ix)(?<![^\W_])(?:s(?:eason)?[ ._-]*0*(\d{1,2})(?=e\d|\W|_|$)|0*(\d{1,2})(?:st|nd|rd|th)[ ._-]*season\b|("
    + "|".join(ORDINALS)
    + r")[ ._-]+season\b|(\d{1,2})x\d{2,4}\b)"
)
YEAR = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d|[pi])", re.I)


def key(s):
    return "".join(
        c for c in unicodedata.normalize("NFKD", s.casefold()) if c.isalnum()
    )


def season(s):
    match = SEASON.search(s)
    if not match:
        return None
    if match[3]:
        return ORDINALS.index(match[3].lower()) + 1
    return int(match[1] or match[2] or match[4])


def hints(path):
    f = PurePosixPath(str(path).replace("\\", "/"))
    name = suggest_title(f)
    info = re.sub(
        r"\[[^\]]*(?:\d{3,4}p|x26[45]|BluRay)[^\]]*\]", "", f.stem, flags=re.I
    )
    number = season(info) or season(f.parent.name)
    year = YEAR.search(info)
    return name, number, int(year[1]) if year and year[1] != name else None


def aliases(hit):
    for v in (
        hit.get("name"),
        hit.get("english"),
        hit.get("slug", "").replace("_", " "),
    ):
        if v:
            yield re.sub(r"(?i)\s*\((?:TV|(?:19|20)\d{2})\)$", "", v).strip()


def candidates(query, hits, number=None, year=None, partial=False):
    target = key(query)
    if not target:
        return [], False
    ranked = {}
    for h in hits:
        names = list(aliases(h))
        numeric = next((season(t) for t in names if season(t)), None)
        if numeric is None:
            for name in names:
                tail = re.fullmatch(r"(.+?)\s+([2-9])", name)
                if tail and key(tail[1]) == target:
                    numeric = int(tail[2])
        score = 0
        for alias in names:
            raw = key(alias)
            root = key(SEASON.sub("", alias))
            if (
                raw == target
                or root == target
                or (numeric and raw == target + str(numeric))
            ):
                score = 1
                break
            if partial and len(target) >= 3 and raw.startswith(target):
                score = max(score, 0.76)
            if min(len(target), len(root)) >= 6 and root[:2] == target[:2]:
                ratio = similarity(target, root) / 100
                if ratio >= 0.86:
                    score = max(score, ratio)
        if not score:
            continue
        if number and (numeric or 1) != number:
            continue
        ranked[h["slug"]] = (score, numeric or 1, h)
    found = sorted(ranked.values(), key=lambda x: (-x[0], x[1], x[2].get("year") or 0))
    if not found:
        return [], False
    if found[0][0] == 1 and not partial:
        found = [x for x in found if x[0] == 1]
    if year and not partial:
        year_hits = [x for x in found if str(x[2].get("year")) == str(year)]
        if year_hits:
            found = year_hits
    return [x[2] for x in found], len(found) == 1 and found[0][0] == 1 and (
        not year or str(found[0][2].get("year")) == str(year)
    ) and (bool(number) or found[0][1] == 1)


def identify(paths):
    data = [hints(p) for p in paths]
    query = data[0][0]
    numbers = {x[1] for x in data if x[1]}
    years = {x[2] for x in data if x[2]}
    if (
        not query
        or len({key(x[0]) for x in data}) != 1
        or len(numbers) > 1
        or len(years) > 1
    ):
        return query, [], False
    hits = search_anime(query)
    number = next(iter(numbers), None)
    year = next(iter(years), None)
    results, sure = candidates(query, hits, number, year)
    if not results and number:
        results, _ = candidates(query, hits)
    return query, results, sure
