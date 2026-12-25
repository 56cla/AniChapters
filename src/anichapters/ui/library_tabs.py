from dataclasses import asdict
from pathlib import Path
from anichapters.api.identify import hints, key
from PySide6 import QtCore as C, QtWidgets as W


from functools import lru_cache


@lru_cache(maxsize=4096)
def identity(path):
    name, number, year = hints(path)
    return (key(name) or str(Path(path).parent).casefold(), number, year)


def title(group):
    name, number, year = hints(group["episodes"][0].path)
    display = group["series"].get("name") or name or Path(group["episodes"][0].path).parent.name
    if not group["series"]:
        if number:
            display += f"  ·  S{number:02}"
        if year:
            display += f"  ({year})"
    return display


def videos():
    folder = C.QStandardPaths.writableLocation(C.QStandardPaths.MoviesLocation)
    return folder or str(Path.home() / "Videos")


class Lists:
    fields = ("episodes", "target_dir", "saved_copies", "edited", "series", "themes", "visited")

    def snapshot(self):
        return {k: getattr(self, k) for k in self.fields}

    def groups(self):
        if not self.episodes:
            return []
        self.shelves[self.active] = self.snapshot()
        return self.shelves

    def route(self, episode):
        if not self.episodes:
            return False
        match = identity(episode.path)
        for i, group in enumerate(self.groups()):
            if identity(group["episodes"][0].path) == match:
                if i == self.active:
                    return False
                group["episodes"].append(episode)
                return True
        self.shelves.append(dict(episodes=[episode], target_dir=None, saved_copies={},
                                edited={}, series={}, themes=None, visited=False))
        return True

    def fit_cards(self):
        if not self.card_rows:
            return
        full = sum(c.height() + 6 for c in self.card_rows) - 6
        self.card_scroll.setFixedHeight(min(full, max(104, self.height() - 452), int(self.height() * .47)))

    def reveal_card(self):
        self.cards.activate()
        self.card_scroll.ensureWidgetVisible(self.hero, 0, 0)

    def prepare_cards(self):
        from anichapters.ui.picker import submit
        from anichapters.api.identify import identify
        if getattr(self, "pending_card", None) or not self.config.get("auto_title", True):
            return
        for i, group in enumerate(self.groups()):
            if i == self.active or group["visited"] or group["series"]:
                continue
            files = tuple(e.path for e in group["episodes"] if not e.error)
            if not files or files in self.card_attempts or any(e.rows for e in group["episodes"]):
                continue
            self.pending_card = files
            self.card_attempts.add(files)

            def lookup():
                query, hits, sure = identify(files)
                if not sure:
                    return dict(query=query, hits=hits)
                return card_details(hits[0])

            submit(0, "card", lookup, self.card_ready)
            break

    def switch(self, index, restore=False):
        if self.worker or (not restore and index == self.active):
            return
        if not restore:
            self.groups()
        self.active = index
        for k, v in self.shelves[index].items():
            setattr(self, k, v)
        self.grid.clearSelection()
        self.filter.setChecked(False)
        self.auto_merge.setChecked(False)
        self.save_mode.setCurrentIndex(0)
        self.progress.setValue(0)
        self.render()
        self.persist()
        self.log(title(self.snapshot()))
        self.grid.setFocus()
        if not self.visited and not self.series:
            self.log("Select Search AnimeThemes to confirm the title, or analyze offline.")

    def session_data(self):
        def pack(g):
            return dict(series=g["series"], episodes=[asdict(e) for e in g["episodes"]],
                        destination=str(g["target_dir"]) if g["target_dir"] else None,
                        saved_copies=g["saved_copies"], edited=g["edited"])
        groups = self.groups()
        result = pack(groups[self.active])
        result["others"] = [pack(g) for i, g in enumerate(groups) if i != self.active]
        result["active"] = self.active
        return result

    def restore_groups(self, data, episode_class):
        groups = []
        missing = 0
        records = list(data.get("others", []))
        records.insert(data.get("active", 0), data)
        selected = 0
        for g in records:
            items = [episode_class.from_dict(v) for v in g["episodes"]]
            kept = [e for e in items if Path(e.path).is_file()]
            missing += len(items) - len(kept)
            if not kept:
                continue
            if g is data:
                selected = len(groups)
            groups.append(dict(episodes=kept, series=g["series"], themes=None,
                               target_dir=Path(g["destination"]) if g.get("destination") else None,
                               saved_copies=g.get("saved_copies", {}), edited=g.get("edited", {}),
                               visited=bool(g["series"]) or g is data))
        if groups:
            self.shelves = groups
            self.switch(selected, True)
            self.prepare_cards()
        return missing


def card_details(choice):
    from anichapters.api.api_animethemes import get_anime_themes
    from anichapters.ui.picker import load_cover
    hit = dict(choice)
    themes = get_anime_themes(hit["slug"], reuse_recent=True)
    if hit.get("cover"):
        try:
            load_cover(hit["cover"])
        except Exception:
            pass
    return hit, themes
