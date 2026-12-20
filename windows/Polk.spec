# PyInstaller build file for Polk.exe (a windowed program, no console).
# Build from the repository's top folder:  python -m PyInstaller windows/Polk.spec
import os
from PyInstaller.utils.hooks import collect_all

root = os.path.abspath(os.path.join(SPECPATH, ".."))
datas, binaries, hiddenimports = [(os.path.join(root, "animal_sounds"), "animal_sounds")], [], ["speech_to_birdsong_gui"]
for pkg in ("librosa", "soundfile", "_soundfile_data", "sounddevice", "_sounddevice_data"):
    try:
        d, b, h = collect_all(pkg)
    except Exception:
        continue
    datas += d
    binaries += b
    hiddenimports += h

a = Analysis(
    [os.path.join(root, "windows", "launcher.py")],
    pathex=[root],
    datas=datas,
    binaries=binaries,
    hiddenimports=hiddenimports,
    # Keep librosa's source files beside it so numba can compile and cache its math.
    module_collection_mode={"librosa": "pyz+py"},
    # Parts of librosa that Polk never uses (machine learning, data tables) are left out to keep the download small.
    excludes=["PyQt5", "PySide2", "PyQt6", "PySide6", "IPython", "pytest", "sklearn", "pandas"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Polk",
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Polk", upx=False)
