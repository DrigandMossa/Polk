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


def polk_check(out_path):
    """The comparison window (Polk's own speech-to-birdsong window): convert a test voice,
    match it against the animal calls, show the result in the window, then close."""
    result = {}
    try:
        import tempfile
        import numpy as np
        import soundfile as sf
        import librosa
        import speech_to_birdsong_gui as app
        import polk_animal_sounds as pas

        result["library_entries"] = list(pas.add_library_to(app))
        sr = 22050
        t = np.arange(int(sr * 1.5)) / sr
        f0 = 140 + 40 * np.sin(2 * np.pi * 1.3 * t)
        phase = 2 * np.pi * np.cumsum(f0) / sr
        voice = (0.4 * sum(np.sin(k * phase) / k for k in range(1, 8)) * np.clip(np.sin(2 * np.pi * 3.0 * t), 0, None)).astype(np.float32)
        in_wav = os.path.join(tempfile.gettempdir(), "polk_compare_check.wav")
        sf.write(in_wav, voice, sr)
        y, _ = librosa.load(in_wav, sr=sr, mono=True)
        bird = app.synthesize_birdsong(y, sr)
        ranked = app.rank_by_spectrogram(bird, sr, app.ANIMAL_REPERTOIRE)
        unmapped = app.rank_by_spectrogram(bird, sr, app.UNMAPPED_ANIMAL_REPERTOIRE)
        result["match"] = ranked[0][0]["name"] + " (" + ranked[0][0]["species"] + ")"
        result["meaning"] = ranked[0][0]["meaning"][:120]
        result["unmapped_match"] = unmapped[0][0]["name"] + " (" + unmapped[0][0]["species"] + ")"
        lib = [e for e in app.ANIMAL_REPERTOIRE + app.UNMAPPED_ANIMAL_REPERTOIRE if str(e["id"]).startswith("library_")]
        if lib:
            best = app.rank_by_spectrogram(bird, sr, lib, top=1)
            if best:
                result["library_match"] = best[0][0]["name"] + " (" + best[0][0]["species"] + ")"
                result["library_match_percent"] = best[0][1]
                result["library_credit"] = app.call_source_note(best[0][0])[:200]
        gui = app.BirdsongGUI()
        gui.update()

        def finish():
            try:
                gui.orig_audio, gui.bird_audio = y, bird
                gui.matched_audio = app.reference_audio(ranked[0][0], sr)
                gui.matched_segment = ranked[0][2]
                gui.unmapped_audio = app.reference_audio(unmapped[0][0], sr)
                gui._on_success(in_wav, len(bird) / sr, app.analyze_audio_features(bird, sr), ranked, unmapped)
                gui.update()
                result["window_title"] = gui.title()
                result["window_shown"] = bool(gui.winfo_viewable())
            except Exception as e:
                result["window_error"] = str(e)
            gui.after(4000, gui._on_close)

        gui.after(1000, finish)
        gui.mainloop()
    except Exception:
        import traceback
        result["error"] = traceback.format_exc()
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f)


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

        # Animal sounds from the internet (iNaturalist needs no key) go into the animal library.
        import polk_animal_sounds as pas
        try:
            got = pas.gather(plearn.load_settings(), n=2, sources=("inaturalist",), store=None, library=True)
            result["animal_sounds_added"] = got
        except Exception as e:
            result["animal_sounds_error"] = str(e)
        result["animal_library"] = pas.library_summary()

        # Identify: a person (a recording gathered above) and an animal (a clip in the animal library).
        import polk_identify as pid
        result["identify"] = {}
        try:
            lm = pid.models()["language"]
            import numpy as _np
            t = _np.arange(16000 * 3) / 16000.0
            test_voice = (0.3 * _np.sin(2 * _np.pi * (140 + 30 * _np.sin(2 * _np.pi * 2 * t)) * t)).astype(_np.float32)
            lp = lm.proba(test_voice, 16000)
            result["identify"]["language_ok"] = bool(lp) and len(lp) == 107
            result["identify"]["language_count"] = len(lp)
        except Exception as e:
            result["identify"]["language_ok"] = False
            result["identify"]["language_error"] = str(e)
        try:
            person = next((s["file"] for s in cat.own if s.get("file") and os.path.isfile(s["file"])), None)
            if person:
                r = pid.identify(psd.load_audio(person), psd.SR, recognizer=rec, store=store)
                result["identify"]["person"] = {"human_or_animal": r["human_or_animal"], "language": r.get("human", {}).get("language"),
                                                "words": r.get("human", {}).get("words"), "emotion": r.get("human", {}).get("emotion")}
                result["identify"]["person_text"] = pid.describe(r)[:600]
            lib = pas.load_library()
            if lib:
                import librosa
                y, _ = librosa.load(os.path.join(pas.library_dir(), lib[0]["file"]), sr=psd.SR, mono=True)
                r = pid.identify(y, psd.SR, store=store)
                result["identify"]["animal"] = {"species": lib[0]["species"], "human_or_animal": r["human_or_animal"],
                                                "kind": r.get("animal", {}).get("kind"),
                                                "positive_or_negative": r.get("animal", {}).get("positive_or_negative")}
                result["identify"]["animal_text"] = pid.describe(r)[:600]
        except Exception:
            import traceback
            result["identify"]["error"] = traceback.format_exc()[-800:]

        # The comparison window opens in its own process, as the Compare with animals button opens it.
        import subprocess
        import polk_speech_dictionary_gui as gui_cmd
        cmp_out = os.path.join(tempfile.gettempdir(), "polk_compare_check.json")
        if os.path.exists(cmp_out):
            os.remove(cmp_out)
        proc = subprocess.Popen(gui_cmd.compare_window_command(["--polk-check", cmp_out]))
        try:
            proc.wait(timeout=240)
        except Exception:
            proc.kill()
        if os.path.isfile(cmp_out):
            with open(cmp_out, "r", encoding="utf-8") as f:
                result["compare_window"] = json.load(f)
        else:
            result["compare_window"] = {"error": "no result"}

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
                result["library_label"] = gui.library_label.get()
                result["identify_tab"] = gui.tabs.tab(gui.identify_tab, "text")
                result["identify_intro"] = gui.identify_text.get("1.0", "end")[:300]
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
    if len(sys.argv) >= 2 and sys.argv[1] == "--polk":
        try:
            import speech_to_birdsong_gui as polk

            try:
                import polk_animal_sounds as pas
                pas.add_library_to(polk)  # the animal sounds downloaded from the internet
            except Exception:
                pass
            polk.BirdsongGUI().mainloop()
        except Exception as e:
            show_message(f"The comparison window could not open:\n{e}")
        return
    if len(sys.argv) >= 3 and sys.argv[1] == "--polk-check":
        polk_check(sys.argv[2])
        return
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
