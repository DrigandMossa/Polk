# PyInstaller build file for PolkSpeechDictionary.exe (a windowed program, no console).
# Build from the repository's top folder:  python -m PyInstaller windows/PolkSpeechDictionary.spec
import os
from PyInstaller.utils.hooks import collect_all

root = os.path.abspath(os.path.join(SPECPATH, ".."))
datas = [
    (os.path.join(root, "speech_dictionary"), "speech_dictionary"),
    (os.path.join(root, "animal_sounds"), "animal_sounds"),
]
binaries, hiddenimports = [], ["speech_to_birdsong_gui", "polk_speech_dictionary", "polk_speech_dictionary_gui", "polk_learning", "polk_animal_sounds", "polk_identify"]
for pkg in ("librosa", "soundfile", "_soundfile_data", "sounddevice", "_sounddevice_data", "pocketsphinx", "onnxruntime"):
    try:
        d, b, h = collect_all(pkg)
    except Exception:
        continue
    datas += d
    binaries += b
    hiddenimports += h

a = Analysis(
    [os.path.join(root, "windows", "dictionary_launcher.py")],
    pathex=[root],
    datas=datas,
    binaries=binaries,
    hiddenimports=hiddenimports,
    # Keep librosa's source files beside it so numba can compile and cache its math.
    module_collection_mode={"librosa": "pyz+py"},
    excludes=["PyQt5", "PySide2", "PyQt6", "PySide6", "IPython", "pytest", "sklearn", "pandas"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PolkSpeechDictionary",
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Polk Speech Dictionary", upx=False)
