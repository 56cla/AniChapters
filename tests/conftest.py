import os
from tempfile import TemporaryDirectory

_scratch = TemporaryDirectory()
os.environ["ANICHAPTERS_HOME"] = _scratch.name
os.environ["QT_QPA_PLATFORM"] = "offscreen"
