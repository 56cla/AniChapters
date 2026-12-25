from __future__ import annotations


BG = "#0f0f14"
PANEL = "#16161e"
BORD = "#2a2a3a"
A1 = "#e05c5c"
A2 = "#5ce0b0"
A3 = "#5c9ee0"
A4 = "#e0b05c"
A5 = "#b05ce0"
TEXT = "#e8e8f0"
DIM = "#7070a0"


FONT = ("Consolas", 10)
FONTB = ("Consolas", 10, "bold")
FONTS = ("Consolas", 9)
FONTL = ("Consolas", 13, "bold")


API_BASE = "https://rs.animethemes.moe/graphql"
API_HEADERS = {"User-Agent": "AniChapters/7.0 (https://github.com/56cla/AniChapters)"}
API_TIMEOUT = 20


NEEDLE_SKIP_SECONDS = 3.0
NEEDLE_DURATION_SECONDS = 20.0
NCC_THRESHOLD = 0.30


OP_SEARCH_END_SECONDS = 5 * 60
ED_SEARCH_START_SECONDS = 8 * 60


_TEMP_DIRS: list[str] = []


_THEME_FILE_CACHE: dict[str, str] = {}
