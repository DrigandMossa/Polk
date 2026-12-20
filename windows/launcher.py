"""Entry point for the Windows program (Polk.exe).

Opens the Speech to Birdsong window with no console window behind it.
Run with --self-check OUTFILE to have the program convert a short test sound,
open its window, write what it found to OUTFILE as JSON, and close.
"""
import json
import os
import sys
import time

TITLE = "Polk - Speech to Birdsong"


def _prepare_environment():
    # A windowed program has no console, so anything printed would fail.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    # librosa compiles some of its math with numba, which needs a writable cache folder.
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    cache = os.path.join(base, "Polk", "cache")
    try:
        os.makedirs(cache, exist_ok=True)
        os.environ.setdefault("NUMBA_CACHE_DIR", cache)
        os.environ.setdefault("LIBROSA_CACHE_DIR", cache)
    except OSError:
        pass
    if not getattr(sys, "frozen", False):
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def show_message(text):
    """A plain Windows message box, used only when the program can't start."""
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, TITLE, 0x10)
    except Exception:
        print(text)


def test_voice(sr=22050, seconds=1.5):
    """A short voice-like sound: a gliding pitch with a few syllables."""
    import numpy as np

    t = np.arange(int(sr * seconds)) / sr
    f0 = 140 + 40 * np.sin(2 * np.pi * 1.3 * t)
    phase = 2 * np.pi * np.cumsum(f0) / sr
    voice = sum(np.sin(k * phase) / k for k in range(1, 8))
    syllables = np.clip(np.sin(2 * np.pi * 3.0 * t), 0, None)
    return (0.4 * voice * syllables).astype(np.float32)


def self_check(out_path):
    result = {}
    try:
        import tempfile
        import numpy as np
        import soundfile as sf
        import speech_to_birdsong_gui as app

        sr = 22050
        y = test_voice(sr)
        in_wav = os.path.join(tempfile.gettempdir(), "polk_check_in.wav")
        sf.write(in_wav, y, sr)
        import librosa
        y2, sr2 = librosa.load(in_wav, sr=sr, mono=True)
        start = time.time()
        bird = app.synthesize_birdsong(y2, sr2)
        result["birdsong_seconds"] = round(len(bird) / sr2, 2)
        result["birdsong_peak"] = round(float(np.max(np.abs(bird))), 3)
        ranked = app.rank_by_spectrogram(bird, sr2, app.ANIMAL_REPERTOIRE)
        unmapped = app.rank_by_spectrogram(bird, sr2, app.UNMAPPED_ANIMAL_REPERTOIRE)
        result["calls_in_libraries"] = [len(app.ANIMAL_REPERTOIRE), len(app.UNMAPPED_ANIMAL_REPERTOIRE)]
        result["match"] = ranked[0][0]["name"] + " (" + ranked[0][0]["species"] + ")"
        result["confidence"] = ranked[0][1]
        result["unmapped_match"] = unmapped[0][0]["name"] + " (" + unmapped[0][0]["species"] + ")"
        result["unmapped_confidence"] = unmapped[0][1]
        result["convert_seconds"] = round(time.time() - start, 1)
        try:
            import sounddevice as sd
            result["sound_devices"] = len(sd.query_devices())
        except Exception as e:
            result["sounddevice_error"] = str(e)

        gui = app.BirdsongGUI()
        gui.update()

        def finish():
            try:
                gui.orig_audio, gui.bird_audio = y2, bird
                gui.matched_audio = app.reference_audio(ranked[0][0], sr2)
                gui.matched_segment = ranked[0][2]
                gui.unmapped_audio = app.reference_audio(unmapped[0][0], sr2)
                gui._on_success(in_wav, len(bird) / sr2, app.analyze_audio_features(bird, sr2), ranked, unmapped)
                gui.update()
                result["window_title"] = gui.title()
                result["window_size"] = [gui.winfo_width(), gui.winfo_height()]
                result["window_shown"] = bool(gui.winfo_viewable())
            except Exception as e:
                result["window_error"] = str(e)
            gui.after(15000, gui._on_close)

        gui.after(1000, finish)
        gui.mainloop()
    except Exception as e:
        import traceback
        result["error"] = traceback.format_exc()
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f)


def main():
    _prepare_environment()
    if len(sys.argv) >= 3 and sys.argv[1] == "--self-check":
        self_check(sys.argv[2])
        return
    try:
        import speech_to_birdsong_gui as app

        if app.check_and_install_dependencies():
            app.BirdsongGUI().mainloop()
    except Exception as e:
        show_message(f"Polk could not start:\n{e}")


if __name__ == "__main__":
    main()
