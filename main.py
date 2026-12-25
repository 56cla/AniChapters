import sys
import os
if sys.platform.startswith("linux"):
    os.environ.setdefault("QT_XCB_GL_INTEGRATION", "none")
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))


def batch(args):
    import argparse
    from anichapters.ui.app import paths
    from anichapters.core.analyzer import analyze, output
    from anichapters.core.project import new_episode, save
    from anichapters.utils.settings import PRESETS

    p = argparse.ArgumentParser()
    p.add_argument("--batch", action="store_true")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--track", type=int)
    p.add_argument("--preset", choices=PRESETS, default="Default")
    p.add_argument("videos", nargs="+")
    opts = p.parse_args(args)
    opts.out.mkdir(parents=True, exist_ok=True)
    items = [new_episode(path) for path in paths(opts.videos)]
    if not items:
        p.error("No episodes")
    for e in items:
        e.selected = opts.track
    report = []
    results = analyze(items, PRESETS[opts.preset])
    for e in results:
        dest = output(e, opts.out) if not e.reasons else None
        report.append(
            dict(
                file=Path(e.path).name,
                audio=e.track.index if e.tracks else None,
                **e.timing(),
                review=e.reasons,
                xml=dest.name if dest else None,
            )
        )
    save(opts.out / "report.json", report)
    return int(any(e.error for e in results))


if __name__ == "__main__":
    import multiprocessing

    multiprocessing.freeze_support()
    if "--batch" in sys.argv:
        raise SystemExit(batch(sys.argv[1:]))
    if sys.argv[1:] == ["--self-test"]:
        import tempfile, os

        with tempfile.TemporaryDirectory() as tmp:
            os.environ["ANICHAPTERS_HOME"] = tmp
            os.environ["QT_QPA_PLATFORM"] = "offscreen"
            try:
                from anichapters.ui.app import run_app

                raise SystemExit(run_app())
            except Exception:
                import traceback

                Path(tempfile.gettempdir(), "AniChapters-qt-smoke.log").write_text(
                    traceback.format_exc(), encoding="utf8"
                )
                raise SystemExit(1)
    from anichapters.ui.app import run_app

    raise SystemExit(run_app())
