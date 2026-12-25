import hashlib
import json
import shutil
from pathlib import Path

from anichapters.core.analyzer import output
from anichapters.core.project import stamp


def revision(e):

    data = json.dumps([e.file_stamp, e.rows], ensure_ascii=False).encode()
    return hashlib.sha256(data).hexdigest()


def receipt(e, path):
    return {"file": str(path), "stamp": stamp(path), "revision": revision(e)}


def current_copy(e, folder, record):
    if not record or e.reasons or record.get("revision") != revision(e):
        return None
    try:
        path = Path(record["file"])
        if path.parent == folder and stamp(path) == record["stamp"] and e.unchanged():
            return path
    except (OSError, TypeError, KeyError):
        pass
    return None


def preflight(items, folder):
    folder.mkdir(exist_ok=True, parents=True)

    need = sum(Path(e.path).stat().st_size for e in items if Path(e.path).is_file())
    free = shutil.disk_usage(folder).free
    if need > free:
        raise OSError(
            f"Not enough space in {folder}. The videos need about {need / 1024**3:.2f} GB. Choose a different folder."
        )


def write_batch(worker, items, folder, mode, *, approved=False):
    errors = []
    completed = []
    if mode == "copy":
        if folder is not None:
            preflight(items, folder)
        else:
            for parent in {Path(e.path).parent for e in items}:
                preflight([e for e in items if Path(e.path).parent == parent], parent)
    for i, e in enumerate(items):
        worker.check()
        name = Path(e.path).name

        def report(value, index=i, title=name):
            action = (
                "Checking" if value >= 95 else "Merging" if mode == "copy" else "Saving"
            )
            worker.progress.emit(
                (100 * index + value) // len(items),
                f"{action} {index + 1}/{len(items)}   ·   {title}",
            )

        try:
            report(0)
            saved = output(
                e, Path(e.path).parent if mode == "copy" and folder is None else folder, mode, check=worker.check, progress=report, approved=approved
            )
            if mode == "inplace":
                e.file_stamp = stamp(e.path)
                worker.item.emit(e)
                worker.saved.emit(e.path, {**receipt(e, e.path), "backup": str(saved)})
            elif mode == "copy":
                worker.saved.emit(e.path, receipt(e, saved))
            completed.append(saved)
            worker.progress.emit(100 * (i + 1) // len(items), str(saved))
        except InterruptedError:
            raise
        except Exception as ex:
            errors.append(name + "   ·   " + str(ex))
    return completed, errors
