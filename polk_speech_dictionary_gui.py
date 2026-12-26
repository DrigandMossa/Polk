"""Polk Speech Dictionary: the window.

Gather human speech from the internet or add your own recordings. Polk turns
every word into birdsong, catalogs what was said, its tone and its emotion,
and keeps the birdsong form each word is most often given as a dictionary.
"""
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

import numpy as np

import polk_animal_sounds as pas
import polk_identify as pid
import polk_learning as plearn
import polk_speech_dictionary as psd

TITLE = "Polk Speech Dictionary"
EMOTION_WORDS = {"anger": "angry", "disgust": "disgusted", "fear": "afraid", "happy": "happy", "neutral": "neutral", "sad": "sad"}


def compare_window_command(extra=None):
    """How to open Polk's comparison window (speech to birdsong, matched against animal calls) in its own process."""
    extra = list(extra or ["--polk"])
    if getattr(sys, "frozen", False):
        return [sys.executable] + extra
    launcher = os.path.join(os.path.dirname(os.path.abspath(__file__)), "windows", "dictionary_launcher.py")
    return [sys.executable, launcher] + extra


def pct(x):
    return f"{round(100 * x)}%"


class SpeechDictionaryApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(TITLE)
        self.geometry("1240x800")
        self.minsize(980, 640)
        self.catalog = psd.Catalog()
        self.dictionary, self.dictionary_path = psd.load_dictionary()
        self.recognizer = None
        self.emotion_model = None
        self._engine_ready = threading.Event()
        self._jobs = queue.Queue()
        self._stop = threading.Event()
        self._busy = False
        self._recording = None
        self._out_stream = None
        self.include_bundled = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="Getting speech recognition ready...")
        self.sort_key = tk.StringVar(value="word")
        self._build_ui()
        self._fill_dictionary()
        self._fill_catalog()
        threading.Thread(target=self._load_engine, daemon=True).start()
        self.learner = plearn.Learner(self.catalog, on_round=lambda r: self._jobs.put(("learned", r)))
        self.learner.start()
        self.after(100, self._pump)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------ layout

    def _build_ui(self):
        top = ttk.Frame(self, padding=(10, 8))
        top.pack(fill="x")
        self.buttons = []
        for text, cmd in (
            ("Identify a sound...", self._identify_file),
            ("Compare with animals...", self._open_compare),
            ("Get animal sounds...", self._ask_animals),
            ("Get samples from the internet...", self._ask_internet),
            ("Add my recordings...", self._ask_files),
            ("Record my voice", self._toggle_record),
            ("Build dictionary", self._start_build),
            ("Export dictionary...", self._export),
        ):
            b = ttk.Button(top, text=text, command=cmd)
            b.pack(side="left", padx=(0, 6))
            self.buttons.append(b)
        self.record_button = next(b for b in self.buttons if b.cget("text") == "Record my voice")
        self.stop_button = ttk.Button(top, text="Stop", command=self._stop_work, state="disabled")
        self.stop_button.pack(side="left", padx=(0, 6))
        ttk.Checkbutton(top, text="Include the samples that came with Polk", variable=self.include_bundled,
                        command=self._fill_catalog).pack(side="right")

        bar = ttk.Frame(self, padding=(10, 0, 10, 6))
        bar.pack(fill="x")
        self.progress = ttk.Progressbar(bar, mode="determinate", length=260)
        self.progress.pack(side="left")
        ttk.Label(bar, textvariable=self.status).pack(side="left", padx=10)

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self._build_dictionary_tab()
        self._build_catalog_tab()
        self._build_emotion_tab()
        self._build_learning_tab()
        self._build_identify_tab()
        self._build_credits_tab()

    def _build_dictionary_tab(self):
        tab = ttk.Frame(self.tabs, padding=6)
        self.tabs.add(tab, text="Dictionary")
        self.dict_heading = tk.StringVar()
        ttk.Label(tab, textvariable=self.dict_heading, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 6))
        body = ttk.Panedwindow(tab, orient="horizontal")
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body)
        cols = ("word", "form", "share", "samples", "speakers", "emotion")
        self.dict_tree = ttk.Treeview(left, columns=cols, show="headings", selectmode="browse")
        for c, text, w in (("word", "Word", 80), ("form", "Most common birdsong form", 300), ("share", "Samples using it", 120),
                           ("samples", "Samples", 65), ("speakers", "Speakers", 65), ("emotion", "Emotion heard most", 125)):
            self.dict_tree.heading(c, text=text)
            self.dict_tree.column(c, width=w, anchor="w")
        sb = ttk.Scrollbar(left, orient="vertical", command=self.dict_tree.yview)
        self.dict_tree.configure(yscrollcommand=sb.set)
        self.dict_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.dict_tree.bind("<<TreeviewSelect>>", lambda e: self._show_entry())
        body.add(left, weight=3)

        right = ttk.Frame(body, padding=(8, 0, 0, 0))
        self.entry_text = tk.Text(right, height=16, wrap="word", relief="flat", font=("Segoe UI", 10))
        self.entry_text.pack(fill="x")
        self.entry_text.configure(state="disabled")
        play = ttk.Frame(right)
        play.pack(fill="x", pady=6)
        self.form_choice = tk.StringVar()
        self.form_box = ttk.Combobox(play, textvariable=self.form_choice, state="readonly", width=34)
        self.form_box.pack(side="left")
        self.form_box.bind("<<ComboboxSelected>>", lambda e: self._draw_form())
        ttk.Button(play, text="Play birdsong", command=self._play_form).pack(side="left", padx=6)
        ttk.Button(play, text="Hear a person", command=self._play_example).pack(side="left")
        self._init_plot(right)
        body.add(right, weight=2)

    def _init_plot(self, parent):
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

        self.fig = Figure(figsize=(5, 2.6), dpi=90)
        self.ax = self.fig.add_subplot(111)
        self.ax.set_axis_off()
        self.canvas = FigureCanvasTkAgg(self.fig, master=parent)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

    def _build_catalog_tab(self):
        tab = ttk.Frame(self.tabs, padding=6)
        self.tabs.add(tab, text="Catalog")
        row = ttk.Frame(tab)
        row.pack(fill="x", pady=(0, 6))
        ttk.Label(row, text="Sort samples by").pack(side="left")
        box = ttk.Combobox(row, textvariable=self.sort_key, values=("word", "emotion", "source", "speaker"), state="readonly", width=10)
        box.pack(side="left", padx=6)
        box.bind("<<ComboboxSelected>>", lambda e: self._fill_catalog())
        self.catalog_count = tk.StringVar()
        ttk.Label(row, textvariable=self.catalog_count).pack(side="left", padx=10)

        body = ttk.Panedwindow(tab, orient="horizontal")
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body)
        cols = ("heard", "emotion", "tone", "source")
        self.cat_tree = ttk.Treeview(left, columns=cols, show="tree headings", selectmode="browse")
        self.cat_tree.heading("#0", text="Group / sample")
        self.cat_tree.column("#0", width=200)
        for c, text, w in (("heard", "What was said", 230), ("emotion", "Emotion", 130), ("tone", "Tone", 190), ("source", "Source", 90)):
            self.cat_tree.heading(c, text=text)
            self.cat_tree.column(c, width=w, anchor="w")
        sb = ttk.Scrollbar(left, orient="vertical", command=self.cat_tree.yview)
        self.cat_tree.configure(yscrollcommand=sb.set)
        self.cat_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.cat_tree.bind("<<TreeviewOpen>>", self._open_group)
        self.cat_tree.bind("<<TreeviewSelect>>", lambda e: self._show_sample())
        body.add(left, weight=3)

        right = ttk.Frame(body, padding=(8, 0, 0, 0))
        self.sample_text = tk.Text(right, height=18, wrap="word", relief="flat", font=("Segoe UI", 10))
        self.sample_text.pack(fill="both", expand=True)
        self.sample_text.configure(state="disabled")
        b = ttk.Frame(right)
        b.pack(fill="x", pady=6)
        self.word_choice = tk.StringVar()
        self.word_box = ttk.Combobox(b, textvariable=self.word_choice, state="readonly", width=18)
        self.word_box.pack(side="left")
        ttk.Button(b, text="Play word's birdsong", command=self._play_sample_word).pack(side="left", padx=6)
        ttk.Button(b, text="Play recording", command=self._play_sample).pack(side="left")
        b2 = ttk.Frame(right)
        b2.pack(fill="x")
        ttk.Button(b2, text="Correct the words...", command=self._correct_words).pack(side="left")
        ttk.Button(b2, text="Remove sample", command=self._remove_sample).pack(side="left", padx=6)
        ttk.Button(b2, text="Set the emotion...", command=self._set_my_emotion).pack(side="left")
        body.add(right, weight=2)

    # ------------------------------------------------------------ emotion from sound

    @staticmethod
    def _signed(v, unit, digits=1):
        if v is None:
            return "n/a"
        v = round(float(v), digits)
        return f"{'+' if v > 0 else ''}{v} {unit}".strip()

    def _voice_words(self, sig):
        if not sig:
            return "not measured"
        return (f"pitch {self._signed(sig['pitch'], 'semitones')}, range {self._signed(sig['pitch range'], 'semitones')}, "
                f"loudness {self._signed(sig['loudness'], 'dB')}, loudness swings {self._signed(sig['loudness variation'], 'dB')}, "
                f"pace {self._signed(sig['pace'], 'onsets a second')}")

    def _bird_words(self, d):
        return (f"notes {self._signed(d['pitch level'], 'semitones')}, top note {self._signed(d['highest note'], 'semitones')}, "
                f"rising steps {self._signed(100 * d['share of rising steps'], '%', 0)}, "
                f"sound {self._signed(100 * d['share of time sounding'], '% of the time', 0)}, "
                f"bursts {self._signed(d['bursts per second'], 'a second')}, bursts {self._signed(d['average burst length'], 's longer', 2)}")

    def _build_emotion_tab(self):
        tab = ttk.Frame(self.tabs, padding=6)
        self.tabs.add(tab, text="Emotion from sound")
        self.emotion_dict = psd.load_emotion_sound_dictionary()
        self.emo_summary = tk.Text(tab, height=8, wrap="word", relief="flat", font=("Segoe UI", 10))
        self.emo_summary.pack(fill="x")
        body = ttk.Panedwindow(tab, orient="horizontal")
        body.pack(fill="both", expand=True, pady=(6, 0))
        left = ttk.Frame(body)
        cols = ("emotion", "speech", "birdsong")
        self.emo_tree = ttk.Treeview(left, columns=cols, show="headings", selectmode="browse", height=8)
        for c, text, w in (("emotion", "Emotion", 110), ("speech", "Told from the voice", 150), ("birdsong", "Told from the birdsong", 160)):
            self.emo_tree.heading(c, text=text)
            self.emo_tree.column(c, width=w, anchor="w")
        self.emo_tree.pack(fill="both", expand=True)
        self.emo_tree.bind("<<TreeviewSelect>>", lambda e: self._show_emotion())
        b = ttk.Frame(left)
        b.pack(fill="x", pady=6)
        ttk.Button(b, text="Read emotion from a recording...", command=lambda: self._read_emotion("speech")).pack(side="left")
        ttk.Button(b, text="Read emotion from a birdsong file...", command=lambda: self._read_emotion("birdsong")).pack(side="left", padx=6)
        ttk.Button(b, text="Human and animal", command=self._show_human_animal).pack(side="left")
        body.add(left, weight=2)
        right = ttk.Frame(body, padding=(8, 0, 0, 0))
        self.emo_text = tk.Text(right, wrap="word", relief="flat", font=("Segoe UI", 10))
        self.emo_text.pack(fill="both", expand=True)
        body.add(right, weight=3)
        d = self.emotion_dict
        if not d:
            self._set_text(self.emo_summary, "The emotion sound dictionary is missing from this copy of the program.")
            return
        sm = d["summary"]
        ol = sm["other_languages"]
        calm = sm.get("calm_vs_stirred_from_pitch", {})
        an = sm["animals"]
        lines = [
            "What each emotion sounds like, whatever the words. Built from 7,442 English recordings (CREMA-D), where listeners named the emotion they heard in the voice.",
            f"From the voice alone, on speakers and sentences the program never learned from, it names the emotion listeners heard {pct(sm['speech_unseen_speakers_and_sentences'])} of the time; "
            f"from Polk's birdsong of the same recordings, {pct(sm['birdsong_unseen_speakers'])}. Guessing among six emotions would be right {pct(sm['chance_six_emotions'])} of the time.",
            f"Other languages: on Persian ({ol['persian']['recordings']} recordings) it is right {pct(ol['persian']['one_recording'])} of the time, or {pct(ol['persian']['each_voice_compared_with_itself'])} when each voice is compared with its own other recordings, "
            f"against {pct(ol['persian']['chance'])} by guessing; on Urdu ({ol['urdu']['recordings']}) {pct(ol['urdu']['one_recording'])} against {pct(ol['urdu']['chance'])}. "
            f"Calm against stirred, from pitch alone, carries into Persian ({pct(calm.get('persian', 0))} against 50%) but not into Urdu ({pct(calm.get('urdu', 0))}).",
            f"Animal calls with known meanings, read the same way: {an['matches_expected']} of {an['calls']} matched the emotion their meaning suggests, no better than chance, so no shared pattern was found. "
            "Most of these calls are built by the program rather than recorded, which makes this a weak test.",
        ]
        self._set_text(self.emo_summary, "\n".join(lines))
        for k, e in enumerate(d["entries"]):
            self.emo_tree.insert("", "end", iid=str(k), values=(e["emotion"], pct(e["recognised_from_speech"]), pct(e["recognised_from_birdsong"])))
        self.emo_tree.selection_set("0")

    def _show_emotion(self):
        sel = self.emo_tree.selection()
        if not sel or not self.emotion_dict:
            return
        e = self.emotion_dict["entries"][int(sel[0])]
        name = e["emotion"]
        lines = [name.capitalize(), ""]
        if name == "neutral":
            lines.append("Neutral is the voice every other emotion is compared with.")
        else:
            lines.append("The voice, against the same speaker's neutral voice (English): " + self._voice_words(e["voice_vs_neutral"]) + ".")
            lines.append("The same in Persian: " + self._voice_words(e["voice_vs_neutral_persian"]) + ".")
            lines.append("")
            lines.append("Polk's birdsong, against neutral birdsong: " + self._bird_words(e["birdsong_vs_neutral"]) + ".")
        lines.append("")
        lines.append(f"Named correctly from the voice {pct(e['recognised_from_speech'])} of the time, from the birdsong {pct(e['recognised_from_birdsong'])}.")
        if e["animal_calls_read_as_this"]:
            lines.append("")
            lines.append("Animal calls that read as " + name + ": " + "; ".join(e["animal_calls_read_as_this"]) + ".")
        self._set_text(self.emo_text, "\n".join(lines))

    def _show_human_animal(self):
        """The simplified dictionary: human meanings and emotions next to animal calls made in matching situations."""
        p = psd.bundled_path("human_animal_dictionary.json")
        if not os.path.isfile(p):
            self._set_text(self.emo_text, "The human and animal dictionary is missing from this copy of the program.")
            return
        with open(p, "r", encoding="utf-8") as f:
            d = json.load(f)
        lines = ["Human and animal: what the same situation sounds like", ""]
        for e in d["entries"]:
            lines.append(f"{e['meaning']}: human {e['human']}  /  {e['animal']}")
            lines.append(f"  Verdict: {e['verdict']}" + (f" (likeness {e['similarity_r']:+.2f})" if e.get("similarity_r") is not None else "") + ".")
            if e["shared"]:
                lines.append("  Both: " + "; ".join(e["shared"]) + ".")
            lines.append("  Person: " + "; ".join(e["human_sound"]) + ".")
            lines.append("  Animal: " + "; ".join(e["animal_sound"]) + ".")
            t = e.get("human_reading_ranks_animal_call_as_more_stirred")
            if t is not None:
                lines.append(f"  A reading learned from human voices rates the animal's call as the more stirred one {pct(t)} of the time (50% would be chance).")
            lines.append("")
        lines.append("Measured from " + ", ".join(f"{g}: {sum(v for k, v in c.items() if k != 'species')} recordings of {c['species']} species" for g, c in d["counts"].items()) + " on xeno-canto.")
        lines.append(d["how"])
        self._set_text(self.emo_text, "\n".join(lines))

    def _read_emotion(self, kind):
        path = filedialog.askopenfilename(
            title="Choose a birdsong file Polk made" if kind == "birdsong" else "Choose a recording of someone speaking",
            filetypes=[("Audio", "*.wav *.mp3 *.flac *.ogg *.m4a"), ("All files", "*.*")])
        if not path:
            return

        def work():
            y = psd.load_audio(path)
            bird_model = psd.birdsong_emotion_model()
            out = [os.path.basename(path), ""]
            if kind == "speech":
                models, _ = plearn.learned_models()
                vf = psd.emotion_features(y)
                if "human_emotion" in models:
                    p = models["human_emotion"].proba(plearn.voice_emotion_features(y, psd.SR, models["human_emotion"]))[0]
                    voice = {lab: float(v) for lab, v in zip(models["human_emotion"].labels, p)}
                else:
                    voice = self.emotion_model.predict(vf)
                track = psd.birdsong_track(y, octave_shift=3.0)
                bird = bird_model.predict(psd.birdsong_emotion_features(psd.render_track(track))) if track else {}
                out.append("From the voice: " + ", ".join(f"{k} {pct(v)}" for k, v in sorted(voice.items(), key=lambda kv: -kv[1])) + ".")
                if bird:
                    out.append("From its birdsong alone: " + ", ".join(f"{k} {pct(v)}" for k, v in sorted(bird.items(), key=lambda kv: -kv[1])) + ".")
                calm = self._calm_or_stirred(y)
                if calm:
                    out.append(calm)
                if track:
                    out.append(self._birdsong_calm(psd.render_track(track)))
            else:
                bird = bird_model.predict(psd.birdsong_emotion_features(y))
                out.append("From the birdsong: " + ", ".join(f"{k} {pct(v)}" for k, v in sorted(bird.items(), key=lambda kv: -kv[1])) + ".")
                out.append(self._birdsong_calm(y))
                out.append("This reading works best on the birdsong of a whole phrase made at Polk's usual setting of three octaves up.")
            out.append("")
            out.append("These are hints: the program is right about half the time on English voices it has not heard.")
            self._jobs.put(("emotion_text", "\n".join(out)))
            return ("ok", "Read the emotion of " + os.path.basename(path) + ".")

        self._run("Reading the emotion...", work)

    def _birdsong_calm(self, bird):
        """Calm or stirred from a birdsong alone. It carried into Persian and Urdu better than the voice did."""
        models, _ = plearn.learned_models()
        m = models.get("birdsong_arousal")
        if m is None:
            return ""
        p = dict(zip(m.labels, m.proba(psd.birdsong_emotion_features(bird))[0]))
        return f"Calm or stirred, from the birdsong: stirred {pct(p.get('stirred', 0))}, calm {pct(p.get('calm', 0))}."

    def _calm_or_stirred(self, y):
        """Calm against stirred from pitch, loudness and rhythm. It is steadier across languages
        than the six emotions, and best when the voice can be compared with its own other recordings."""
        models, _ = plearn.learned_models()
        m = models.get("human_arousal")
        if m is None:
            return ""
        f, field = plearn.voice_arousal_features(y, psd.SR, m)
        mine = [s for s in self.catalog.own if s.get("speaker") == "me" and s.get("file") and os.path.isfile(s["file"])]
        ref = []
        for s in mine[:12]:
            try:
                ref.append(plearn.voice_arousal_features(psd.load_audio(s["file"]), psd.SR, m)[0])
            except Exception:
                continue
        if len(ref) >= 3:
            R = np.array(ref)
            basis = f"compared with {len(ref)} of your own recordings"
        else:
            known = [v for v in (plearn.record_vector(r, field) for r in self.learner.store.all("human")) if v and len(v) == len(f)]
            R = np.array(known) if known else None
            basis = "compared with many voices; add three or more of your own recordings for a steadier reading"
        if R is None:
            return ""
        z = (f - R.mean(axis=0)) / (R.std(axis=0) + 1e-6)
        p = dict(zip(m.labels, m.proba(z)[0]))
        return f"Calm or stirred: stirred {pct(p.get('stirred', 0))}, calm {pct(p.get('calm', 0))} ({basis})."

    # ------------------------------------------------------------ identify

    def _build_identify_tab(self):
        tab = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(tab, text="Identify")
        self.identify_tab = tab
        top = ttk.Frame(tab)
        top.pack(fill="x")
        ttk.Button(top, text="Identify a sound file...", command=self._identify_file).pack(side="left")
        self.identify_record_button = ttk.Button(top, text="Record and identify", command=self._identify_record)
        self.identify_record_button.pack(side="left", padx=6)
        ttk.Label(top, text="Animal species, if you know it (optional):").pack(side="left", padx=(12, 4))
        self.identify_species = tk.StringVar()
        ttk.Entry(top, textvariable=self.identify_species, width=24).pack(side="left")
        self.identify_text = tk.Text(tab, wrap="word", relief="flat", font=("Segoe UI", 11))
        self.identify_text.pack(fill="both", expand=True, pady=(8, 0))
        self._identify_recording = None
        try:
            sc = pid.scores()
            intro = [
                "Load or record any sound, a person speaking or an animal calling. The program works out which it is, then gives "
                "its meaning and emotional context, with how sure it is for each part.",
                "",
                "For a person: the language it sounds like, the words (English only), the emotion and whether the voice sounds "
                "calm or stirred. For an animal: the kind of animal, the closest known calls and their meanings, the situation "
                "the call fits, calm or stirred, and whether the animal's state sounds positive or negative.",
                "",
                "How often each part was right on recordings the program never learned from: person or animal "
                f"{pct(sc.get('human_or_animal', 0))}; language {pct(sc.get('language', 0))} among "
                f"{len(pid.models()['language'].languages)} languages; kind of animal {pct(sc.get('animal_kind', 0))}; "
                f"emotion in a voice {pct(sc.get('voice_emotion', 0))}; animal state positive or negative "
                f"{pct(sc.get('animal_positive_or_negative', 0))}.",
            ]
        except Exception as e:
            intro = [f"The identification models could not be loaded: {e}"]
        self._set_text(self.identify_text, "\n".join(intro))

    def _identify(self, y, sr, name):
        species = self.identify_species.get().strip() or None

        def work():
            calls = None
            try:
                import speech_to_birdsong_gui as polk
                mapped, _ = pas.library_repertoire()
                calls = list(polk.ANIMAL_REPERTOIRE) + mapped
            except Exception:
                calls = None
            r = pid.identify(y, sr, recognizer=self.recognizer, store=self.learner.store, species=species, polk_calls=calls)
            self.last_identification = r
            self._jobs.put(("identify_text", name + "\n\n" + pid.describe(r)))
            who = "a person" if "human" in r else "an animal"
            return ("ok", f"Identified {name}: it sounds like {who}.")

        self.tabs.select(self.identify_tab)
        self._run("Identifying the sound...", work)

    def _identify_file(self):
        path = filedialog.askopenfilename(title="Choose a sound to identify",
                                          filetypes=[("Audio", "*.wav *.mp3 *.flac *.ogg *.m4a"), ("All files", "*.*")])
        if not path:
            return
        try:
            import librosa
            y, sr = librosa.load(path, sr=psd.SR, mono=True, duration=pid.MAX_SECONDS)
        except Exception as e:
            messagebox.showerror(TITLE, f"Could not read that file:\n{e}")
            return
        self._identify(y, sr, os.path.basename(path))

    def _identify_record(self):
        if self._identify_recording is None:
            try:
                import sounddevice as sd
                chunks = []
                stream = sd.InputStream(samplerate=psd.SR, channels=1, dtype="float32",
                                        callback=lambda data, frames, t, status: chunks.append(data.copy()))
                stream.start()
                self._identify_recording = (stream, chunks)
                self.identify_record_button.configure(text="Stop and identify")
                self.status.set("Recording... press Stop and identify when the sound is done.")
            except Exception as e:
                messagebox.showerror(TITLE, f"Could not open the microphone:\n{e}")
            return
        stream, chunks = self._identify_recording
        self._identify_recording = None
        self.identify_record_button.configure(text="Record and identify")
        try:
            stream.stop()
            stream.close()
        except Exception:
            pass
        if chunks:
            self._identify(np.concatenate(chunks)[:, 0], psd.SR, time.strftime("Recording at %H:%M:%S"))

    def _open_compare(self):
        """Opens Polk's comparison window: record or load a voice, turn it into birdsong and see
        the animal calls it matches most closely, side by side with their meanings."""
        try:
            kwargs = {}
            if sys.platform.startswith("win"):
                kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.Popen(compare_window_command(), **kwargs)
            self.status.set("Opening the comparison window...")
        except Exception as e:
            messagebox.showerror(TITLE, f"Could not open the comparison window:\n{e}")

    # ------------------------------------------------------------ learning

    def _build_learning_tab(self):
        tab = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(tab, text="Learning")
        self.settings = plearn.load_settings()
        self.keep_learning = tk.BooleanVar(value=bool(self.settings.get("keep_learning", True)))
        top = ttk.Frame(tab)
        top.pack(fill="x")
        ttk.Checkbutton(top, text="Keep learning from new public recordings while this program is open",
                        variable=self.keep_learning, command=self._toggle_learning).pack(side="left")
        ttk.Button(top, text="Learn one round now", command=self._learn_now).pack(side="right")
        row = ttk.Frame(tab)
        row.pack(fill="x", pady=6)
        ttk.Label(row, text="xeno-canto API key (free with a xeno-canto account; needed for animal recordings):").pack(side="left")
        self.xc_key = tk.StringVar(value=self.settings.get("xeno_canto_key", ""))
        ttk.Entry(row, textvariable=self.xc_key, show="*", width=36).pack(side="left", padx=6)
        ttk.Button(row, text="Save key", command=self._save_key).pack(side="left")
        rowf = ttk.Frame(tab)
        rowf.pack(fill="x", pady=(0, 6))
        ttk.Label(rowf, text="Freesound API key (free with a Freesound account; optional, adds Freesound animal sounds):").pack(side="left")
        self.fs_key = tk.StringVar(value=self.settings.get("freesound_key", ""))
        ttk.Entry(rowf, textvariable=self.fs_key, show="*", width=36).pack(side="left", padx=6)
        ttk.Button(rowf, text="Save key", command=self._save_fs_key).pack(side="left")
        rowl = ttk.Frame(tab)
        rowl.pack(fill="x", pady=(0, 6))
        self.library_label = tk.StringVar()
        ttk.Label(rowl, textvariable=self.library_label).pack(side="left")
        ttk.Button(rowl, text="Empty it", command=self._clear_library).pack(side="right")
        ttk.Button(rowl, text="Open its folder", command=self._open_library).pack(side="right", padx=6)
        ttk.Button(rowl, text="Get animal sounds...", command=self._ask_animals).pack(side="right")
        self._show_library()
        row2 = ttk.Frame(tab)
        row2.pack(fill="x")
        ttk.Button(row2, text="Add my animal recording...", command=self._add_animal).pack(side="left")
        ttk.Button(row2, text="Read animal emotion from a recording...", command=self._read_animal).pack(side="left", padx=6)
        cols = ("time", "voices", "animals", "emotion", "voice_calm", "animal_calm", "situation", "valence")
        self.learn_tree = ttk.Treeview(tab, columns=cols, show="headings", height=7)
        for c, text, w in (("time", "Round", 120), ("voices", "Voices learned", 100), ("animals", "Animal calls learned", 130),
                           ("emotion", "Six emotions (voices)", 140), ("voice_calm", "Calm or stirred (voices)", 150),
                           ("animal_calm", "Calm or stirred (animals)", 160), ("situation", "Situation (animals)", 130),
                           ("valence", "Positive or negative (animals)", 180)):
            self.learn_tree.heading(c, text=text)
            self.learn_tree.column(c, width=w, anchor="w")
        self.learn_tree.pack(fill="x", pady=6)
        self.learn_text = tk.Text(tab, wrap="word", relief="flat", font=("Segoe UI", 10), height=12)
        self.learn_text.pack(fill="both", expand=True)
        self._fill_learning_history()
        self._set_text(self.learn_text, "\n".join([
            "While the box above is ticked, the program fetches a few public recordings every "
            f"{self.settings.get('minutes_between_rounds', 10)} minutes, keeps its measurements of them, deletes the audio (apart "
            "from the animal clips it keeps in the animal library) and retrains its readings on this computer. Untick it to stop. Each round is scored on voices and species it did not "
            "learn from, so the rows above show whether it is getting better. Guessing would score 17% for six emotions and "
            "50% for calm or stirred.",
            "",
            "Where it learns from: English voices in CREMA-D and RAVDESS; the emotions you set on your own recordings in Catalog; "
            "animal calls from xeno-canto (with your key), tagged as alarm, aggressive, distress, begging, contact call or song; "
            "animal recordings from iNaturalist (no key needed), labelled when the observer wrote what was happening; "
            "Freesound animal sounds (with your key); cows, goats, horses, pigs, sheep and wild boar recorded by researchers in "
            "situations they judged positive (reunited, food coming, play) or negative (separated, frustrated, fighting); "
            "and the animal recordings you add here with what was happening.",
            "",
            "Animal sounds from the internet also go into the animal library on this computer (an 8-second clip of each, with its "
            "credit), and Compare with animals matches your birdsong against them as well as against Polk's own animal calls. "
            "While the box above is ticked, each round adds a few from iNaturalist (and Freesound, with your key). Get animal "
            "sounds fetches more at once, from the sources you pick, and can fetch examples of each labelled situation from Zenodo.",
            "",
            "Animal readings: calm or stirred (alarm, aggression, distress and begging against contact calls), the "
            "situation a call fits (threat, need, contact or courtship), and whether the animal's state is positive or "
            "negative. They work best when the species has been learned.",
        ]))

    @staticmethod
    def _p(v):
        return pct(v) if isinstance(v, (int, float)) else ""

    def _fill_learning_history(self):
        self.learn_tree.delete(*self.learn_tree.get_children())
        for r in reversed(plearn.history()[-50:]):
            self.learn_tree.insert("", "end", values=(
                r.get("time", ""), r.get("human_recordings", ""), r.get("animal_recordings", ""),
                self._p(r.get("human_emotion_accuracy")), self._p(r.get("human_calm_vs_stirred_accuracy")),
                self._p(r.get("animal_calm_vs_stirred_accuracy")), self._p(r.get("animal_situation_accuracy")),
                self._p(r.get("animal_valence_accuracy"))))

    def _show_learning(self, r):
        self._fill_learning_history()
        if r.get("error"):
            self.status.set(f"A learning round stopped: {r['error']}")
        else:
            a = r.get("added", {})
            msg = f"Learning round done: {a.get('human', 0)} voices and {a.get('animal', 0)} animal calls added."
            if a.get("errors"):
                msg += " Could not reach: " + "; ".join(e.split(":")[0] for e in a["errors"]) + "."
            self.status.set(msg)

    def _toggle_learning(self):
        self.settings = plearn.load_settings()
        self.settings["keep_learning"] = bool(self.keep_learning.get())
        plearn.save_settings(self.settings)
        if self.settings["keep_learning"]:
            self.learner.wake.set()
            self.status.set("Learning is on.")
        else:
            self.status.set("Learning is off. Nothing more is fetched.")

    def _save_fs_key(self):
        self.settings = plearn.load_settings()
        self.settings["freesound_key"] = self.fs_key.get().strip()
        plearn.save_settings(self.settings)
        self.status.set("Saved the Freesound key on this computer.")

    def _show_library(self):
        try:
            s = pas.library_summary()
            src = ", ".join(s["sources"]) if s["sources"] else "none yet"
            self.library_label.set(f"Animal library: {s['recordings']} recordings of {s['species']} kinds of animal, "
                                   f"{s['with_meaning']} with a known meaning (from {src}).")
        except Exception as e:
            self.library_label.set(f"Animal library: could not be read ({e}).")

    def _open_library(self):
        d = pas.library_dir()
        try:
            if sys.platform.startswith("win"):
                os.startfile(d)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", d])
            else:
                subprocess.Popen(["xdg-open", d])
        except Exception:
            messagebox.showinfo(TITLE, d)

    def _clear_library(self):
        if messagebox.askyesno(TITLE, "Delete every recording in the animal library on this computer? What the program "
                                      "learned from them stays."):
            pas.clear_library()
            self._show_library()
            self.status.set("The animal library is empty.")

    def _ask_animals(self):
        self.settings = plearn.load_settings()
        win = tk.Toplevel(self)
        win.title("Get animal sounds from the internet")
        win.transient(self)
        win.resizable(False, False)
        f = ttk.Frame(win, padding=14)
        f.pack(fill="both")
        ttk.Label(f, text="Polk downloads openly licensed animal recordings, keeps an 8-second clip of each in the animal\n"
                          "library for Compare with animals, and learns from them.").grid(row=0, column=0, columnspan=2, sticky="w")
        has_xc = bool((self.settings.get("xeno_canto_key") or "").strip())
        has_fs = bool((self.settings.get("freesound_key") or "").strip())
        use = {
            "inaturalist": tk.BooleanVar(value=True),
            "xeno-canto": tk.BooleanVar(value=has_xc),
            "freesound": tk.BooleanVar(value=has_fs),
        }
        ttk.Checkbutton(f, text="iNaturalist: recordings people made of animals they saw (no key needed)",
                        variable=use["inaturalist"]).grid(row=1, column=0, columnspan=2, sticky="w", pady=2)
        ttk.Checkbutton(f, text="xeno-canto: birds, frogs, insects and mammals by call type" + ("" if has_xc else " (add your key in Learning)"),
                        variable=use["xeno-canto"], state="normal" if has_xc else "disabled").grid(row=2, column=0, columnspan=2, sticky="w", pady=2)
        ttk.Checkbutton(f, text="Freesound: animal sounds tagged by who recorded them" + ("" if has_fs else " (add your key in Learning)"),
                        variable=use["freesound"], state="normal" if has_fs else "disabled").grid(row=3, column=0, columnspan=2, sticky="w", pady=2)
        zen = {k: tk.BooleanVar(value=False) for k in pas.ZENODO_SETS}
        names = {"ungulates": "Cows, goats, horses, pigs, sheep and wild boar in positive and negative situations",
                 "pigs": "Pigs in 17 situations, positive and negative",
                 "cats": "Cats brushed, waiting for food or alone"}
        ttk.Label(f, text="Examples of each situation from researchers' collections on Zenodo (downloaded once, then deleted):").grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(8, 2))
        for r, k in enumerate(pas.ZENODO_SETS, start=5):
            ttk.Checkbutton(f, text=f"{names[k]} ({pas.ZENODO_SETS[k]['size_mb']} MB download)", variable=zen[k]).grid(
                row=r, column=0, columnspan=2, sticky="w", pady=1)
        ttk.Label(f, text="How many recordings:").grid(row=9, column=0, sticky="w", pady=(8, 2))
        n = tk.IntVar(value=30)
        ttk.Spinbox(f, from_=1, to=200, textvariable=n, width=6).grid(row=9, column=1, sticky="w", pady=(8, 2))
        ttk.Label(f, text="Animal (blank for any; a name like 'dog' or 'Parus major'):").grid(row=10, column=0, sticky="w")
        taxon = tk.StringVar()
        ttk.Entry(f, textvariable=taxon, width=30).grid(row=10, column=1, sticky="w")

        def go():
            chosen = [k for k, v in use.items() if v.get()]
            zchosen = [k for k, v in zen.items() if v.get()]
            try:
                count = max(1, int(n.get()))
            except Exception:
                count = 30
            win.destroy()
            if chosen or zchosen:
                self._gather_animals(chosen, zchosen, count, taxon.get().strip() or None)

        ttk.Button(f, text="Start", command=go).grid(row=11, column=0, sticky="w", pady=(10, 0))
        ttk.Button(f, text="Cancel", command=win.destroy).grid(row=11, column=1, sticky="e", pady=(10, 0))

    def _gather_animals(self, sources, zenodo, n, taxon):
        def work():
            counts = pas.gather(plearn.load_settings(), n=n, sources=sources, taxon=taxon, zenodo=zenodo,
                                store=self.learner.store, library=True, stop=self._stop,
                                progress=self._progress("Animal sound"))
            self._jobs.put(("library", None))
            if not counts:
                return ("ok", "No new animal recordings were found. Try another animal or source.")
            got = ", ".join(f"{v} from {k}" for k, v in counts.items())
            return ("ok", f"Added animal recordings: {got}. Compare with animals now matches against them too.")

        self._run("Getting animal sounds from the internet...", work)

    def _save_key(self):
        self.settings = plearn.load_settings()
        self.settings["xeno_canto_key"] = self.xc_key.get().strip()
        plearn.save_settings(self.settings)
        self.status.set("Saved the xeno-canto key on this computer.")

    def _learn_now(self):
        if self.learner.busy:
            self.status.set("A learning round is already running.")
            return
        threading.Thread(target=self.learner.run_round, daemon=True).start()
        self.status.set("Learning one round...")

    def _set_my_emotion(self):
        s = self._current_sample()
        if not s or s not in self.catalog.own:
            messagebox.showinfo(TITLE, "Choose one of your own recordings in Catalog first.")
            return
        win = tk.Toplevel(self)
        win.title("Set the emotion")
        win.transient(self)
        f = ttk.Frame(win, padding=12)
        f.pack()
        ttk.Label(f, text="Which emotion is in this recording? The program learns from your answer.").pack(anchor="w")
        var = tk.StringVar(value=s.get("my_emotion") or s.get("emotion", "neutral"))
        ttk.Combobox(f, textvariable=var, values=psd.EMOTIONS, state="readonly").pack(anchor="w", pady=6)

        def ok():
            s["my_emotion"] = var.get()
            self.catalog.save()
            win.destroy()
            self.status.set(f"Set {s['id']} as {var.get()}. It is used in the next learning round.")

        ttk.Button(f, text="Save", command=ok).pack(anchor="w")

    ANIMAL_CONTEXTS = [
        ("Danger or a predator nearby (alarm)", "alarm call"),
        ("Fighting, chasing or threatening (aggression)", "aggressive call"),
        ("Caught, hurt or trapped (distress)", "distress call"),
        ("Begging, or being fed (young asking for food)", "begging call"),
        ("Calm, keeping in touch with others (contact)", "call"),
        ("Singing, courting or claiming territory (song)", "song"),
    ]

    def _add_animal(self):
        path = filedialog.askopenfilename(title="Choose a recording of an animal",
                                          filetypes=[("Audio", "*.wav *.mp3 *.flac *.ogg *.m4a"), ("All files", "*.*")])
        if not path:
            return
        win = tk.Toplevel(self)
        win.title("What was happening?")
        win.transient(self)
        f = ttk.Frame(win, padding=12)
        f.pack()
        ttk.Label(f, text="Which animal is it (species or kind, for example 'dog' or 'Turdus merula')?").pack(anchor="w")
        sp = tk.StringVar()
        ttk.Entry(f, textvariable=sp, width=40).pack(anchor="w", pady=4)
        ttk.Label(f, text="What was happening when it made the sound?").pack(anchor="w")
        ctx = tk.StringVar(value=self.ANIMAL_CONTEXTS[0][0])
        ttk.Combobox(f, textvariable=ctx, values=[c[0] for c in self.ANIMAL_CONTEXTS], state="readonly", width=48).pack(anchor="w", pady=4)

        def ok():
            species = sp.get().strip() or "unknown animal"
            ctype = dict(self.ANIMAL_CONTEXTS)[ctx.get()]
            win.destroy()

            def work():
                import librosa
                y, _ = librosa.load(path, sr=32000, mono=True, duration=60.0)
                st = os.stat(path)
                rec = {"id": f"mine_{os.path.basename(path)}_{int(st.st_mtime)}", "species": species, "type": ctype,
                       "source": "my recordings", "structure": psd.structure_features(y, 32000, 60.0, 10000.0).tolist(),
                       "general": plearn.general_features(y, 32000)}
                self.learner.store.add("animal", rec)
                self.learner.store.save()
                return ("ok", f"Learned your {species} recording as '{ctype}'. It is used in the next learning round.")

            self._run("Measuring the animal recording...", work)

        ttk.Button(f, text="Add", command=ok).pack(anchor="w", pady=6)

    def _read_animal(self):
        path = filedialog.askopenfilename(title="Choose a recording of an animal",
                                          filetypes=[("Audio", "*.wav *.mp3 *.flac *.ogg *.m4a"), ("All files", "*.*")])
        if not path:
            return
        species = simpledialog.askstring(TITLE, "Which species is it? Leave empty if you don't know.", parent=self) or ""

        def work():
            import librosa
            y, _ = librosa.load(path, sr=32000, mono=True, duration=60.0)
            r = plearn.read_animal(y, 32000, self.learner.store, species.strip() or None, 60.0, 10000.0)
            out = [os.path.basename(path), ""]
            labels = {"animal_calm_vs_stirred": "Calm or stirred", "animal_situation": "Situation the call fits",
                      "animal_valence": "Positive or negative state"}
            for k, name in labels.items():
                if k in r:
                    out.append(name + ": " + ", ".join(f"{a} {pct(v)}" for a, v in sorted(r[k].items(), key=lambda kv: -kv[1])) + ".")
            if len(out) == 2:
                out.append("The animal readings are not trained yet. Add a xeno-canto key or your own animal recordings and let it learn.")
            out.append("(" + r["basis"] + ")")
            self._jobs.put(("learning_text", "\n".join(out)))
            return ("ok", "Read the animal recording.")

        self._run("Reading the animal recording...", work)

    def _build_credits_tab(self):
        tab = ttk.Frame(self.tabs, padding=10)
        self.tabs.add(tab, text="Sources and credits")
        t = tk.Text(tab, wrap="word", relief="flat", font=("Segoe UI", 10))
        t.pack(fill="both", expand=True)
        lines = [
            "Where the human speech comes from",
            "",
        ]
        for key, s in psd.SOURCES.items():
            lines += [f"{s['name']}: {s['what']}.", f"Licence: {s['licence']}.", f"Credit: {s['credit']}.", ""]
        lines += [
            "Where the animal sounds come from",
            "",
            "xeno-canto (https://xeno-canto.org): recordings by many recordists, each under its own Creative Commons licence; "
            "fetched with your API key.",
            "iNaturalist (https://www.inaturalist.org): sounds attached to observations, each under its own Creative Commons "
            "licence or CC0, credited to its observer.",
            "Freesound (https://freesound.org): sounds under CC0, CC BY or CC BY-NC, credited to their uploaders; fetched with your API key.",
            "Zenodo collections (CC BY 4.0): Lefèvre, Sypherd and Briefer, emotional valence across ungulate vocalizations "
            "(record 14636641); Briefer et al., the Soundwel Database of labelled pig vocalizations (record 8252482); "
            "Ludovico et al., CatMeows (record 4008297).",
            "Every clip in the animal library keeps its credit, licence and link, shown in Compare with animals. The library is "
            "in the animal_library folder below.",
            "",
            "Your own recordings stay on this computer. Polk keeps what it learned from them in its folder:",
            psd.user_data_dir(),
            "",
            "Speech recognition: PocketSphinx with its US English model (BSD licence), running on this computer.",
            "",
        ]
        try:
            info = psd.EmotionModel().info
            lines += [
                "Emotion: a small model trained on CREMA-D clips, using the emotion that listeners heard in the voice alone. "
                f"On actors it never saw it names the emotion listeners heard {pct(info['held_out_accuracy'])} of the time "
                f"(guessing would be {pct(info['chance'])}), so treat it as a hint, not a verdict.",
            ]
        except Exception:
            pass
        t.insert("1.0", "\n".join(lines))
        t.configure(state="disabled")

    # ------------------------------------------------------------ background work

    def _load_engine(self):
        try:
            self.emotion_model = psd.EmotionModel()
            self.recognizer = psd.Recognizer()
            self._jobs.put(("status", "Ready."))
        except Exception as e:
            self._jobs.put(("status", f"Speech recognition could not start: {e}"))
        self._engine_ready.set()

    def _pump(self):
        try:
            while True:
                kind, value = self._jobs.get_nowait()
                if kind == "status":
                    self.status.set(value)
                elif kind == "progress":
                    k, n, label = value
                    self.progress.configure(maximum=max(n, 1), value=k)
                    self.status.set(label)
                elif kind == "emotion_text":
                    self._set_text(self.emo_text, value)
                elif kind == "learning_text":
                    self._set_text(self.learn_text, value)
                elif kind == "identify_text":
                    self._set_text(self.identify_text, value)
                elif kind == "learned":
                    self._show_learning(value)
                    self._show_library()
                elif kind == "library":
                    self._show_library()
                elif kind == "done":
                    self._finish(value)
        except queue.Empty:
            pass
        self.after(100, self._pump)

    def _run(self, label, work):
        if self._busy:
            messagebox.showinfo(TITLE, "Polk is still working on the last job. Press Stop or wait for it to finish.")
            return
        self._busy = True
        self._stop.clear()
        self.stop_button.configure(state="normal")
        for b in self.buttons:
            if b is not self.record_button:
                b.configure(state="disabled")
        self.status.set(label)

        def runner():
            self._engine_ready.wait()
            try:
                result = work()
            except Exception as e:
                result = ("error", str(e))
            self._jobs.put(("done", result))

        threading.Thread(target=runner, daemon=True).start()

    def _finish(self, result):
        self._busy = False
        self.stop_button.configure(state="disabled")
        for b in self.buttons:
            b.configure(state="normal")
        self.progress.configure(value=0)
        kind, msg = result
        self._fill_catalog()
        self._fill_dictionary()
        self.status.set(msg)
        if kind == "error":
            messagebox.showerror(TITLE, msg)

    def _progress(self, verb):
        def cb(k, n, label):
            self._jobs.put(("progress", (k, n, f"{verb} {k + 1} of {n}: {label}")))
        return cb

    def _stop_work(self):
        self._stop.set()
        self.status.set("Stopping after the current sample...")

    # ------------------------------------------------------------ gathering

    def _ask_internet(self):
        win = tk.Toplevel(self)
        win.title("Get samples from the internet")
        win.transient(self)
        win.resizable(False, False)
        f = ttk.Frame(win, padding=14)
        f.pack(fill="both")
        ttk.Label(f, text="Polk downloads openly licensed recordings of people speaking,\nturns each word into birdsong and adds it to the catalog.").grid(row=0, column=0, columnspan=2, sticky="w")
        use = {}
        for r, (key, s) in enumerate(psd.SOURCES.items(), start=1):
            use[key] = tk.BooleanVar(value=True)
            ttk.Checkbutton(f, text=f"{s['name']} ({s['licence'].split(';')[0]})", variable=use[key]).grid(row=r, column=0, columnspan=2, sticky="w", pady=2)
        ttk.Label(f, text="New recordings per word:").grid(row=4, column=0, sticky="w", pady=(8, 2))
        per = tk.IntVar(value=10)
        ttk.Spinbox(f, from_=1, to=200, textvariable=per, width=6).grid(row=4, column=1, sticky="w", pady=(8, 2))
        ttk.Label(f, text="Words (blank for the first 20):").grid(row=5, column=0, sticky="w")
        words = tk.StringVar()
        ttk.Entry(f, textvariable=words, width=34).grid(row=5, column=1, sticky="w")
        ttk.Label(f, text="Words these recordings contain: " + ", ".join(psd.FIRST_WORDS) + ", and the other words of the CREMA-D sentences.",
                  wraplength=430, foreground="#555").grid(row=6, column=0, columnspan=2, sticky="w", pady=(4, 8))

        def go():
            chosen = [k for k, v in use.items() if v.get()]
            wl = [w.strip().lower() for w in words.get().replace(",", " ").split() if w.strip()] or None
            try:
                n = max(1, int(per.get()))
            except Exception:
                n = 10
            win.destroy()
            if chosen:
                self._gather(chosen, n, wl)

        ttk.Button(f, text="Start", command=go).grid(row=7, column=0, sticky="w")
        ttk.Button(f, text="Cancel", command=win.destroy).grid(row=7, column=1, sticky="e")

    def _gather(self, sources, per_word, words):
        def work():
            self._jobs.put(("status", "Choosing recordings..."))
            plan = psd.plan_internet_samples(sources, per_word, words, catalog=self.catalog)
            if not plan:
                return ("ok", "Nothing new to gather for those words.")
            added, failed = psd.gather_from_internet(plan, self.catalog, self.recognizer, self.emotion_model,
                                                     progress=self._progress("Learning from recording"), stop=self._stop)
            msg = f"Added {added} recordings from the internet."
            if failed:
                msg += f" {len(failed)} could not be read (first: {failed[0][0]}: {failed[0][1]})."
            return ("ok", msg + " Press Build dictionary to update the dictionary.")

        self._run("Gathering recordings...", work)

    def _ask_files(self):
        paths = filedialog.askopenfilenames(
            title="Choose recordings of people speaking",
            filetypes=[("Audio", "*.wav *.mp3 *.flac *.ogg *.m4a"), ("All files", "*.*")],
        )
        if paths:
            self._add_files(list(paths))

    def _add_files(self, paths):
        def work():
            added, failed = psd.add_user_recordings(paths, self.catalog, self.recognizer, self.emotion_model,
                                                    progress=self._progress("Learning from"), stop=self._stop)
            msg = f"Added {added} of your recordings."
            if failed:
                msg += f" {len(failed)} could not be read ({failed[0][0]}: {failed[0][1]})."
            return ("ok", msg + " If a word was misheard, select the sample in Catalog and press Correct the words.")

        self._run("Reading your recordings...", work)

    def _toggle_record(self):
        if self._recording is None:
            try:
                import sounddevice as sd

                chunks = []
                stream = sd.InputStream(samplerate=psd.SR, channels=1, dtype="float32",
                                        callback=lambda data, frames, t, status: chunks.append(data.copy()))
                stream.start()
                self._recording = (stream, chunks)
                self.record_button.configure(text="Stop recording")
                self.status.set("Recording... speak, then press Stop recording.")
            except Exception as e:
                messagebox.showerror(TITLE, f"Could not open the microphone:\n{e}")
            return
        stream, chunks = self._recording
        self._recording = None
        self.record_button.configure(text="Record my voice")
        try:
            stream.stop()
            stream.close()
        except Exception:
            pass
        if not chunks:
            return
        import soundfile as sf

        folder = os.path.join(psd.user_data_dir(), "my recordings")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, time.strftime("recording %Y-%m-%d %H-%M-%S.wav"))
        sf.write(path, np.concatenate(chunks)[:, 0], psd.SR)
        self._add_files([path])

    # ------------------------------------------------------------ dictionary

    def _start_build(self):
        include = self.include_bundled.get()

        def work():
            d = psd.build_dictionary(self.catalog, include_bundled=include, progress=self._progress("Finding the common form of word"))
            if not d["entries"]:
                return ("ok", f"No word has {psd.MIN_SAMPLES_PER_WORD} samples yet. Gather or add more recordings.")
            self.dictionary_path = psd.save_dictionary(d)
            self.dictionary = d
            done = "All of the first 20 words are in it." if d["first_words_complete"] else f"{d['first_words_done']} of the first 20 words are in it."
            return ("ok", f"The dictionary now has {d['words']} words. {done}")

        self._run("Building the dictionary...", work)

    def _export(self):
        if not self.dictionary:
            messagebox.showinfo(TITLE, "There is no dictionary yet. Press Build dictionary first.")
            return
        folder = filedialog.askdirectory(title="Choose a folder for the birdsong dictionary")
        if not folder:
            return
        target = os.path.join(folder, "Polk birdsong dictionary")
        d = self.dictionary
        self._run("Writing the dictionary's birdsong files...", lambda: ("ok", f"Saved the dictionary to {psd.export_dictionary(d, target)}"))

    def _fill_dictionary(self):
        self.dict_tree.delete(*self.dict_tree.get_children())
        d = self.dictionary
        if not d:
            self.dict_heading.set("No dictionary yet. Gather or add recordings, then press Build dictionary.")
            return
        first = "all of the first 20 words" if d.get("first_words_complete") else f"{d.get('first_words_done', 0)} of the first 20 words"
        self.dict_heading.set(f"{d['words']} words, including {first}. Built {d.get('built', '')}.")
        for k, e in enumerate(d["entries"]):
            main = e["forms"][0]
            emo = e["labelled_emotions"] or e["detected_emotions"]
            top = max(emo, key=emo.get) if emo else ""
            self.dict_tree.insert("", "end", iid=str(k), values=(
                e["word"], f"{main['description']}, {main['seconds']} s", f"{pct(main['share'])} ({main['count']})", e["samples"], e["speakers"], top))
        if d["entries"]:
            self.dict_tree.selection_set("0")

    def _current_entry(self):
        sel = self.dict_tree.selection()
        if not sel or not self.dictionary:
            return None
        return self.dictionary["entries"][int(sel[0])]

    def _form_options(self, e):
        opts = []
        for j, f in enumerate(e["forms"]):
            label = "Most common form" if j == 0 else f"Form {j + 1}"
            opts.append((f"{label} ({pct(f['share'])}, {f['seconds']} s)", f))
        for emo, f in e["by_emotion"].items():
            opts.append((f"Emotion: {emo} ({f['samples']} samples)", f))
        return opts

    def _show_entry(self):
        e = self._current_entry()
        if not e:
            return
        main = e["forms"][0]
        lines = [
            f"{e['word']}",
            f"Most common birdsong form: {main['description']}, {main['seconds']} s.",
            f"{main['count']} of {e['samples']} samples ({pct(main['share'])}) from {e['speakers']} speakers use this form.",
        ]
        if main["share"] < 0.1:
            lines.append("No form is clearly favoured yet: the samples of this word are spread over many forms.")
        if len(e["forms"]) > 1:
            lines.append("Other forms: " + "; ".join(f"{f['description']}, {f['seconds']} s ({pct(f['share'])})" for f in e["forms"][1:]) + ".")
        emo = e["labelled_emotions"]
        if emo:
            lines.append("Emotion listeners heard: " + ", ".join(f"{k} {v}" for k, v in emo.items()) + ".")
        det = e["detected_emotions"]
        if det:
            lines.append("Emotion Polk detected: " + ", ".join(f"{k} {v}" for k, v in det.items()) + ".")
        pm = main.get("pitch_movement") or {}
        if pm:
            lines.append("Pitch of the spoken word in this form: " + ", ".join(f"{k} {v}" for k, v in pm.items()) + ".")
        if e["by_emotion"]:
            lines.append("")
            lines.append("How emotion changes the birdsong (most common form among the samples with each emotion):")
            for emo_name, f in e["by_emotion"].items():
                diff = f.get("differs_from_main_semitones", 0)
                same = (f"close to the main form, {diff} semitones apart" if diff < psd.SAME_FORM_SEMITONES
                        else f"a different form, {diff} semitones apart")
                lines.append(f"- {emo_name.capitalize()} ({f['samples']} samples): {f['description']} ({same}).")
        self._set_text(self.entry_text, "\n".join(lines))
        opts = self._form_options(e)
        self._opts = dict(opts)
        self.form_box.configure(values=[o[0] for o in opts])
        self.form_choice.set(opts[0][0])
        self._draw_form()

    def _chosen_form(self):
        return getattr(self, "_opts", {}).get(self.form_choice.get())

    def _draw_form(self):
        f = self._chosen_form()
        if not f:
            return
        import librosa

        y = psd.render_track(f["track"])
        self.ax.clear()
        S = librosa.amplitude_to_db(np.abs(librosa.stft(y, n_fft=512, hop_length=128)), ref=np.max)
        self.ax.imshow(S, origin="lower", aspect="auto", cmap="magma",
                       extent=[0, len(y) / psd.SR, 0, psd.SR / 2000.0], vmin=-60, vmax=0)
        self.ax.set_ylim(0, 8)
        self.ax.set_xlabel("seconds")
        self.ax.set_ylabel("kHz")
        self.ax.set_title(f"{self._current_entry()['word']}: {self.form_choice.get()}", fontsize=9)
        self.fig.tight_layout()
        self.canvas.draw_idle()

    def _play_form(self):
        f = self._chosen_form()
        if f:
            self._play(psd.render_track(f["track"]), psd.SR)

    def _play_example(self):
        e = self._current_entry()
        f = self._chosen_form()
        if not e or not f:
            return
        ex = f["example"]
        sample = next((s for s in self.catalog.samples() if s["id"] == ex["sample"]), None)
        if sample is None:
            messagebox.showinfo(TITLE, "That sample is no longer in the catalog.")
            return
        self._play_sample_word_of(sample, ex["word_index"])

    # ------------------------------------------------------------ catalog

    def _fill_catalog(self):
        self.cat_tree.delete(*self.cat_tree.get_children())
        include = self.include_bundled.get()
        groups = self.catalog.sorted_view(self.sort_key.get(), include_bundled=include)
        self._groups = groups
        total = len(self.catalog.samples(include))
        self.catalog_count.set(f"{total} samples ({len(self.catalog.own)} gathered or added by you)")
        firsts = [g for g in psd.FIRST_WORDS if g in groups] if self.sort_key.get() == "word" else []
        for name in firsts + [g for g in groups if g not in firsts]:
            iid = "g::" + name
            self.cat_tree.insert("", "end", iid=iid, text=f"{name} ({len(groups[name])})", open=False)
            self.cat_tree.insert(iid, "end", iid=iid + "::placeholder", text="...")

    def _open_group(self, _event=None):
        iid = self.cat_tree.focus()
        if not iid.startswith("g::") or not self.cat_tree.exists(iid + "::placeholder"):
            return
        self.cat_tree.delete(iid + "::placeholder")
        name = iid[3:]
        for s in self._groups.get(name, [])[:2000]:
            t = s.get("tone", {})
            emo = s.get("labelled_emotion")
            emo_text = f"{s.get('emotion', '')}" + (f" (heard: {emo})" if emo else "")
            sid = f"s::{name}::{s['id']}"
            if not self.cat_tree.exists(sid):
                self.cat_tree.insert(iid, "end", iid=sid, text=s["id"], values=(
                    s.get("heard") or s.get("text", ""), emo_text,
                    f"{t.get('movement', '')}, {t.get('loudness', '')}, {t.get('pace', '')}", s.get("source", "")))
        if len(self._groups.get(name, [])) > 2000:
            self.cat_tree.insert(iid, "end", text=f"... and {len(self._groups[name]) - 2000} more")

    def _current_sample(self):
        sel = self.cat_tree.selection()
        if not sel or not sel[0].startswith("s::"):
            return None
        sid = sel[0].split("::", 2)[2]
        return next((s for s in self.catalog.samples() if s["id"] == sid), None)

    def _show_sample(self):
        s = self._current_sample()
        if not s:
            return
        t = s.get("tone", {})
        lines = [
            s["id"],
            f"Source: {psd.SOURCES.get(s.get('source'), {}).get('name', s.get('source', ''))}, speaker {s.get('speaker', '')}.",
            f"Speech recognition heard: \"{s.get('heard', '')}\".",
        ]
        if s.get("text") and s.get("text") != s.get("heard"):
            lines.append(f"Words used for the dictionary: \"{s['text']}\".")
        scores = s.get("emotion_scores", {})
        lines.append("Emotion Polk detected: " + ", ".join(f"{k} {pct(v)}" for k, v in sorted(scores.items(), key=lambda kv: -kv[1])[:3]) + ".")
        if s.get("labelled_emotion"):
            lines.append(f"Emotion listeners heard: {s['labelled_emotion']}" + (f" (actor was asked for {s['acted_emotion']})" if s.get("acted_emotion") else "") + ".")
        lines.append(f"Tone: pitch {t.get('movement', '')} around {t.get('pitch_hz', '')} Hz, {t.get('melody', '')} melody, "
                     f"{t.get('loudness', '')} loudness, {t.get('pace', '')} pace.")
        lines.append("")
        lines.append("Each word as birdsong:")
        for w in s.get("words", []):
            wt = w.get("tone", {})
            lines.append(f"- {w['word']} ({w['start']:.2f} to {w['end']:.2f} s): {w['form']}; spoken {wt.get('movement', '')}, {wt.get('stress', '')}.")
        self._set_text(self.sample_text, "\n".join(lines))
        words = [f"{i + 1}. {w['word']}" for i, w in enumerate(s.get("words", []))]
        self.word_box.configure(values=words)
        self.word_choice.set(words[0] if words else "")

    def _play_sample_word(self):
        s = self._current_sample()
        if not s or not self.word_choice.get():
            return
        i = int(self.word_choice.get().split(".")[0]) - 1
        self._play(psd.render_track(s["words"][i]["track"]), psd.SR)

    def _recording_path(self, s):
        """The sample's recording on this computer, downloading it again if it came from the internet."""
        path = s.get("file") or ""
        if path and os.path.isfile(path):
            return path
        url = s.get("url")
        if not url:
            return None
        sub = "audiomnist" if s.get("source") == "audiomnist" else "crema-d"
        dest = os.path.join(psd.user_data_dir(), "downloads", sub, os.path.basename(url))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        psd._download(url, dest)
        return dest

    def _play_sample(self):
        s = self._current_sample()
        if not s:
            return
        try:
            path = self._recording_path(s)
        except Exception as e:
            messagebox.showerror(TITLE, f"Could not get the recording:\n{e}")
            return
        if not path:
            messagebox.showinfo(TITLE, "This sample's recording is not on this computer.")
            return
        self._play(psd.load_audio(path), psd.SR)

    def _play_sample_word_of(self, s, i):
        try:
            path = self._recording_path(s)
        except Exception as e:
            messagebox.showerror(TITLE, f"Could not get the recording:\n{e}")
            return
        if not path:
            messagebox.showinfo(TITLE, "This sample's recording is not on this computer.")
            return
        y = psd.load_audio(path)
        w = s["words"][i]
        self._play(y[int(max(0, w["start"] - 0.03) * psd.SR): int((w["end"] + 0.03) * psd.SR)], psd.SR)

    def _correct_words(self):
        s = self._current_sample()
        if not s:
            return
        if s not in self.catalog.own:
            messagebox.showinfo(TITLE, "Only samples you gathered or added can be changed.")
            return
        text = simpledialog.askstring(TITLE, "Type the words that are said in this recording:", initialvalue=s.get("text", ""), parent=self)
        if not text:
            return

        def work():
            fresh = psd.relabel_words(dict(s, file=self._recording_path(s)), text, self.recognizer, self.emotion_model)
            self.catalog.add(fresh)
            self.catalog.save()
            return ("ok", "Updated the words. Press Build dictionary to use them.")

        self._run("Reading the recording again...", work)

    def _remove_sample(self):
        s = self._current_sample()
        if not s:
            return
        if s not in self.catalog.own:
            messagebox.showinfo(TITLE, "Samples that came with Polk can be left out with the checkbox at the top instead.")
            return
        if messagebox.askyesno(TITLE, f"Remove {s['id']} from the catalog?"):
            self.catalog.remove(s["id"])
            self.catalog.save()
            self._fill_catalog()

    # ------------------------------------------------------------ helpers

    @staticmethod
    def _set_text(widget, text):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state="disabled")

    def _play(self, y, sr):
        self._stop_audio()
        y = np.asarray(y, dtype=np.float32)
        if len(y) == 0:
            return
        peak = float(np.max(np.abs(y)))
        if peak > 0:
            y = 0.9 * y / peak
        try:
            import sounddevice as sd

            sd.play(y, sr)
            return
        except Exception as e:
            err = e
        try:
            import soundfile as sf

            path = os.path.join(tempfile.gettempdir(), "polk_dictionary_preview.wav")
            sf.write(path, y, sr)
            if sys.platform.startswith("win"):
                import winsound
                winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
                return
            for player in ("afplay", "paplay", "aplay"):
                if shutil.which(player):
                    subprocess.Popen([player, path])
                    return
        except Exception as e:
            err = e
        messagebox.showerror(TITLE, f"Could not play the sound:\n{err}")

    def _stop_audio(self):
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass

    def _on_close(self):
        self._stop.set()
        try:
            self.learner.stop()
        except Exception:
            pass
        self._stop_audio()
        if self._recording is not None:
            try:
                self._recording[0].stop()
            except Exception:
                pass
        self.destroy()


def main():
    SpeechDictionaryApp().mainloop()


if __name__ == "__main__":
    main()
