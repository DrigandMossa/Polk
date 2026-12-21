"""Entry point for the Windows program (PolkSpeechDictionary.exe).

Opens the Polk Speech Dictionary window with no console window behind it.
Run with --self-check OUTFILE [EXPORT_FOLDER] to have the program check its
dictionary, gather two recordings from the internet and learn from them,
open its window, write what it found to OUTFILE as JSON, and close. With
EXPORT_FOLDER it also writes the dictionary's birdsong files there.
"""
import json
import os
import sys
import time

TITLE = "Polk Speech Dictionary"


def _prepare_environment():
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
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
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, TITLE, 0x10)
    except Exception:
        print(text)


def self_check(out_path, export_dir=None):
    result = {}
    try:
        import tempfile
        import polk_speech_dictionary as psd

        start = time.time()
        d, where = psd.load_dictionary()
        result["dictionary_words"] = d["words"]
        result["first_words_complete"] = d["first_words_complete"]
        result["first_words"] = [e["word"] for e in d["entries"][:20]]
        rendered = [len(psd.render_track(f["track"])) for e in d["entries"] for f in e["forms"]]
        result["birdsong_forms_rendered"] = len(rendered)
        result["empty_forms"] = sum(1 for n in rendered if n == 0)
        if export_dir:
            psd.export_dictionary(d, export_dir)
            result["exported_files"] = sum(len(fs) for _, _, fs in os.walk(export_dir))

        ed = psd.load_emotion_sound_dictionary()
        result["emotion_dictionary_emotions"] = [e["emotion"] for e in ed["entries"]]
        bird_model = psd.birdsong_emotion_model()

        import numpy as np
        import polk_learning as plearn
        models, _ = plearn.learned_models()
        result["learned_models"] = sorted(k for k in models)
        store = plearn.Store()
        result["learned_measurements"] = [len(store.all("human")), len(store.all("animal"))]
        tone = np.sin(2 * np.pi * np.cumsum(np.linspace(2000, 3500, 16000)) / 32000).astype(np.float32)
        tone *= (np.sin(2 * np.pi * 6 * np.arange(16000) / 32000) > 0)
        result["animal_reading"] = plearn.read_animal(tone, 32000, store, "Turdus merula")
        with open(psd.bundled_path("human_animal_dictionary.json"), "r", encoding="utf-8") as f:
            result["human_animal_entries"] = len(json.load(f)["entries"])

        rec = psd.Recognizer()
        emo = psd.EmotionModel()
        cat = psd.Catalog(path=os.path.join(tempfile.gettempdir(), "polk_check_catalog.json.gz"), include_bundled=False)
        cat.own = []
        plan = psd.plan_internet_samples(["audiomnist", "crema-d"], 1, ["three", "cold"], seed=7, catalog=cat)
        added, failed = psd.gather_from_internet(plan, cat, rec, emo)
        result["internet_added"] = added
        result["internet_failed"] = failed
        result["birdsong_emotion_readings"] = {}
        for s in cat.own:
            if s.get("file") and os.path.isfile(s["file"]):
                y = psd.load_audio(s["file"])
                t = psd.birdsong_track(y, octave_shift=3.0)
                if t:
                    r = psd.read_birdsong_emotion(psd.render_track(t), bird_model)
                    result["birdsong_emotion_readings"][s["id"]] = max(r, key=r.get)
        result["learned"] = [{
            "id": s["id"], "heard": s["heard"], "emotion": s["emotion"], "listeners_heard": s.get("labelled_emotion"),
            "tone": s["tone"], "words": [(w["word"], w["form"]) for w in s["words"]],
        } for s in cat.own]
        result["check_seconds"] = round(time.time() - start, 1)

        import polk_speech_dictionary_gui as gui_mod

        gui = gui_mod.SpeechDictionaryApp()
        gui.update()

        def finish():
            try:
                gui.tabs.select(2)
                gui.emo_tree.selection_set("0")
                gui._show_emotion()
                gui.update()
                result["emotion_tab_text"] = gui.emo_text.get("1.0", "end")[:200]
                gui._show_human_animal()
                result["human_animal_text"] = gui.emo_text.get("1.0", "end")[:200]
                gui.tabs.select(3)
                gui.update()
                result["learning_tab"] = gui.tabs.tab(3, "text")
                gui.tabs.select(0)
                gui.dict_tree.selection_set("0")
                gui._show_entry()
                gui.update()
                result["window_title"] = gui.title()
                result["window_size"] = [gui.winfo_width(), gui.winfo_height()]
                result["window_shown"] = bool(gui.winfo_viewable())
                result["catalog_samples"] = len(gui.catalog.samples())
            except Exception as e:
                result["window_error"] = str(e)
            gui.after(15000, gui._on_close)

        gui.after(1500, finish)
        gui.mainloop()
    except Exception:
        import traceback
        result["error"] = traceback.format_exc()
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f)


def main():
    _prepare_environment()
    if len(sys.argv) >= 3 and sys.argv[1] == "--self-check":
        self_check(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
        return
    try:
        import polk_speech_dictionary_gui as app

        app.main()
    except Exception as e:
        show_message(f"Polk Speech Dictionary could not start:\n{e}")


if __name__ == "__main__":
    main()
