from __future__ import annotations

import json
import shutil
import subprocess
import sys
from typing import Optional


_CREATIONFLAGS = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


def get_video_duration_ms(url: str) -> Optional[int]:

    if not shutil.which("ffprobe"):
        return None

    try:
        result = subprocess.run(
            [
                "ffprobe",
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_format",
                url,
            ],
            capture_output=True,
            timeout=30,
            creationflags=_CREATIONFLAGS,
        )

        if result.returncode != 0:
            return None

        data = json.loads(result.stdout)
        duration = float(data.get("format", {}).get("duration", 0))
        return int(duration * 1000)

    except (subprocess.TimeoutExpired, json.JSONDecodeError, KeyError, ValueError):
        return None
