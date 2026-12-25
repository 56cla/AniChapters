from __future__ import annotations

import os
import re
from typing import Optional


def extract_episode_number(filename: str) -> Optional[int]:

    name = os.path.basename(filename)

    name_clean = re.sub(r"\[[0-9A-Fa-f]{6,8}\]", "", name)
    stem = os.path.splitext(name_clean)[0].strip()
    if re.search(r"(?:^|[Ee]|-\s*)\d+\.\d+(?:\D|$)", stem):
        return None
    if re.fullmatch(r"\d{1,4}", stem):
        return int(stem)

    m = re.search(r"[Ss]\d{1,2}[Ee](\d+)", name_clean)
    if m:
        ep = int(m.group(1))
        if 0 < ep < 2000:
            return ep

    m = re.search(r"(?:Episode|Ep)\.?\s*(\d+)", name_clean, re.IGNORECASE)
    if m:
        ep = int(m.group(1))
        if 0 < ep < 2000:
            return ep

    matches = list(re.finditer(r"(?<!\w)-\s*(\d{1,4})\s*(?=[\-\[\.\s]|$)", name_clean))
    if matches:
        ep = int(matches[-1].group(1))
        if 0 < ep < 2000:
            return ep

    m = re.search(r"\[(\d{2,4})\]", name_clean)
    if m:
        ep = int(m.group(1))
        if 0 < ep < 2000:
            return ep

    m = re.search(r"\s(\d{1,3})[vV]\d", name_clean)
    if m:
        ep = int(m.group(1))
        if 0 < ep < 2000:
            return ep

    m = re.search(r"[-_](\d{2,3})[-_]", name_clean)
    if m:
        ep = int(m.group(1))
        if 0 < ep < 2000:
            return ep

    return None
