import os
import sys
import json
import tempfile
import threading
import subprocess
import urllib.request
import urllib.parse
import shutil
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

REQUIRED_PACKAGES = ["numpy", "scipy", "librosa", "soundfile", "sounddevice", "matplotlib"]

# Multi-species bioacoustic repertoire with ethological / translated meanings
# Covers songbirds (Zebra Finch, Black-capped Chickadee, Northern Cardinal)
# and non-bird animals (Bottlenose Dolphin, Gunnison's Prairie Dog, Domestic Cat)
ANIMAL_REPERTOIRE = [
    # Zebra Finch (Taeniopygia guttata)
    {
        "species": "Zebra Finch",
        "scientific": "Taeniopygia guttata",
        "id": "zf_distance",
        "name": "Distance Call (DC)",
        "category": "Songbird — Long-Distance Contact",
        "meaning": "Long-range contact signal used to locate a mate or flock members when out of sight ('Where are you? / I am over here').",
        "pitch_hz": (2600, 4200),
        "duration_s": (0.18, 0.45),
        "bandwidth_hz": (1400, 3200),
        "burst_hz": 5.5,
        "fm_hz": 24.0,
        "keywords": ["distance", "long", "contact", "loud", "call"],
    },
    {
        "species": "Zebra Finch",
        "scientific": "Taeniopygia guttata",
        "id": "zf_tet",
        "name": "Tet Call (Te)",
        "category": "Songbird — Short-Distance Contact",
        "meaning": "Soft, repetitive social chatter while foraging or moving together ('I'm nearby / checking in').",
        "pitch_hz": (1800, 3100),
        "duration_s": (0.04, 0.14),
        "bandwidth_hz": (600, 1800),
        "burst_hz": 8.0,
        "fm_hz": 30.0,
        "keywords": ["tet", "short", "contact", "group"],
    },
    {
        "species": "Zebra Finch",
        "scientific": "Taeniopygia guttata",
        "id": "zf_song",
        "name": "Directed / Undirected Song (Sg)",
        "category": "Songbird — Courtship / Identity",
        "meaning": "Learned motif broadcast for mate attraction, courtship, and individual identity ('This is me; courting / singing').",
        "pitch_hz": (2300, 4500),
        "duration_s": (0.50, 2.50),
        "bandwidth_hz": (1800, 4200),
        "burst_hz": 6.5,
        "fm_hz": 28.0,
        "keywords": ["song", "motif", "courtship"],
    },
    # Black-capped Chickadee (Poecile atricapillus)
    {
        "species": "Black-capped Chickadee",
        "scientific": "Poecile atricapillus",
        "id": "chickadee_alarm",
        "name": "Chick-a-dee Mobbing Call",
        "category": "Songbird — Graded Threat / Alarm",
        "meaning": "Combinatorial alarm call where 'dee' note counts encode predator size and urgency ('Danger nearby — group up and watch').",
        "pitch_hz": (2400, 3800),
        "duration_s": (0.25, 1.20),
        "bandwidth_hz": (1500, 3600),
        "burst_hz": 7.0,
        "fm_hz": 18.0,
        "keywords": ["chickadee", "alarm", "mobbing"],
    },
    {
        "species": "Black-capped Chickadee",
        "scientific": "Poecile atricapillus",
        "id": "chickadee_fee_bee",
        "name": "Fee-Bee Territory Song",
        "category": "Songbird — Territory & Mate ID",
        "meaning": "Clear descending whistle announcing territory ownership and individual status ('This territory is mine').",
        "pitch_hz": (2900, 3700),
        "duration_s": (0.45, 1.10),
        "bandwidth_hz": (400, 1200),
        "burst_hz": 2.0,
        "fm_hz": 6.0,
        "keywords": ["fee-bee", "territory"],
    },
    # Northern Cardinal (Cardinalis cardinalis)
    {
        "species": "Northern Cardinal",
        "scientific": "Cardinalis cardinalis",
        "id": "cardinal_chip",
        "name": "Metallic Chip Call",
        "category": "Songbird — Proximity / Alert",
        "meaning": "Sharp, brisk 'chip' used to track a mate in dense brush or flag mild disturbance ('Stay with me / watch out').",
        "pitch_hz": (2500, 4100),
        "duration_s": (0.06, 0.25),
        "bandwidth_hz": (900, 2100),
        "burst_hz": 5.0,
        "fm_hz": 14.0,
        "keywords": ["chip", "cardinal"],
    },
    # Bottlenose Dolphin (Tursiops truncatus)
    {
        "species": "Bottlenose Dolphin",
        "scientific": "Tursiops truncatus",
        "id": "dolphin_signature",
        "name": "Signature Whistle",
        "category": "Marine Mammal — Individual Name / Contact",
        "meaning": "Individually learned frequency-modulated contour acting like a personal name ('I am here; calling my pod').",
        "pitch_hz": (4000, 16000),
        "duration_s": (0.30, 1.50),
        "bandwidth_hz": (2500, 9000),
        "burst_hz": 3.5,
        "fm_hz": 12.0,
        "keywords": ["whistle", "dolphin", "signature"],
    },
    # Gunnison's Prairie Dog (Cynomys gunnisoni)
    {
        "species": "Gunnison's Prairie Dog",
        "scientific": "Cynomys gunnisoni",
        "id": "prairiedog_alarm",
        "name": "Descriptor Alarm Bark",
        "category": "Rodent — Referential Alarm",
        "meaning": "Encodes physical attributes of an approaching threat—species, size, color, and speed ('Coyote/human/hawk moving this way').",
        "pitch_hz": (900, 2400),
        "duration_s": (0.10, 0.55),
        "bandwidth_hz": (700, 2200),
        "burst_hz": 6.0,
        "fm_hz": 10.0,
        "keywords": ["bark", "prairie dog", "alarm"],
    },
    # Domestic Cat (Felis catus)
    {
        "species": "Domestic Cat",
        "scientific": "Felis catus",
        "id": "cat_meow",
        "name": "Soliciting Meow",
        "category": "Carnivore — Human-Directed Request",
        "meaning": "Flexible vocalization shaped for human ears—requesting food, door access, attention, or greeting ('Feed me / let me in / hello').",
        "pitch_hz": (550, 1600),
        "duration_s": (0.25, 1.10),
        "bandwidth_hz": (450, 1600),
        "burst_hz": 2.5,
        "fm_hz": 5.0,
        "keywords": ["meow", "cat", "request"],
    },
]

def check_and_install_dependencies():
    missing = []
    for pkg in REQUIRED_PACKAGES:
        try:
            __import__(pkg)
        except ImportError:
            missing.append(pkg)

    if not missing:
        return True

    root = tk.Tk()
    root.withdraw()
    install = messagebox.askyesno(
        "Missing Dependencies",
        f"The following required Python packages are not installed:\n"
        f"{', '.join(missing)}\n\n"
        f"Would you like to install them automatically now?",
    )
    if not install:
        root.destroy()
        return False

    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", *missing])
        messagebox.showinfo(
            "Installation Complete",
            "All required packages were installed successfully!\nThe app will now open.",
        )
        root.destroy()
        return True
    except Exception as exc:
        messagebox.showerror(
            "Installation Failed",
            f"Could not install packages automatically:\n{exc}\n\n"
            f"Try running this in Command Prompt:\n"
            f"pip install {' '.join(missing)}",
        )
        root.destroy()
        return False


def extract_prosody(y, sr, frame_ms=15.0):
    import numpy as np
    import librosa

    hop_length = max(1, int(sr * frame_ms / 1000.0))
    frame_length = hop_length * 4

    f0 = librosa.yin(
        y,
        fmin=65.0,
        fmax=500.0,
        sr=sr,
        frame_length=frame_length,
        hop_length=hop_length,
    )
    rms = librosa.feature.rms(
        y=y, frame_length=frame_length, hop_length=hop_length, center=True
    )[0]

    voiced = (rms > np.percentile(rms, 35)) & np.isfinite(f0) & (f0 > 65) & (f0 < 480)
    return f0, rms, voiced, hop_length


def quantize_hz_to_scale(hz, scale_semitones=(0, 2, 4, 7, 9, 12)):
    import numpy as np

    midi = 69.0 + 12.0 * np.log2(hz / 440.0)
    octave = np.floor(midi / 12.0)
    within = midi - 12.0 * octave
    nearest = min(scale_semitones, key=lambda s: abs(within - s))
    snapped_midi = octave * 12.0 + nearest
    return 440.0 * (2.0 ** ((snapped_midi - 69.0) / 12.0))


def synthesize_birdsong(
    y,
    sr,
    octave_shift=3.0,
    quantize_scale=True,
    glide_smoothing=0.25,
    chirp_vibrato=0.03,
):
    import numpy as np
    import librosa
    from scipy.signal import butter, sosfiltfilt

    f0, rms, voiced, hop_length = extract_prosody(y, sr)
    n_frames = len(f0)

    target_hz = np.zeros(n_frames, dtype=np.float64)
    for i in range(n_frames):
        if not voiced[i]:
            continue
        hz = f0[i] * (2.0 ** octave_shift)
        if quantize_scale:
            hz = quantize_hz_to_scale(hz)
        target_hz[i] = np.clip(hz, 900.0, 5200.0)

    idx = np.arange(n_frames)
    valid = target_hz > 0
    if not np.any(valid):
        return np.zeros_like(y)

    interp_hz = np.interp(idx, idx[valid], target_hz[valid])

    alpha = np.clip(glide_smoothing, 0.02, 0.9)
    smooth_hz = np.empty_like(interp_hz)
    smooth_hz[0] = interp_hz[0]
    for i in range(1, n_frames):
        smooth_hz[i] = alpha * interp_hz[i] + (1.0 - alpha) * smooth_hz[i - 1]

    env_frames = np.where(voiced, rms, 0.0)
    peak = np.max(env_frames)
    env_frames = env_frames / peak if peak > 0 else env_frames

    n_samples = len(y)
    frame_times = librosa.frames_to_time(np.arange(n_frames), sr=sr, hop_length=hop_length)
    sample_times = np.arange(n_samples) / float(sr)

    hz_samples = np.interp(sample_times, frame_times, smooth_hz)
    env_samples = np.interp(sample_times, frame_times, env_frames)

    smooth_win = max(1, int(0.012 * sr))
    kernel = np.hanning(smooth_win)
    kernel /= np.sum(kernel)
    env_samples = np.convolve(env_samples, kernel, mode="same")

    t = sample_times
    fm = 1.0 + chirp_vibrato * np.sin(2.0 * np.pi * 28.0 * t)
    phase = 2.0 * np.pi * np.cumsum(hz_samples * fm) / sr

    fundamental = np.sin(phase)
    overtone = 0.25 * np.sin(2.0 * phase + 0.4 * np.sin(2.0 * np.pi * 9.0 * t))
    out = (fundamental + overtone) * env_samples

    sos = butter(4, [700.0, 6500.0], btype="bandpass", fs=sr, output="sos")
    out = sosfiltfilt(sos, out)

    max_val = np.max(np.abs(out))
    if max_val > 0:
        out = 0.9 * out / max_val
    return out.astype(np.float32)


def analyze_audio_features(y, sr):
    """Extract basic bioacoustic descriptors for matching."""
    import numpy as np
    import librosa

    if y is None or len(y) == 0:
        return {"duration": 0.0, "centroid": 0.0, "bandwidth": 0.0, "active_dur": 0.0}

    duration = len(y) / float(sr)
    cent = librosa.feature.spectral_centroid(y=y, sr=sr)[0]
    bw = librosa.feature.spectral_bandwidth(y=y, sr=sr)[0]
    rms = librosa.feature.rms(y=y)[0]
    mask = rms > np.percentile(rms, 40)
    if np.any(mask):
        mean_cent = float(np.median(cent[mask]))
        mean_bw = float(np.median(bw[mask]))
        active_dur = float(np.sum(mask) / max(1, len(mask)) * duration)
    else:
        mean_cent = float(np.median(cent))
        mean_bw = float(np.median(bw))
        active_dur = duration

    return {
        "duration": duration,
        "active_dur": active_dur,
        "centroid": mean_cent,
        "bandwidth": mean_bw,
    }



# Unmapped / non-translated vocalizations (acoustic match only, no known meaning/translation)
UNMAPPED_ANIMAL_REPERTOIRE = [
    {
        "species": "European Starling",
        "scientific": "Sturnus vulgaris",
        "id": "starling_mimic",
        "name": "Complex Mimicry / Whistle Cluster",
        "category": "Songbird — Unmapped / Acoustic Match Only",
        "meaning": None,
        "pitch_hz": (1600, 4800),
        "duration_s": (0.20, 1.80),
        "bandwidth_hz": (1400, 4000),
        "burst_hz": 7.5,
        "fm_hz": 26.0,
        "keywords": ["starling", "mimic", "whistle"],
    },
    {
        "species": "Humpback Whale",
        "scientific": "Megaptera novaeangliae",
        "id": "whale_unit",
        "name": "Song Unit / Moan",
        "category": "Cetacean — Unmapped / Acoustic Match Only",
        "meaning": None,
        "pitch_hz": (250, 1400),
        "duration_s": (0.60, 2.50),
        "bandwidth_hz": (200, 950),
        "burst_hz": 1.2,
        "fm_hz": 3.5,
        "keywords": ["whale", "moan", "unit"],
    },
    {
        "species": "Common Frog",
        "scientific": "Rana temporaria",
        "id": "frog_croak",
        "name": "Low Pulsed Croak",
        "category": "Amphibian — Unmapped / Acoustic Match Only",
        "meaning": None,
        "pitch_hz": (350, 1200),
        "duration_s": (0.08, 0.45),
        "bandwidth_hz": (300, 1100),
        "burst_hz": 14.0,
        "fm_hz": 8.0,
        "keywords": ["frog", "croak"],
    },
    {
        "species": "Cicada",
        "scientific": "Cicadidae",
        "id": "cicada_buzz",
        "name": "High-Frequency Harmonic Buzz",
        "category": "Insect — Unmapped / Acoustic Match Only",
        "meaning": None,
        "pitch_hz": (4200, 9500),
        "duration_s": (0.30, 2.20),
        "bandwidth_hz": (1800, 5000),
        "burst_hz": 22.0,
        "fm_hz": 45.0,
        "keywords": ["cicada", "buzz"],
    },
    {
        "species": "Barn Owl",
        "scientific": "Tyto alba",
        "id": "owl_screech",
        "name": "Spectral Screech",
        "category": "Raptor — Unmapped / Acoustic Match Only",
        "meaning": None,
        "pitch_hz": (2200, 6200),
        "duration_s": (0.35, 1.40),
        "bandwidth_hz": (1600, 3800),
        "burst_hz": 3.0,
        "fm_hz": 15.0,
        "keywords": ["owl", "screech"],
    },
]


def _score_repertoire(features, repertoire):
    cent = features["centroid"]
    bw = features["bandwidth"]
    dur = features["active_dur"]

    best = None
    best_score = -1.0
    for entry in repertoire:
        p_lo, p_hi = entry["pitch_hz"]
        p_mid = 0.5 * (p_lo + p_hi)
        p_span = max(400.0, p_hi - p_lo)
        pitch_score = max(0.0, 1.0 - abs(cent - p_mid) / (p_span * 1.6))

        b_lo, b_hi = entry["bandwidth_hz"]
        b_mid = 0.5 * (b_lo + b_hi)
        b_span = max(400.0, b_hi - b_lo)
        bw_score = max(0.0, 1.0 - abs(bw - b_mid) / (b_span * 1.8))

        d_lo, d_hi = entry["duration_s"]
        d_mid = 0.5 * (d_lo + d_hi)
        d_span = max(0.15, d_hi - d_lo)
        dur_score = max(0.0, 1.0 - abs(dur - d_mid) / (d_span * 3.0))

        score = 0.50 * pitch_score + 0.30 * bw_score + 0.20 * dur_score
        if score > best_score:
            best_score = score
            best = entry

    confidence = int(round(max(15, min(98, best_score * 100))))
    return best, confidence


def match_unmapped_animal_call_type(features):
    """Score the altered audio against unmapped / non-translated animal vocalizations."""
    return _score_repertoire(features, UNMAPPED_ANIMAL_REPERTOIRE)


def match_animal_call_type(features):
    """Score the altered audio against the multi-species bioacoustic repertoire."""
    cent = features["centroid"]
    bw = features["bandwidth"]
    dur = features["active_dur"]

    best = None
    best_score = -1.0
    for entry in ANIMAL_REPERTOIRE:
        p_lo, p_hi = entry["pitch_hz"]
        p_mid = 0.5 * (p_lo + p_hi)
        p_span = max(400.0, p_hi - p_lo)
        pitch_score = max(0.0, 1.0 - abs(cent - p_mid) / (p_span * 1.6))

        b_lo, b_hi = entry["bandwidth_hz"]
        b_mid = 0.5 * (b_lo + b_hi)
        b_span = max(400.0, b_hi - b_lo)
        bw_score = max(0.0, 1.0 - abs(bw - b_mid) / (b_span * 1.8))

        d_lo, d_hi = entry["duration_s"]
        d_mid = 0.5 * (d_lo + d_hi)
        d_span = max(0.15, d_hi - d_lo)
        dur_score = max(0.0, 1.0 - abs(dur - d_mid) / (d_span * 3.0))

        score = 0.50 * pitch_score + 0.30 * bw_score + 0.20 * dur_score
        if score > best_score:
            best_score = score
            best = entry

    confidence = int(round(max(15, min(98, best_score * 100))))
    return best, confidence


def fetch_xeno_canto_zebra_finch(call_entry, max_results=6):
    """
    Query the public xeno-canto API for Taeniopygia guttata (Zebra Finch) recordings.
    Falls back gracefully if offline or if an API key is required by the endpoint.
    """
    query = urllib.parse.quote('sp:"Taeniopygia guttata"')
    url = f"https://xeno-canto.org/api/2/recordings?query={query}"
    req = urllib.request.Request(url, headers={"User-Agent": "SpeechToBirdsong/3.0"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        recordings = data.get("recordings", [])
        if not recordings:
            return None, "No recordings returned from xeno-canto."

        # Score metadata for call type match & quality (A > B > C)
        quality_rank = {"A": 5, "B": 4, "C": 3, "D": 2, "E": 1}
        kws = call_entry.get("keywords", [])

        scored = []
        for rec in recordings:
            text = f"{rec.get('type', '')} {rec.get('rmk', '')}".lower()
            kw_hits = sum(1 for k in kws if k in text)
            q_score = quality_rank.get(rec.get("q", ""), 0)
            scored.append((kw_hits * 10 + q_score, rec))

        scored.sort(key=lambda x: x[0], reverse=True)
        top = scored[0][1]

        file_url = top.get("file", "")
        if file_url.startswith("//"):
            file_url = "https:" + file_url

        info = {
            "id": f"XC{top.get('id', '')}",
            "species": f"{top.get('en', 'Zebra Finch')} ({top.get('gen', 'Taeniopygia')} {top.get('sp', 'guttata')})",
            "type": top.get("type", "call"),
            "quality": top.get("q", "?"),
            "country": top.get("cnt", "Unknown"),
            "recordist": top.get("rec", "Unknown"),
            "length": top.get("length", ""),
            "url": f"https://xeno-canto.org/{top.get('id', '')}",
            "file_url": file_url,
        }
        return info, None
    except Exception as exc:
        return None, str(exc)


class BirdsongGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Speech to Birdsong — Mapped + Unmapped Animal Matcher (v11)")
        self.geometry("1120x780")
        self.minsize(980, 680)

        self.input_path = tk.StringVar()
        self.output_path = tk.StringVar()
        self.octave_shift = tk.DoubleVar(value=3.0)
        self.glide_smoothing = tk.DoubleVar(value=0.25)
        self.chirp_vibrato = tk.DoubleVar(value=0.03)
        self.quantize_scale = tk.BooleanVar(value=True)
        self.orig_volume = tk.DoubleVar(value=1.0)
        self.bird_volume = tk.DoubleVar(value=1.0)
        self.match_volume = tk.DoubleVar(value=1.0)
        self.status_text = tk.StringVar(
            value="Record from your mic or select an audio file to begin."
        )

        # Audio state
        self.sr = 22050
        self.is_recording = False
        self.rec_chunks = []
        self.rec_stream = None
        self.rec_temp_file = os.path.join(tempfile.gettempdir(), "speech_to_birdsong_rec.wav")
        self.orig_audio = None
        self.orig_sr = self.sr
        self.bird_audio = None
        self.bird_sr = self.sr
        self.matched_audio = None
        self.matched_sr = self.sr
        self.matched_info = None
        self.matched_temp_file = os.path.join(tempfile.gettempdir(), "matched_zebra_finch.mp3")
        self.unmapped_audio = None
        self.unmapped_sr = self.sr
        self.unmapped_volume = tk.DoubleVar(value=1.0)
        self._play_proc = None
        self._out_stream = None
        self._play_lock = threading.Lock()
        self._play_buf = None
        self._play_pos = 0
        self._play_sr = self.sr
        self._play_track = None  # 'orig' | 'bird' | 'match' | None
        self._current_gain = 1.0
        self._target_gain = 1.0

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        import matplotlib
        matplotlib.use("TkAgg")
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

        # Header
        header = ttk.Frame(self, padding=(14, 10, 14, 4))
        header.pack(fill="x")
        ttk.Label(
            header, text="Speech to Birdsong", font=("Segoe UI", 16, "bold")
        ).pack(side="left")
        ttk.Label(
            header,
            text="  |  Side-by-Side Original vs. Altered Audio & Zebra Finch Call Matcher",
            font=("Segoe UI", 10),
        ).pack(side="left", pady=(4, 0))

        # Top controls container
        top_frame = ttk.Frame(self, padding=(14, 2, 14, 6))
        top_frame.pack(fill="x")

        # Left column: Mic + Files
        left_ctrl = ttk.Frame(top_frame)
        left_ctrl.pack(side="left", fill="x", expand=True, padx=(0, 8))

        rec_frame = ttk.LabelFrame(left_ctrl, text="1. Record or Choose Speech Audio", padding=8)
        rec_frame.pack(fill="x", pady=(0, 6))

        btn_row = ttk.Frame(rec_frame)
        btn_row.pack(fill="x", pady=(0, 4))
        self.rec_btn = ttk.Button(
            btn_row, text="Start Recording", command=self._toggle_recording, width=16
        )
        self.rec_btn.pack(side="left", padx=(0, 6))
        # Original playback button is now placed directly under Column 1 in the comparison panel.
        self.rec_status = ttk.Label(btn_row, text="Not recording", font=("Segoe UI", 9))
        self.rec_status.pack(side="left", padx=4)

        file_row = ttk.Frame(rec_frame)
        file_row.pack(fill="x", pady=2)
        ttk.Label(file_row, text="Input:").pack(side="left")
        ttk.Entry(file_row, textvariable=self.input_path).pack(
            side="left", fill="x", expand=True, padx=6
        )
        ttk.Button(file_row, text="Browse...", command=self._browse_input).pack(side="left")

        out_row = ttk.Frame(rec_frame)
        out_row.pack(fill="x", pady=2)
        ttk.Label(out_row, text="Output:").pack(side="left")
        ttk.Entry(out_row, textvariable=self.output_path).pack(
            side="left", fill="x", expand=True, padx=6
        )
        ttk.Button(out_row, text="Save As...", command=self._browse_output).pack(side="left")

        # Right column: Birdsong settings
        settings = ttk.LabelFrame(top_frame, text="2. Birdsong Synthesis Settings", padding=8)
        settings.pack(side="left", fill="y", padx=(8, 0))

        self._add_slider(settings, "Octave Shift", self.octave_shift, 1.0, 5.0, 0)
        self._add_slider(settings, "Glide Smoothing", self.glide_smoothing, 0.05, 0.8, 1)
        self._add_slider(settings, "Chirp Vibrato", self.chirp_vibrato, 0.0, 0.1, 2)
        ttk.Checkbutton(
            settings,
            text="Snap notes to pentatonic scale",
            variable=self.quantize_scale,
        ).grid(row=3, column=0, columnspan=3, sticky="w", pady=(4, 0))

        # Action bar
        actions = ttk.Frame(self, padding=(14, 2, 14, 4))
        actions.pack(fill="x")

        self.convert_btn = ttk.Button(
            actions,
            text="Convert & Match Zebra Finch",
            command=self._start_conversion,
        )
        self.convert_btn.pack(side="left", padx=(0, 8))

        self.stop_btn = ttk.Button(actions, text="Stop Audio", command=self._stop_audio)
        self.stop_btn.pack(side="left", padx=(0, 8))

        self.open_btn = ttk.Button(
            actions, text="Open Folder", command=self._open_folder, state="disabled"
        )
        self.open_btn.pack(side="left")

        self.progress = ttk.Progressbar(actions, mode="indeterminate", length=180)
        self.progress.pack(side="right")

        # Side-by-side visual comparison (Matplotlib)
        viz_frame = ttk.LabelFrame(
            self,
            text="Side-by-Side Comparison: Original Human | Altered Birdsong | Closest Animal Match",
            padding=6,
        )
        viz_frame.pack(fill="both", expand=True, padx=14, pady=6)

        self.fig = Figure(figsize=(12.2, 4.1), dpi=96, facecolor="#f8f9fa")
        self.ax_orig_wave = self.fig.add_subplot(2, 3, 1)
        self.ax_bird_wave = self.fig.add_subplot(2, 3, 2)
        self.ax_match_wave = self.fig.add_subplot(2, 3, 3)
        self.ax_orig_spec = self.fig.add_subplot(2, 3, 4)
        self.ax_bird_spec = self.fig.add_subplot(2, 3, 5)
        self.ax_match_spec = self.fig.add_subplot(2, 3, 6)

        self._init_plots()
        self.fig.tight_layout(pad=1.6)

        self.canvas = FigureCanvasTkAgg(self.fig, master=viz_frame)
        self.canvas.draw()
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

        # Playback controls directly under each audio column
        col_playback = ttk.Frame(viz_frame, padding=(2, 6, 2, 2))
        col_playback.pack(fill="x")
        col_playback.columnconfigure(0, weight=1, uniform="audio_cols")
        col_playback.columnconfigure(1, weight=1, uniform="audio_cols")
        col_playback.columnconfigure(2, weight=1, uniform="audio_cols")

        col1_bar = ttk.Frame(col_playback)
        col1_bar.grid(row=0, column=0, sticky="ew", padx=4)
        self.play_orig_btn = ttk.Button(
            col1_bar, text="▶ Play Original Human Audio", command=self._play_original, state="disabled"
        )
        self.play_orig_btn.pack(side="left")
        ttk.Label(col1_bar, text="Column 1", font=("Segoe UI", 8), foreground="#555555").pack(side="right")
        self._add_volume_slider(col_playback, 0, self.orig_volume, "orig")

        col2_bar = ttk.Frame(col_playback)
        col2_bar.grid(row=0, column=1, sticky="ew", padx=4)
        self.play_btn = ttk.Button(
            col2_bar, text="▶ Play Altered Birdsong", command=self._play_output, state="disabled"
        )
        self.play_btn.pack(side="left")
        ttk.Label(col2_bar, text="Column 2", font=("Segoe UI", 8), foreground="#555555").pack(side="right")
        self._add_volume_slider(col_playback, 1, self.bird_volume, "bird")

        col3_bar = ttk.Frame(col_playback)
        col3_bar.grid(row=0, column=2, sticky="ew", padx=4)
        self.play_match_btn = ttk.Button(
            col3_bar, text="▶ Play Matched Animal", command=self._play_matched, state="disabled"
        )
        self.play_match_btn.pack(side="left")
        ttk.Label(col3_bar, text="Column 3", font=("Segoe UI", 8), foreground="#555555").pack(side="right")
        self._add_volume_slider(col_playback, 2, self.match_volume, "match")

        # Zebra Finch match & translation panel
        match_frame = ttk.LabelFrame(
            self,
            text="Closest Birdsong / Animal Match & Translated Meaning",
            padding=8,
        )
        match_frame.pack(fill="x", padx=14, pady=(0, 6))

        self.match_title = ttk.Label(
            match_frame,
            text="No match yet — record or load speech, then click 'Convert & Match Zebra Finch'.",
            font=("Segoe UI", 10, "bold"),
        )
        self.match_title.pack(anchor="w")

        self.match_translation = ttk.Label(
            match_frame,
            text="",
            font=("Segoe UI", 9),
            wraplength=1040,
            justify="left",
        )
        self.match_translation.pack(anchor="w", pady=(3, 0))

        self.match_source = ttk.Label(
            match_frame,
            text="",
            font=("Segoe UI", 8),
            foreground="#444444",
            wraplength=1040,
            justify="left",
        )
        self.match_source.pack(anchor="w", pady=(3, 0))

        # Unmapped / non-translated closest animal audio section
        unmapped_frame = ttk.LabelFrame(
            self,
            text="Closest Unmapped / Non-Translated Animal Audio (Acoustic Match Only)",
            padding=8,
        )
        unmapped_frame.pack(fill="x", padx=14, pady=(0, 6))

        unmapped_top = ttk.Frame(unmapped_frame)
        unmapped_top.pack(fill="x")

        self.unmapped_title = ttk.Label(
            unmapped_top,
            text="No unmapped match yet — convert audio to find the closest untranslated vocalization.",
            font=("Segoe UI", 10, "bold"),
        )
        self.unmapped_title.pack(side="left", anchor="w")

        unmapped_ctrl = ttk.Frame(unmapped_top)
        unmapped_ctrl.pack(side="right")

        self.play_unmapped_btn = ttk.Button(
            unmapped_ctrl,
            text="▶ Play Unmapped Animal",
            command=self._play_unmapped,
            state="disabled",
        )
        self.play_unmapped_btn.pack(side="left", padx=(0, 8))

        ttk.Label(unmapped_ctrl, text="Vol:", font=("Segoe UI", 8)).pack(side="left")
        self.unmapped_pct_lbl = ttk.Label(unmapped_ctrl, text="100%", width=4, font=("Segoe UI", 8))
        unmapped_slider = ttk.Scale(
            unmapped_ctrl,
            from_=0.0,
            to=2.0,
            variable=self.unmapped_volume,
            orient="horizontal",
            length=130,
            command=lambda val: self._on_volume_change("unmapped", self.unmapped_volume, self.unmapped_pct_lbl, val),
        )
        unmapped_slider.pack(side="left", padx=4)
        self.unmapped_pct_lbl.pack(side="left")
        self._bind_smooth_scale(
            unmapped_slider,
            self.unmapped_volume,
            0.0,
            2.0,
            on_change=lambda val: self._on_volume_change("unmapped", self.unmapped_volume, self.unmapped_pct_lbl, val),
        )
        self.unmapped_volume.trace_add(
            "write",
            lambda *_: self._on_volume_change("unmapped", self.unmapped_volume, self.unmapped_pct_lbl),
        )

        self.unmapped_detail = ttk.Label(
            unmapped_frame,
            text="",
            font=("Segoe UI", 9),
            foreground="#444444",
            wraplength=1040,
            justify="left",
        )
        self.unmapped_detail.pack(anchor="w", pady=(3, 0))

        # Status bar
        status_bar = ttk.Label(
            self, textvariable=self.status_text, font=("Segoe UI", 9), relief="sunken", anchor="w", padding=(8, 3)
        )
        status_bar.pack(fill="x", side="bottom")

    def _init_plots(self):
        self.ax_orig_wave.set_title("1. Original Human — Waveform", fontsize=9.5, fontweight="bold")
        self.ax_orig_wave.set_ylabel("Amplitude")
        self.ax_orig_wave.grid(True, alpha=0.25)

        self.ax_bird_wave.set_title("2. Altered Birdsong — Waveform", fontsize=9.5, fontweight="bold")
        self.ax_bird_wave.grid(True, alpha=0.25)

        self.ax_match_wave.set_title("3. Closest Animal Match — Waveform", fontsize=9.5, fontweight="bold")
        self.ax_match_wave.grid(True, alpha=0.25)

        self.ax_orig_spec.set_title("1. Original Human — Spectrogram", fontsize=9)
        self.ax_orig_spec.set_xlabel("Time (s)")
        self.ax_orig_spec.set_ylabel("Freq (Hz)")

        self.ax_bird_spec.set_title("2. Altered Birdsong — Spectrogram", fontsize=9)
        self.ax_bird_spec.set_xlabel("Time (s)")

        self.ax_match_spec.set_title("3. Closest Animal Match — Spectrogram", fontsize=9)
        self.ax_match_spec.set_xlabel("Time (s)")

    def _draw_track(self, ax_wave, ax_spec, y, sr, wave_color, cmap):
        import numpy as np
        import librosa
        import librosa.display

        if y is None or len(y) == 0:
            ax_wave.text(0.5, 0.5, "No audio", ha="center", va="center", transform=ax_wave.transAxes, color="#666666")
            ax_spec.text(0.5, 0.5, "No spectrogram", ha="center", va="center", transform=ax_spec.transAxes, color="#666666")
            return

        dur = max(1e-3, len(y) / float(sr))
        t = np.linspace(0, dur, num=len(y))
        ax_wave.plot(t, y, color=wave_color, linewidth=0.6)
        ax_wave.set_xlim(0, t[-1])

        n_fft = min(1024, max(256, 1 << (len(y) - 1).bit_length()))
        hop = max(64, n_fft // 4)
        S = np.abs(librosa.stft(y, n_fft=n_fft, hop_length=hop))
        S_db = librosa.amplitude_to_db(S, ref=np.max)
        librosa.display.specshow(
            S_db, sr=sr, hop_length=hop, x_axis="time", y_axis="hz",
            ax=ax_spec, cmap=cmap
        )
        ax_spec.set_ylim(0, min(8000, sr // 2))

    def _update_plots(
        self,
        orig_y=None,
        orig_sr=22050,
        bird_y=None,
        bird_sr=22050,
        matched_y=None,
        matched_sr=22050,
    ):
        for ax in (
            self.ax_orig_wave, self.ax_bird_wave, self.ax_match_wave,
            self.ax_orig_spec, self.ax_bird_spec, self.ax_match_spec,
        ):
            ax.clear()

        self._init_plots()
        self._draw_track(self.ax_orig_wave, self.ax_orig_spec, orig_y, orig_sr, "#2563eb", "magma")
        self._draw_track(self.ax_bird_wave, self.ax_bird_spec, bird_y, bird_sr, "#059669", "viridis")
        self._draw_track(self.ax_match_wave, self.ax_match_spec, matched_y, matched_sr, "#d97706", "cividis")

        self.fig.tight_layout(pad=1.4)
        self.canvas.draw()

    def _bind_smooth_scale(self, scale: ttk.Scale, var: tk.DoubleVar, frm: float, to: float, on_change=None):
        def _set_from_event(event):
            w = event.widget
            width = max(1, w.winfo_width())
            frac = max(0.0, min(1.0, event.x / float(width)))
            val = frm + frac * (to - frm)
            var.set(val)
            if on_change is not None:
                on_change(val)

        scale.bind("<Button-1>", _set_from_event, add="+")
        scale.bind("<B1-Motion>", _set_from_event, add="+")

    def _add_slider(self, parent, label, var, frm, to, row):
        ttk.Label(parent, text=f"{label}:", width=15).grid(row=row, column=0, sticky="w", pady=2)
        val_lbl = ttk.Label(parent, text=f"{var.get():.2f}", width=5)

        def update_lbl(raw_val=None):
            if raw_val is not None:
                try:
                    var.set(float(raw_val))
                except Exception:
                    pass
            val_lbl.config(text=f"{float(var.get()):.2f}")

        scale = ttk.Scale(
            parent,
            from_=frm,
            to=to,
            variable=var,
            orient="horizontal",
            length=180,
            command=update_lbl,
        )
        scale.grid(row=row, column=1, padx=6, pady=2)
        val_lbl.grid(row=row, column=2, sticky="e")

        self._bind_smooth_scale(scale, var, frm, to, on_change=update_lbl)
        var.trace_add("write", lambda *_: update_lbl())

    def _volume_to_gain(self, vol: float) -> float:
        v = max(0.0, min(2.0, float(vol)))
        if v <= 0.0:
            return 0.0
        # Perceptual curve so dragging feels gradual across 0%–200%
        return (v ** 1.6) * 0.9

    def _on_volume_change(self, track: str, var: tk.DoubleVar, pct_lbl: ttk.Label, raw_val=None):
        if raw_val is not None:
            try:
                var.set(float(raw_val))
            except Exception:
                pass
        val = max(0.0, min(2.0, float(var.get())))
        pct_lbl.config(text=f"{int(round(val * 100))}%")
        with self._play_lock:
            if self._play_track == track:
                self._target_gain = self._volume_to_gain(val)

    def _add_volume_slider(self, parent, col, var, track):
        vol_row = ttk.Frame(parent)
        vol_row.grid(row=1, column=col, sticky="ew", padx=4, pady=(4, 0))
        ttk.Label(vol_row, text="Vol:", font=("Segoe UI", 8)).pack(side="left")
        pct_lbl = ttk.Label(vol_row, text=f"{int(round(var.get() * 100))}%", width=4, font=("Segoe UI", 8))
        def _vol_cb(val, t=track, v=var, lbl=pct_lbl):
            self._on_volume_change(t, v, lbl, val)

        slider = ttk.Scale(
            vol_row,
            from_=0.0,
            to=2.0,
            variable=var,
            orient="horizontal",
            command=_vol_cb,
        )
        slider.pack(side="left", fill="x", expand=True, padx=6)
        pct_lbl.pack(side="right")
        self._bind_smooth_scale(slider, var, 0.0, 2.0, on_change=_vol_cb)

        var.trace_add("write", lambda *_, t=track, v=var, lbl=pct_lbl: self._on_volume_change(t, v, lbl))

    def _toggle_recording(self):
        if not self.is_recording:
            self._start_recording()
        else:
            self._stop_recording()

    def _start_recording(self):
        import sounddevice as sd

        self._stop_audio()
        self.rec_chunks = []
        try:
            def callback(indata, frames, time_info, status):
                if self.is_recording:
                    self.rec_chunks.append(indata.copy())

            self.is_recording = True
            self.rec_stream = sd.InputStream(
                samplerate=self.sr, channels=1, dtype="float32", callback=callback
            )
            self.rec_stream.start()
            self.rec_btn.config(text="Stop Recording")
            self.rec_status.config(text="Recording... speak into your mic.")
            self.convert_btn.config(state="disabled")
            self.status_text.set("Recording in progress...")
        except Exception as exc:
            self.is_recording = False
            self.rec_btn.config(text="Start Recording")
            self.rec_status.config(text="Mic error.")
            messagebox.showerror("Microphone Error", f"Could not start recording:\n{exc}")

    def _stop_recording(self):
        import numpy as np
        import soundfile as sf

        self.is_recording = False
        if self.rec_stream is not None:
            try:
                self.rec_stream.stop()
                self.rec_stream.close()
            except Exception:
                pass
            self.rec_stream = None

        self.rec_btn.config(text="Start Recording")
        self.convert_btn.config(state="normal")

        if not self.rec_chunks:
            self.rec_status.config(text="No audio captured.")
            self.status_text.set("No audio recorded.")
            return

        audio = np.concatenate(self.rec_chunks, axis=0).flatten()
        sf.write(self.rec_temp_file, audio, self.sr)
        duration = len(audio) / float(self.sr)

        self.orig_audio = audio
        self.orig_sr = self.sr
        self.input_path.set(self.rec_temp_file)
        if not self.output_path.get().strip():
            default_out = os.path.join(os.path.expanduser("~"), "Desktop", "recorded_birdsong.wav")
            if not os.path.isdir(os.path.dirname(default_out)):
                default_out = os.path.join(tempfile.gettempdir(), "recorded_birdsong.wav")
            self.output_path.set(default_out)

        self.play_orig_btn.config(state="normal")
        self.rec_status.config(text=f"Recorded {duration:.1f}s")
        self.status_text.set(f"Recorded {duration:.1f}s. Click 'Convert & Match Zebra Finch' to analyze.")
        self._update_plots(
            orig_y=audio, orig_sr=self.sr,
            bird_y=self.bird_audio, bird_sr=self.bird_sr,
            matched_y=self.matched_audio, matched_sr=self.matched_sr,
        )

    def _browse_input(self):
        path = filedialog.askopenfilename(
            title="Select Speech Audio",
            filetypes=[
                ("Audio Files", "*.wav *.mp3 *.flac *.ogg *.m4a"),
                ("All Files", "*.*"),
            ],
        )
        if path:
            self.input_path.set(path)
            base, _ = os.path.splitext(path)
            self.output_path.set(f"{base}_birdsong.wav")
            self.play_orig_btn.config(state="normal")
            self.status_text.set("Loaded input file. Click 'Convert & Match Zebra Finch'.")
            try:
                import librosa
                y, sr = librosa.load(path, sr=self.sr, mono=True)
                self.orig_audio = y
                self.orig_sr = sr
                self._update_plots(orig_y=y, orig_sr=sr, bird_y=self.bird_audio, bird_sr=self.bird_sr)
            except Exception:
                pass

    def _browse_output(self):
        path = filedialog.asksaveasfilename(
            title="Save Birdsong WAV",
            defaultextension=".wav",
            filetypes=[("WAV Audio", "*.wav")],
        )
        if path:
            self.output_path.set(path)

    def _start_conversion(self):
        in_path = self.input_path.get().strip()
        out_path = self.output_path.get().strip()

        if not in_path or not os.path.isfile(in_path):
            messagebox.showwarning("Input Needed", "Please record audio or choose a valid input file.")
            return
        if not out_path:
            messagebox.showwarning("Output Needed", "Please choose where to save the output WAV.")
            return

        self._stop_audio()
        self.convert_btn.config(state="disabled")
        self.play_btn.config(state="disabled")
        self.play_match_btn.config(state="disabled")
        self.play_unmapped_btn.config(state="disabled")
        self.open_btn.config(state="disabled")
        self.progress.start(12)
        self.status_text.set("Synthesizing birdsong and querying public zebra finch audio...")

        threading.Thread(
            target=self._run_conversion, args=(in_path, out_path), daemon=True
        ).start()

    def _run_conversion(self, in_path, out_path):
        try:
            import librosa
            import soundfile as sf

            y, sr = librosa.load(in_path, sr=self.sr, mono=True)
            self.orig_audio = y
            self.orig_sr = sr

            bird = synthesize_birdsong(
                y,
                sr,
                octave_shift=self.octave_shift.get(),
                quantize_scale=self.quantize_scale.get(),
                glide_smoothing=self.glide_smoothing.get(),
                chirp_vibrato=self.chirp_vibrato.get(),
            )
            self.bird_audio = bird
            self.bird_sr = sr
            sf.write(out_path, bird, sr)
            duration = len(bird) / float(sr)

            # Analyze altered birdsong & match to zebra finch call-type repertoire
            features = analyze_audio_features(bird, sr)
            call_entry, confidence = match_animal_call_type(features)

            # Attempt to fetch matching zebra finch recording from public xeno-canto API
            xc_info, xc_err = fetch_xeno_canto_zebra_finch(call_entry)
            matched_ready = False
            if xc_info and xc_info.get("file_url"):
                try:
                    urllib.request.urlretrieve(xc_info["file_url"], self.matched_temp_file)
                    m_y, m_sr = librosa.load(self.matched_temp_file, sr=self.sr, mono=True)
                    self.matched_audio = m_y
                    self.matched_sr = m_sr
                    matched_ready = True
                except Exception as dl_exc:
                    xc_err = f"Found recording {xc_info['id']} but could not download audio: {dl_exc}"

            if not matched_ready:
                # Synthesize a reference Zebra Finch call matching the matched call-type profile
                # so the 3rd comparison panel and Play Matched button remain playable offline.
                import numpy as np
                nyq_cap = max(2000.0, (self.sr * 0.5) - 500.0)
                p_lo, p_hi = call_entry["pitch_hz"]
                p_lo = min(float(p_lo), nyq_cap * 0.7)
                p_hi = min(float(p_hi), nyq_cap)
                d_lo, d_hi = call_entry["duration_s"]
                ref_dur = float(np.clip(features["active_dur"], max(0.25, d_lo), min(2.2, max(d_hi, 0.8))))
                t_ref = np.linspace(0, ref_dur, int(self.sr * ref_dur), endpoint=False)
                f_sweep = np.linspace(p_lo, p_hi, len(t_ref))
                fm_hz = float(call_entry.get("fm_hz", 24.0))
                burst_hz = float(call_entry.get("burst_hz", 5.5))
                fm_ref = 1.0 + 0.04 * np.sin(2.0 * np.pi * fm_hz * t_ref)
                phase_ref = 2.0 * np.pi * np.cumsum(f_sweep * fm_ref) / self.sr
                bursts = 0.5 + 0.5 * np.sin(2.0 * np.pi * burst_hz * t_ref)
                env_ref = np.hanning(len(t_ref)) * (bursts ** 1.4)
                ref_y = (np.sin(phase_ref) + 0.2 * np.sin(2.0 * phase_ref)) * env_ref
                if np.max(np.abs(ref_y)) > 0:
                    ref_y = (0.85 * ref_y / np.max(np.abs(ref_y))).astype(np.float32)
                self.matched_audio = ref_y
                self.matched_sr = self.sr
                matched_ready = True
                if not xc_err:
                    xc_err = "Using synthesized reference Zebra Finch call (offline/API fallback)."

            unmapped_entry, unmapped_conf = match_unmapped_animal_call_type(features)
            import numpy as np
            nyq_cap = max(2000.0, (self.sr * 0.5) - 500.0)
            u_lo, u_hi = unmapped_entry["pitch_hz"]
            u_lo = min(float(u_lo), nyq_cap * 0.7)
            u_hi = min(float(u_hi), nyq_cap)
            ud_lo, ud_hi = unmapped_entry["duration_s"]
            u_dur = float(np.clip(features["active_dur"], max(0.25, ud_lo), min(2.2, max(ud_hi, 0.8))))
            t_u = np.linspace(0, u_dur, int(self.sr * u_dur), endpoint=False)
            f_u = np.linspace(u_lo, u_hi, len(t_u))
            fm_u = 1.0 + 0.05 * np.sin(2.0 * np.pi * float(unmapped_entry.get("fm_hz", 12.0)) * t_u)
            phase_u = 2.0 * np.pi * np.cumsum(f_u * fm_u) / self.sr
            burst_u = 0.5 + 0.5 * np.sin(2.0 * np.pi * float(unmapped_entry.get("burst_hz", 6.0)) * t_u)
            env_u = np.hanning(len(t_u)) * (burst_u ** 1.3)
            u_y = (np.sin(phase_u) + 0.25 * np.sin(2.0 * phase_u)) * env_u
            if np.max(np.abs(u_y)) > 0:
                u_y = (0.85 * u_y / np.max(np.abs(u_y))).astype(np.float32)
            self.unmapped_audio = u_y
            self.unmapped_sr = self.sr

            self.after(
                0,
                self._on_success,
                out_path,
                duration,
                features,
                call_entry,
                confidence,
                xc_info,
                xc_err,
                matched_ready,
                unmapped_entry,
                unmapped_conf,
            )
        except Exception as exc:
            self.after(0, self._on_error, str(exc))

    def _on_success(
        self,
        out_path,
        duration,
        features,
        call_entry,
        confidence,
        xc_info,
        xc_err,
        matched_ready,
        unmapped_entry=None,
        unmapped_conf=0,
    ):
        self.progress.stop()
        self.convert_btn.config(state="normal")
        self.play_btn.config(state="normal")
        self.open_btn.config(state="normal")
        if matched_ready:
            self.play_match_btn.config(state="normal")
        if self.unmapped_audio is not None and len(self.unmapped_audio) > 0:
            self.play_unmapped_btn.config(state="normal")

        # Update 3-column side-by-side waveforms & spectrograms
        self._update_plots(
            orig_y=self.orig_audio,
            orig_sr=self.orig_sr,
            bird_y=self.bird_audio,
            bird_sr=self.bird_sr,
            matched_y=self.matched_audio if matched_ready else None,
            matched_sr=self.matched_sr,
        )

        # Update Zebra Finch Match & Translation Panel
        self.match_title.config(
            text=f"Closest Match: {call_entry['species']} ({call_entry['scientific']}) — {call_entry['name']}  [{call_entry['category']}]  ({confidence}% acoustic fit)"
        )
        self.match_translation.config(
            text=(
                f"Known Translation / Meaning: {call_entry['meaning']}\n"
                f"Your altered audio profile: median freq ~{int(features['centroid'])} Hz, "
                f"bandwidth ~{int(features['bandwidth'])} Hz, active duration ~{features['active_dur']:.2f}s."
            )
        )
        if xc_info:
            self.match_source.config(
                text=(
                    f"Public recording pulled from xeno-canto: {xc_info['id']} ({xc_info['species']}, "
                    f"type: '{xc_info['type']}', quality: {xc_info['quality']}, recordist: {xc_info['recordist']}, "
                    f"country: {xc_info['country']})  —  {xc_info['url']}"
                    + (f"\nNote: {xc_err}" if xc_err else "")
                )
            )
        else:
            self.match_source.config(
                text=(
                    f"Online lookup note: Could not pull live xeno-canto audio ({xc_err or 'offline'}). "
                    f"Shown translation uses the local mapped zebra finch repertoire (Elie & Theunissen / Zann)."
                )
            )

        if unmapped_entry is not None:
            self.unmapped_title.config(
                text=(
                    f"Closest Unmapped Match: {unmapped_entry['species']} ({unmapped_entry['scientific']}) "
                    f"— {unmapped_entry['name']}  [{unmapped_entry['category']}]  ({unmapped_conf}% acoustic fit)"
                )
            )
            self.unmapped_detail.config(
                text=(
                    "Translation / Meaning: None documented / unmapped (acoustic similarity only). "
                    f"Target band ~{unmapped_entry['pitch_hz'][0]}–{unmapped_entry['pitch_hz'][1]} Hz."
                )
            )

        self.status_text.set(
            f"Done! Saved {os.path.basename(out_path)} ({duration:.2f}s). Matched to {call_entry['name']}."
        )

    def _on_error(self, err):
        self.progress.stop()
        self.convert_btn.config(state="normal")
        self.status_text.set("Conversion failed.")
        messagebox.showerror("Error", f"Could not convert audio:\n{err}")

    def _play_original(self):
        if self.orig_audio is None:
            in_path = self.input_path.get().strip()
            if in_path and os.path.isfile(in_path):
                import librosa
                self.orig_audio, self.orig_sr = librosa.load(in_path, sr=self.sr, mono=True)
        orig_wav = os.path.join(tempfile.gettempdir(), "speech_to_birdsong_orig_preview.wav")
        self._play_samples(
            self.orig_audio,
            self.orig_sr,
            wav_path=orig_wav,
            label="original human audio",
            track="orig",
            volume=self.orig_volume.get(),
        )

    def _play_output(self):
        if self.bird_audio is None:
            out_path = self.output_path.get().strip()
            if out_path and os.path.isfile(out_path):
                import soundfile as sf
                self.bird_audio, self.bird_sr = sf.read(out_path, dtype="float32")
        out_path = self.output_path.get().strip() or os.path.join(
            tempfile.gettempdir(), "speech_to_birdsong_bird_preview.wav"
        )
        self._play_samples(
            self.bird_audio,
            self.bird_sr,
            wav_path=out_path,
            label="altered birdsong audio",
            track="bird",
            volume=self.bird_volume.get(),
        )

    def _play_matched(self):
        match_wav = os.path.join(tempfile.gettempdir(), "speech_to_birdsong_match_preview.wav")
        self._play_samples(
            self.matched_audio,
            self.matched_sr,
            wav_path=match_wav,
            label="matched animal audio",
            track="match",
            volume=self.match_volume.get(),
        )

    def _play_unmapped(self):
        unmapped_wav = os.path.join(tempfile.gettempdir(), "speech_to_birdsong_unmapped_preview.wav")
        self._play_samples(
            self.unmapped_audio,
            self.unmapped_sr,
            wav_path=unmapped_wav,
            label="unmapped animal audio",
            track="unmapped",
            volume=self.unmapped_volume.get(),
        )

    def _play_samples(self, samples, sr, wav_path=None, label="audio", track=None, volume=1.0):
        import numpy as np
        import soundfile as sf

        self._stop_audio()
        if samples is None or len(samples) == 0:
            messagebox.showwarning("No Audio", f"No {label} is loaded yet.")
            return

        y = np.asarray(samples, dtype=np.float32).flatten()
        peak = float(np.max(np.abs(y))) if len(y) else 0.0
        if peak > 0:
            y = (y / max(peak, 1.0)).astype(np.float32)

        gain = self._volume_to_gain(volume)

        # Primary: streaming sounddevice OutputStream with smooth real-time volume ramping
        try:
            import sounddevice as sd

            with self._play_lock:
                self._play_buf = y
                self._play_pos = 0
                self._play_sr = int(sr)
                self._play_track = track
                self._current_gain = gain
                self._target_gain = gain

            def audio_callback(outdata, frames, time_info, status):
                with self._play_lock:
                    buf = self._play_buf
                    pos = self._play_pos
                    if buf is None or pos >= len(buf):
                        outdata.fill(0.0)
                        raise sd.CallbackStop()
                    end = min(len(buf), pos + frames)
                    chunk = buf[pos:end]
                    n = len(chunk)
                    gains = np.linspace(self._current_gain, self._target_gain, n, dtype=np.float32)
                    outdata[:n, 0] = np.clip(chunk * gains, -1.0, 1.0)
                    if n < frames:
                        outdata[n:, 0] = 0.0
                    self._current_gain = self._target_gain
                    self._play_pos = end

            def on_finished():
                with self._play_lock:
                    self._play_track = None

            stream = sd.OutputStream(
                samplerate=int(sr),
                channels=1,
                dtype="float32",
                callback=audio_callback,
                finished_callback=on_finished,
            )
            self._out_stream = stream
            stream.start()
            self.status_text.set(f"Playing {label} (live volume slider active)...")
            return
        except Exception as sd_exc:
            last_err = sd_exc

        # Fallback: write scaled WAV and use OS player
        y_scaled = np.clip(y * gain, -1.0, 1.0)
        if wav_path is None:
            wav_path = os.path.join(tempfile.gettempdir(), "speech_to_birdsong_preview.wav")
        try:
            sf.write(wav_path, y_scaled, sr)
        except Exception:
            wav_path = None

        try:
            if sys.platform.startswith("win") and wav_path and os.path.isfile(wav_path):
                import winsound
                winsound.PlaySound(wav_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
                self.status_text.set(f"Playing {label} (winsound)...")
                return
            if sys.platform == "darwin" and wav_path and shutil.which("afplay"):
                self._play_proc = subprocess.Popen(["afplay", wav_path])
                self.status_text.set(f"Playing {label} (afplay)...")
                return
            for player in ("paplay", "aplay", "ffplay"):
                if wav_path and shutil.which(player):
                    args = [player, "-nodisp", "-autoexit", wav_path] if player == "ffplay" else [player, wav_path]
                    self._play_proc = subprocess.Popen(args)
                    self.status_text.set(f"Playing {label} ({player})...")
                    return
        except Exception as fb_exc:
            last_err = fb_exc

        messagebox.showerror(
            "Playback Error",
            f"Could not play {label}. Check your speakers/output device in OS sound settings.\n\nDetails: {last_err}",
        )

    def _stop_audio(self):
        with self._play_lock:
            self._play_track = None
            self._play_buf = None
            self._play_pos = 0
        if getattr(self, "_out_stream", None) is not None:
            try:
                self._out_stream.stop()
                self._out_stream.close()
            except Exception:
                pass
            self._out_stream = None
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass
        if getattr(self, "_play_proc", None) is not None:
            try:
                self._play_proc.terminate()
            except Exception:
                pass
            self._play_proc = None
        if sys.platform.startswith("win"):
            try:
                import winsound
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass

    def _open_folder(self):
        out_path = self.output_path.get().strip()
        folder = os.path.dirname(os.path.abspath(out_path))
        if os.path.isdir(folder):
            if sys.platform.startswith("win"):
                os.startfile(folder)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])

    def _on_close(self):
        self.is_recording = False
        if self.rec_stream is not None:
            try:
                self.rec_stream.stop()
                self.rec_stream.close()
            except Exception:
                pass
        self._stop_audio()
        self.destroy()


if __name__ == "__main__":
    if check_and_install_dependencies():
        app = BirdsongGUI()
        app.mainloop()
