# Development

Use Python 3.12 and a virtual environment. Install FFmpeg, ffprobe and MKVToolNix before running the media tests.

```sh
python -m pip install -r Requirements.txt pytest
python main.py
python -m pytest -q
python main.py --batch --out results path/to/season
```

The desktop entry point adds src to the module search path. For the legacy CLI set PYTHONPATH to src and run python -m anichapters.legacy.core.

## Windows

Install NSIS 3 and make makensis available on PATH. Install PyInstaller and run `./packaging/windows/build.ps1` in PowerShell from a clean checkout.

## Linux

Install uv, pyelftools and squashfs-tools on x86_64 Linux.

```sh
python packaging/linux/build_appimage.py build/linux
python packaging/linux/build_deb.py build/linux --reuse
```

Use a fresh build directory when dependencies change. The AppImage runtime and Python downloads are checksum-pinned. If an upstream runtime changes, review the new binary before updating its digest. The manual release workflow only prepares downloadable artifacts. Publishing remains a separate decision.
