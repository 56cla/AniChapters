from __future__ import annotations

from typing import Optional

from anichapters.core.models import Chapter, MatchSource
from anichapters.core.timestamps import ms_to_mkv_timestamp


def build_chapters(
    op_start: Optional[int],
    op_end: Optional[int],
    op_label: str,
    op_source: MatchSource,
    ed_start: Optional[int],
    ed_end: Optional[int],
    ed_label: str,
    ed_source: MatchSource,
    video_duration: Optional[int],
    ch_names: Optional[dict] = None,
) -> list[Chapter]:

    n = ch_names or {}
    _cold_open = n.get("cold_open", "Cold Open")
    _episode = n.get("episode", "Episode")
    _after_credits = n.get("after_credits", "After Credits")
    _end = n.get("end", "End")

    chapters: list[Chapter] = []

    if op_start is not None:
        if op_start > 3000:
            chapters.append(Chapter(0, _cold_open, MatchSource.NONE))
        chapters.append(Chapter(op_start, op_label, op_source))

        if op_end is not None:
            chapters.append(Chapter(op_end, _episode, op_source))

            ed_covers_post_op = (
                ed_start is not None
                and ed_start > op_end
                and ed_source in (MatchSource.AUDIO, MatchSource.FALLBACK)
            )

            _ = ed_covers_post_op

    else:
        chapters.append(Chapter(0, _episode, MatchSource.NONE))

    if ed_start is not None and ed_source == MatchSource.AUDIO:
        chapters.append(Chapter(ed_start, ed_label, ed_source))
        if ed_end is not None and video_duration and video_duration - ed_end > 5000:
            chapters.append(Chapter(ed_end, _after_credits, ed_source))
    elif ed_start is not None and ed_source == MatchSource.FALLBACK:
        chapters.append(Chapter(ed_start, f"{ed_label} (estimated)", ed_source))

    if video_duration:
        chapters.append(Chapter(video_duration, _end, MatchSource.NONE))

    seen: set[int] = set()
    unique_chapters: list[Chapter] = []
    for chapter in sorted(chapters, key=lambda c: c.timestamp_ms):
        if chapter.timestamp_ms not in seen:
            seen.add(chapter.timestamp_ms)
            unique_chapters.append(chapter)

    return unique_chapters


def write_chapters_xml(chapters: list[Chapter], output_path: str) -> bool:

    def escape_xml(s: str) -> str:
        return (
            str(s)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
        )

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<!DOCTYPE Chapters SYSTEM "matroskachapters.dtd">',
        "<Chapters>",
        "  <EditionEntry>",
        "    <EditionFlagHidden>0</EditionFlagHidden>",
        "    <EditionFlagDefault>1</EditionFlagDefault>",
    ]

    for chapter in chapters:
        lines += [
            "    <ChapterAtom>",
            f"      <ChapterTimeStart>{ms_to_mkv_timestamp(chapter.timestamp_ms)}</ChapterTimeStart>",
            "      <ChapterFlagHidden>0</ChapterFlagHidden>",
            "      <ChapterFlagEnabled>1</ChapterFlagEnabled>",
            "      <ChapterDisplay>",
            f"        <ChapterString>{escape_xml(chapter.name)}</ChapterString>",
            "        <ChapterLanguage>und</ChapterLanguage>",
            "      </ChapterDisplay>",
            "    </ChapterAtom>",
        ]

    lines += ["  </EditionEntry>", "</Chapters>"]

    try:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        return True
    except IOError:
        return False
