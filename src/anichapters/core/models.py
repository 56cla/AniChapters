from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class MatchSource(Enum):
    AUDIO = "audio"
    FALLBACK = "fallback"
    MANUAL = "manual"
    NONE = "none"


@dataclass
class Theme:
    label: str
    type: str
    sequence: int
    version: int
    title: str
    video_url: str
    duration_ms: Optional[int] = None
    episode_set: set[int] = field(default_factory=set)

    audio_url: str = ""
    episode_range: str = ""

    @property
    def full_label(self) -> str:

        if self.version > 1:
            return f"{self.type}{self.sequence}v{self.version}"
        return f"{self.type}{self.sequence}"


@dataclass
class Chapter:
    timestamp_ms: int
    name: str
    source: MatchSource = MatchSource.NONE


@dataclass
class AnalysisResult:
    video_path: str
    basename: str
    episode: Optional[int]
    video_duration_ms: Optional[int]

    op_theme: Optional[Theme] = None
    ed_theme: Optional[Theme] = None

    op_start_ms: Optional[int] = None
    op_end_ms: Optional[int] = None
    op_source: MatchSource = MatchSource.NONE

    ed_start_ms: Optional[int] = None
    ed_end_ms: Optional[int] = None
    ed_source: MatchSource = MatchSource.NONE

    xml_path: Optional[str] = None
    chapters: list[Chapter] = field(default_factory=list)
