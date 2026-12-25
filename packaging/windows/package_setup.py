from pathlib import Path
import subprocess

root = Path("dist/AniChapters")
resources = root / "_runtime7"
assert resources.is_dir() and (root / "AniChapters.exe").is_file()
with Path("remove_files.nsh").open("w", encoding="utf-8-sig") as output:
    for path in sorted([resources, *resources.rglob("*")], key=lambda p: -len(p.parts)):
        relative = str(path.relative_to(root)).replace("$", "$$")
        verb = "RMDir" if path.is_dir() else "Delete"
        output.write(f'{verb} "$INSTDIR\\{relative}"\n')
subprocess.run(["makensis.exe", "/V2", "/NOCD", "packaging/windows/setup.nsi"], check=True)
