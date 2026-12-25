from pathlib import Path
import os
import json
import re

root=Path(SPECPATH).parents[1]
datas=[(str(root/"assets/icons"/name),"assets/icons") for name in ["app_icon_256.png","app_icon.ico"]]
datas.append((str(root/"database/supabase/supabase_setup.sql"),"database/supabase"))
config=os.getenv("ANICHAPTERS_PRESENCE_FILE")
if config:
    p=Path(config).resolve()
    cfg=json.loads(p.read_text(encoding="utf8"))
    if p.name!="presence.json" or set(cfg)!={"project","publishable"} or not re.fullmatch("[a-z]{20}",cfg["project"]) or not cfg["publishable"].startswith("sb_publishable_"):
        raise ValueError("Invalid presence configuration")
    datas.append((str(p),"."))
a=Analysis([str(root/"main.py")],pathex=[str(root),str(root/"src")],binaries=[],datas=datas,hiddenimports=["watchdog.observers.read_directory_changes","rapidfuzz.fuzz_cpp","rapidfuzz.fuzz_py","PySide6.QtMultimedia","PySide6.QtNetwork"],excludes=["tkinter","librosa","scipy","matplotlib","pytest","PIL"])
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,[],exclude_binaries=True,name="AniChapters",console=False,icon=str(root/"assets/icons/app_icon.ico"),contents_directory="_runtime7",upx=False)
coll=COLLECT(exe,a.binaries,a.datas,strip=False,upx=False,name="AniChapters")
