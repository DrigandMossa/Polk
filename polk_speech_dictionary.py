"""Polk Speech Dictionary: the engine.

Gathers human speech, turns every spoken word into Polk's birdsong, catalogs
what was said (speech recognition), how it was said (tone) and the emotion in
the voice, then works out which birdsong form is most often used for each word
and keeps those forms as a dictionary of birdsong audio.

This file holds no window code; polk_speech_dictionary_gui.py is the window.
"""
import csv
import gzip
import json
import os
import random
import re
import sys
import threading
import time
import urllib.request
from collections import Counter, defaultdict

import numpy as np

SR = 22050                    # Polk works at this sample rate
ASR_SR = 16000                # speech recognition works at this one
FRAME_S = 0.015               # Polk's pitch frames are 15 ms apart
MIN_SAMPLES_PER_WORD = 5      # a word needs this many spoken samples to get a dictionary entry
SAME_FORM_SEMITONES = 1.6     # two birdsongs whose melodies differ by less than this on average count as one form
VOICE_TARGET_HZ = 1760.0      # each voice's middle pitch is moved to this note (A6) before it becomes birdsong

# The first 20 words of the dictionary, in the order they are built.
FIRST_WORDS = [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
    "eleven", "clock", "happened", "meeting", "airplane", "tomorrow", "cold", "jacket", "stop", "minutes",
]

EMOTIONS = ["anger", "disgust", "fear", "happy", "neutral", "sad"]

DIGIT_WORDS = FIRST_WORDS[:10]

CREMA_SENTENCES = {
    "IEO": "it's eleven o'clock",
    "TIE": "that is exactly what happened",
    "IOM": "i'm on my way to the meeting",
    "IWW": "i wonder what this is about",
    "TAI": "the airplane is almost full",
    "MTI": "maybe tomorrow it will be cold",
    "IWL": "i would like a new alarm clock",
    "ITH": "i think i have a doctor's appointment",
    "DFA": "don't forget a jacket",
    "ITS": "i think i've seen this before",
    "TSI": "the surface is slick",
    "WSI": "we'll stop in a couple of minutes",
}
CREMA_ACTED = {"ANG": "anger", "DIS": "disgust", "FEA": "fear", "HAP": "happy", "NEU": "neutral", "SAD": "sad"}
CREMA_VOTE = {"A": "anger", "D": "disgust", "F": "fear", "H": "happy", "N": "neutral", "S": "sad"}

SOURCES = {
    "audiomnist": {
        "name": "AudioMNIST spoken digits",
        "what": "60 speakers saying the digits zero to nine, 50 times each",
        "licence": "MIT License",
        "credit": "Becker, Vielhaben, Ackermann, Mueller, Lapuschkin and Samek, AudioMNIST (github.com/soerenab/AudioMNIST)",
        "page": "https://github.com/soerenab/AudioMNIST",
        "words": DIGIT_WORDS,
    },
    "crema-d": {
        "name": "CREMA-D emotional speech",
        "what": "91 actors saying 12 sentences in six emotions; listeners rated the emotion they heard",
        "licence": "Open Database License 1.0; contents under the Database Contents License 1.0",
        "credit": "Cao, Cooper, Keutmann, Gur, Nenkova and Verma, CREMA-D (github.com/CheyneyComputerScience/CREMA-D)",
        "page": "https://github.com/CheyneyComputerScience/CREMA-D",
        "words": sorted({w for s in CREMA_SENTENCES.values() for w in s.split()}),
    },
}
AUDIOMNIST_URL = "https://raw.githubusercontent.com/soerenab/AudioMNIST/master/data/{speaker:02d}/{digit}_{speaker:02d}_{rep}.wav"
CREMA_URL = "https://media.githubusercontent.com/media/CheyneyComputerScience/CREMA-D/master/AudioWAV/{name}.wav"
CREMA_TABLE_URL = "https://raw.githubusercontent.com/CheyneyComputerScience/CREMA-D/master/processedResults/summaryTable.csv"
USER_AGENT = "Polk-Speech-Dictionary/1.0 (+https://github.com/DrigandMossa/Polk)"


# ---------------------------------------------------------------- places on disk

def resource_dir():
    """Folder that holds the files that ship with the program."""
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def bundled_path(name):
    return os.path.join(resource_dir(), "speech_dictionary", name)


def user_data_dir():
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~")
    path = os.path.join(base, "Polk", "Speech Dictionary")
    os.makedirs(path, exist_ok=True)
    return path


# ---------------------------------------------------------------- audio

def load_audio(path, sr=SR):
    import librosa

    y, _ = librosa.load(path, sr=sr, mono=True)
    return np.asarray(y, dtype=np.float32)


def to_pcm16(y, sr):
    import librosa

    if sr != ASR_SR:
        y = librosa.resample(np.asarray(y, dtype=np.float32), orig_sr=sr, target_sr=ASR_SR)
    return (np.clip(y, -1.0, 1.0) * 32767).astype(np.int16).tobytes()


# ---------------------------------------------------------------- birdsong (Polk's own conversion, kept as a track)

def birdsong_track(y, sr=SR, octave_shift=3.0, quantize_scale=True, glide_smoothing=0.25, prosody=None):
    """Polk's speech-to-birdsong steps up to the melody: the pitch and loudness
    of every 15 ms frame. render_track() turns the track into the same audio
    that Polk's synthesize_birdsong() makes, so a track is enough to keep a
    birdsong. Returns None when the sound has no voiced pitch."""
    from speech_to_birdsong_gui import extract_prosody, quantize_hz_to_scale

    if y is None or len(y) < int(0.05 * sr):
        return None
    f0, rms, voiced, hop_length = prosody if prosody is not None else extract_prosody(y, sr)
    n = len(f0)
    target = np.zeros(n)
    for i in range(n):
        if voiced[i]:
            hz = f0[i] * (2.0 ** octave_shift)
            if quantize_scale:
                hz = quantize_hz_to_scale(hz)
            target[i] = np.clip(hz, 900.0, 5200.0)
    valid = target > 0
    if not np.any(valid):
        return None
    idx = np.arange(n)
    interp = np.interp(idx, idx[valid], target[valid])
    alpha = float(np.clip(glide_smoothing, 0.02, 0.9))
    smooth = np.empty_like(interp)
    smooth[0] = interp[0]
    for i in range(1, n):
        smooth[i] = alpha * interp[i] + (1.0 - alpha) * smooth[i - 1]
    env = np.where(voiced, rms, 0.0)
    peak = float(np.max(env))
    env = env / peak if peak > 0 else env
    return {
        "hop": int(hop_length),
        "n": int(len(y)),
        "hz": [int(round(float(v))) for v in smooth],
        "env": [round(float(v), 3) for v in env],
        "midi": [int(round(69 + 12 * np.log2(v / 440.0))) if v > 0 else 0 for v in target],
    }


def render_track(track, sr=SR, chirp_vibrato=0.03):
    """Birdsong audio from a track, made exactly as Polk makes it."""
    import librosa
    from scipy.signal import butter, sosfiltfilt

    hz = np.asarray(track["hz"], dtype=np.float64)
    env = np.asarray(track["env"], dtype=np.float64)
    n_samples = int(track["n"])
    frame_times = librosa.frames_to_time(np.arange(len(hz)), sr=sr, hop_length=int(track["hop"]))
    t = np.arange(n_samples) / float(sr)
    hz_s = np.interp(t, frame_times, hz)
    env_s = np.interp(t, frame_times, env)
    win = max(1, int(0.012 * sr))
    kernel = np.hanning(win)
    kernel /= np.sum(kernel)
    env_s = np.convolve(env_s, kernel, mode="same")
    fm = 1.0 + chirp_vibrato * np.sin(2.0 * np.pi * 28.0 * t)
    phase = 2.0 * np.pi * np.cumsum(hz_s * fm) / sr
    out = (np.sin(phase) + 0.25 * np.sin(2.0 * phase + 0.4 * np.sin(2.0 * np.pi * 9.0 * t))) * env_s
    if n_samples > 30:
        sos = butter(4, [700.0, 6500.0], btype="bandpass", fs=sr, output="sos")
        out = sosfiltfilt(sos, out)
    peak = float(np.max(np.abs(out))) if len(out) else 0.0
    if peak > 0:
        out = 0.9 * out / peak
    return out.astype(np.float32)


NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def note_name(hz):
    midi = int(round(69 + 12 * np.log2(hz / 440.0)))
    return f"{NOTE_NAMES[midi % 12]}{midi // 12 - 1}"


def track_notes(track, min_frames=2):
    """The birdsong's notes: runs of one pitch while the sound is on, as (Hz, seconds)."""
    midi = np.asarray(track["midi"], dtype=np.float64)
    hz = np.where(midi > 0, 440.0 * 2 ** ((midi - 69) / 12.0), 0.0)
    env = np.asarray(track["env"])
    frame_s = track["hop"] / float(SR)
    notes = []
    run_hz, run_len = 0.0, 0
    for h, e in zip(hz, env):
        h = h if e > 0.02 else 0.0
        if h == run_hz:
            run_len += 1
            continue
        if run_hz > 0 and run_len >= min_frames:
            notes.append([run_hz, run_len * frame_s])
        run_hz, run_len = h, 1
    if run_hz > 0 and run_len >= min_frames:
        notes.append([run_hz, run_len * frame_s])
    merged = []
    for h, d in notes:
        if merged and merged[-1][0] == h:
            merged[-1][1] += d
        else:
            merged.append([h, d])
    return [(float(h), round(float(d), 3)) for h, d in merged]


def track_contour(track, points=32):
    """The birdsong melody in semitones around its own middle, stretched to a fixed
    length, so forms sung higher or lower, faster or slower can be compared."""
    hz = np.asarray(track["hz"])
    env = np.asarray(track["env"])
    on = env > 0.05
    if on.sum() < 2:
        on = env > 0
    if on.sum() < 2:
        return None
    semis = 12 * np.log2(hz[on] / 1000.0)
    x = np.linspace(0, 1, len(semis))
    c = np.interp(np.linspace(0, 1, points), x, semis)
    return c - np.median(c)


def describe_notes(notes):
    if not notes:
        return "no clear notes"
    names = " ".join(note_name(h) for h, _ in notes)
    if len(notes) == 1:
        return f"1 note ({names})"
    steps = []
    for (a, _), (b, _) in zip(notes, notes[1:]):
        semis = 12 * np.log2(b / a)
        steps.append("up" if semis > 0.5 else "down" if semis < -0.5 else "same")
    shape = []
    for s in steps:
        if not shape or shape[-1] != s:
            shape.append(s)
    words = {"up": "rising", "down": "falling", "same": "level"}
    return f"{len(notes)} notes ({names}), " + " then ".join(words[s] for s in shape)


def voice_octave_shift(y, sr=SR):
    """Polk's octave shift for this voice: the number of octaves (a fraction is
    allowed, as on Polk's slider) that moves the speaker's middle pitch to A6.
    Every voice then sings in the same part of the bird range, so a low voice is
    not pressed flat against the bottom of it and forms from different speakers
    can be compared note for note."""
    from speech_to_birdsong_gui import extract_prosody

    f0, rms, voiced, _ = extract_prosody(y, sr)
    if voiced.sum() < 3:
        return 3.0
    return float(np.clip(np.log2(VOICE_TARGET_HZ / np.median(f0[voiced])), 1.5, 5.0))


def word_birdsong(y, start, end, shift, sr=SR):
    """The birdsong of one word cut from a recording: (track, prosody) or (None, None)."""
    from speech_to_birdsong_gui import extract_prosody

    a = max(0, int((start - 0.03) * sr))
    b = min(len(y), int((end + 0.03) * sr))
    clip = y[a:b]
    if len(clip) < int(0.1 * sr):
        return None, None
    prosody = extract_prosody(clip, sr)
    track = birdsong_track(clip, sr, octave_shift=shift, prosody=prosody)
    return track, prosody


def track_bursts(track):
    """How many separate bursts of sound the birdsong has (roughly, the syllables)."""
    env = np.asarray(track["env"])
    if not len(env) or env.max() <= 0:
        return 0
    on = env > 0.15 * env.max()
    runs, gap, inside = 0, 99, False
    for v in on:
        if v:
            if not inside and gap >= 3:
                runs += 1
            inside, gap = True, 0
        else:
            inside = False
            gap += 1
    return runs


def track_envelope(track, points=32):
    """The birdsong's loudness over time, stretched to a fixed length."""
    env = np.asarray(track["env"], dtype=np.float64)
    if not len(env) or env.max() <= 0:
        return np.zeros(points)
    env = env / env.max()
    return np.interp(np.linspace(0, 1, points), np.linspace(0, 1, len(env)), env)


def describe_form(track):
    text = describe_notes(track_notes(track))
    bursts = track_bursts(track)
    if bursts > 1:
        text += f", in {bursts} bursts"
    return text


# ---------------------------------------------------------------- tone and emotion

def emotion_features(y, sr=SR):
    """Numbers that describe how something was said: pitch, loudness, voice
    quality and timbre. The emotion model reads these."""
    import librosa

    y = np.asarray(y, dtype=np.float32)
    if len(y) < sr // 10:
        y = np.pad(y, (0, sr // 10 - len(y)))
    hop = 256
    f0 = librosa.yin(y, fmin=65, fmax=500, sr=sr, frame_length=1024, hop_length=hop)
    rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=hop)[0]
    on = rms > max(1e-6, np.percentile(rms, 30))
    voiced = on & np.isfinite(f0) & (f0 > 66) & (f0 < 495)
    st = 12 * np.log2(f0[voiced] / 100.0) if voiced.sum() >= 2 else np.zeros(2)
    if len(st) >= 3:
        slope = float(np.polyfit(np.linspace(0, 1, len(st)), st, 1)[0])
    else:
        slope = 0.0
    db = 20 * np.log10(rms[on] + 1e-6) if on.any() else np.array([-60.0])
    mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=13, hop_length=hop)
    mf = mfcc[:, on] if on.sum() >= 2 else mfcc
    dmf = np.diff(mf, axis=1) if mf.shape[1] > 1 else np.zeros((13, 1))
    cent = librosa.feature.spectral_centroid(y=y, sr=sr, hop_length=hop)[0]
    flat = librosa.feature.spectral_flatness(y=y, hop_length=hop)[0]
    roll = librosa.feature.spectral_rolloff(y=y, sr=sr, hop_length=hop)[0]
    zcr = librosa.feature.zero_crossing_rate(y, hop_length=hop)[0]
    onsets = librosa.onset.onset_detect(y=y, sr=sr, hop_length=hop, units="time")
    active_s = max(on.sum() * hop / sr, 0.05)
    feats = [
        float(np.mean(st)), float(np.std(st)), float(np.percentile(st, 90) - np.percentile(st, 10)), slope,
        float(voiced.sum() / max(on.sum(), 1)),
        float(np.mean(db)), float(np.std(db)), float(np.max(db) - np.mean(db)),
        float(np.mean(np.abs(np.diff(st)))) if len(st) > 1 else 0.0,
        float(np.mean(np.log(cent[on] + 1))) if on.any() else 0.0,
        float(np.std(np.log(cent[on] + 1))) if on.any() else 0.0,
        float(np.mean(np.log(flat[on] + 1e-6))) if on.any() else 0.0,
        float(np.mean(np.log(roll[on] + 1))) if on.any() else 0.0,
        float(np.mean(zcr[on])) if on.any() else 0.0,
        float(len(onsets) / active_s),
    ]
    feats += [float(v) for v in np.mean(mf, axis=1)]
    feats += [float(v) for v in np.std(mf, axis=1)]
    feats += [float(v) for v in np.std(dmf, axis=1)]
    return np.nan_to_num(np.asarray(feats, dtype=np.float64))


BIRDSONG_FEATURE_NAMES = [
    "pitch level", "pitch spread", "pitch range", "pitch slope", "pitch jumps",
    "share of rising steps", "share of falling steps", "highest note", "lowest note",
    "loudness variation", "loudness flicker", "peak over average loudness",
    "share of time sounding", "bursts per second", "average burst length", "longest burst", "length",
]


def birdsong_emotion_features(y, sr=SR):
    """Measurements of a birdsong taken from the birdsong audio alone: where its
    notes sit and move, how its loudness rises and falls, and the rhythm of its
    bursts. They work on any birdsong file Polk made, with no speech needed."""
    import librosa

    y = np.asarray(y, dtype=np.float32)
    if len(y) < 2048:
        y = np.pad(y, (0, 2048 - len(y)))
    hop = 256
    S = np.abs(librosa.stft(y, n_fft=1024, hop_length=hop))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=1024)
    band = (freqs >= 700) & (freqs <= 6500)
    Sb = S[band]
    peak = Sb.max(axis=0)
    hz = freqs[band][np.argmax(Sb, axis=0)]
    db = 20 * np.log10(peak + 1e-9)
    on = db > db.max() - 35
    if on.sum() < 3:
        return np.zeros(len(BIRDSONG_FEATURE_NAMES))
    st = 12 * np.log2(np.maximum(hz[on], 1.0) / VOICE_TARGET_HZ)
    d = np.diff(st)
    t = np.linspace(0, 1, len(st))
    slope = float(np.polyfit(t, st, 1)[0]) if len(st) >= 3 else 0.0
    ddb = db[on]
    run, lengths = 0, []
    for v in on:
        if v:
            run += 1
        elif run:
            if run >= 2:
                lengths.append(run)
            run = 0
    if run >= 2:
        lengths.append(run)
    frame_s = hop / float(sr)
    total_s = len(y) / float(sr)
    lin = 10 ** (ddb / 20)
    feats = [
        float(np.median(st)), float(np.std(st)), float(np.percentile(st, 90) - np.percentile(st, 10)), slope,
        float(np.mean(np.abs(d))) if len(d) else 0.0,
        float(np.mean(d > 0.5)) if len(d) else 0.0, float(np.mean(d < -0.5)) if len(d) else 0.0,
        float(np.percentile(st, 95)), float(np.percentile(st, 5)),
        float(np.std(ddb)), float(np.mean(np.abs(np.diff(ddb)))) if len(ddb) > 1 else 0.0,
        float(20 * np.log10(lin.max() / (lin.mean() + 1e-9))),
        float(on.mean()), float(len(lengths) / max(total_s, 0.05)),
        float(np.mean(lengths) * frame_s) if lengths else 0.0, float(np.max(lengths) * frame_s) if lengths else 0.0,
        float(on.sum() * frame_s),
    ]
    return np.nan_to_num(np.asarray(feats, dtype=np.float64))


STRUCTURE_FEATURE_NAMES = [
    "pitch spread", "pitch range", "pitch slope", "pitch jumps", "share of rising steps", "share of falling steps",
    "share of pitched sound", "harshness", "loudness variation", "loudness flicker", "peak over average loudness",
    "bursts per second", "average burst length", "length",
]


def structure_features(y, sr=SR, fmin=65.0, fmax=500.0):
    """Measurements that do not depend on how high or low a voice is, so a person,
    a bird or a dog can be measured alike: how the pitch moves (in semitones), how
    harsh or noisy the sound is, and how its loudness and bursts come and go.
    fmin and fmax are the pitch range to look in (65 to 500 Hz for a human voice)."""
    import librosa

    y = np.asarray(y, dtype=np.float32)
    fmax = float(min(fmax, sr / 2 * 0.95))
    fmin = float(max(fmin, 20.0))
    frame = int(2 ** np.ceil(np.log2(max(2048, 3 * sr / fmin))))
    if len(y) < frame:
        y = np.pad(y, (0, frame - len(y)))
    hop = 256
    f0 = librosa.yin(y, fmin=fmin, fmax=fmax, sr=sr, frame_length=frame, hop_length=hop)
    rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=hop)[0]
    n = min(len(f0), len(rms))
    f0, rms = f0[:n], rms[:n]
    db = 20 * np.log10(rms + 1e-9)
    on = db > db.max() - 35
    flat = librosa.feature.spectral_flatness(y=y, n_fft=1024, hop_length=hop)[0][:n]
    # A frame is pitched when its pitch is steady against its neighbours.
    lf = np.log2(np.maximum(f0, 1.0))
    steady = np.zeros(n, dtype=bool)
    steady[1:-1] = (np.abs(lf[1:-1] - lf[:-2]) < 0.1) & (np.abs(lf[2:] - lf[1:-1]) < 0.1)
    pitched = on & steady & (f0 > fmin * 1.05) & (f0 < fmax * 0.95)
    st = 12 * lf[pitched]
    d = np.diff(st) if len(st) > 1 else np.zeros(1)
    slope = float(np.polyfit(np.linspace(0, 1, len(st)), st, 1)[0]) if len(st) >= 3 else 0.0
    runs, lengths = 0, []
    for v in on:
        if v:
            runs += 1
        elif runs:
            if runs >= 2:
                lengths.append(runs)
            runs = 0
    if runs >= 2:
        lengths.append(runs)
    frame_s = hop / float(sr)
    total_s = len(y) / float(sr)
    ddb = db[on]
    lin = 10 ** (ddb / 20)
    feats = [
        float(np.std(st)) if len(st) > 1 else 0.0,
        float(np.percentile(st, 90) - np.percentile(st, 10)) if len(st) > 1 else 0.0,
        slope, float(np.mean(np.abs(d))),
        float(np.mean(d > 0.3)), float(np.mean(d < -0.3)),
        float(pitched.sum() / max(on.sum(), 1)),
        float(np.mean(np.log(flat[on] + 1e-6))) if on.any() else 0.0,
        float(np.std(ddb)), float(np.mean(np.abs(np.diff(ddb)))) if len(ddb) > 1 else 0.0,
        float(20 * np.log10(lin.max() / (lin.mean() + 1e-9))),
        float(len(lengths) / max(total_s, 0.05)),
        float(np.mean(lengths) * frame_s) if lengths else 0.0,
        float(on.sum() * frame_s),
    ]
    return np.nan_to_num(np.asarray(feats, dtype=np.float64))


class EmotionModel:
    """A small model (multinomial logistic regression) that reads emotion_features()."""

    def __init__(self, path=None):
        path = path or bundled_path("emotion_model.json")
        with open(path, "r", encoding="utf-8") as f:
            m = json.load(f)
        self.labels = m["labels"]
        self.mean = np.asarray(m["mean"])
        self.scale = np.asarray(m["scale"])
        self.coef = np.asarray(m["coef"])
        self.intercept = np.asarray(m["intercept"])
        self.info = m.get("info", {})

    def predict(self, feats):
        z = (np.asarray(feats) - self.mean) / self.scale
        logits = self.coef @ z + self.intercept
        logits -= logits.max()
        p = np.exp(logits)
        p /= p.sum()
        return {lab: round(float(v), 3) for lab, v in zip(self.labels, p)}


def birdsong_emotion_model():
    """The model that reads emotion from birdsong audio alone (see BIRDSONG_FEATURE_NAMES)."""
    return EmotionModel(bundled_path("birdsong_emotion_model.json"))


def read_birdsong_emotion(y, model=None, sr=SR):
    model = model or birdsong_emotion_model()
    return model.predict(birdsong_emotion_features(y, sr))


def load_emotion_sound_dictionary():
    p = bundled_path("emotion_sound_dictionary.json")
    if not os.path.isfile(p):
        return None
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def describe_tone(feats, speaker_pitch=None):
    """Plain words for how something was said, from emotion_features()."""
    pitch_mean, _, pitch_range, slope = feats[0], feats[1], feats[2], feats[3]
    loud = feats[5]
    rate = feats[14]
    tone = {}
    tone["pitch_hz"] = round(float(100 * 2 ** (pitch_mean / 12)), 1)
    tone["pitch_range_semitones"] = round(float(pitch_range), 1)
    # Thresholds sit at the thirds of 7,442 CREMA-D sentences, so "loud" means louder than most of them.
    tone["movement"] = "rising" if slope > 1.5 else "falling" if slope < -5.0 else "level"
    tone["melody"] = "lively" if pitch_range > 18.5 else "flat" if pitch_range < 15.0 else "moderate"
    tone["loudness"] = "loud" if loud > -33.0 else "soft" if loud < -38.0 else "medium"
    tone["pace"] = "fast" if rate > 7.4 else "slow" if rate < 6.0 else "moderate"
    return tone


def word_tone(prosody):
    """How one word was said, from Polk's own pitch and loudness frames."""
    f0, rms, voiced, _ = prosody
    st = 12 * np.log2(f0[voiced] / 100.0) if voiced.sum() >= 2 else np.zeros(1)
    slope = float(np.polyfit(np.linspace(0, 1, len(st)), st, 1)[0]) if len(st) >= 3 else 0.0
    on = rms > np.percentile(rms, 35)
    loud = float(np.mean(20 * np.log10(rms[on] + 1e-6))) if on.any() else -60.0
    return {
        "pitch_hz": round(float(100 * 2 ** (np.median(st) / 12)), 1),
        "movement": "rising" if slope > 1.5 else "falling" if slope < -1.5 else "level",
        "loudness_db": round(loud, 1),
    }


# ---------------------------------------------------------------- speech recognition

class Recognizer:
    """Speech recognition with PocketSphinx and its US English model, which ships
    inside the pocketsphinx package. It hears free speech, and it can also line
    up a known sentence with the audio to find where each word starts and ends."""

    def __init__(self):
        from pocketsphinx import Decoder

        self._lock = threading.Lock()
        self.free = Decoder(samprate=ASR_SR, logfn=os.devnull)
        self.align_dec = Decoder(samprate=ASR_SR, logfn=os.devnull)
        self._n = 0

    @staticmethod
    def _segments(dec, frame_rate=100.0):
        out = []
        for s in dec.seg():
            w = re.sub(r"\(\d+\)$", "", s.word)
            if w.startswith("<") or w.startswith("[") or w in ("<sil>",):
                continue
            out.append({"word": w, "start": round(s.start_frame / frame_rate, 3), "end": round((s.end_frame + 1) / frame_rate, 3)})
        return out

    def hear(self, pcm):
        with self._lock:
            d = self.free
            d.start_utt()
            d.process_raw(pcm, full_utt=True)
            d.end_utt()
            hyp = d.hyp()
            return (hyp.hypstr if hyp else "").strip(), self._segments(d)

    def known_word(self, w):
        try:
            return self.free.lookup_word(w) is not None
        except Exception:
            return False

    def align(self, pcm, text):
        words = [w for w in re.findall(r"[a-z']+", text.lower()) if w]
        words = [w for w in words if self.known_word(w)]
        if not words:
            return []
        with self._lock:
            self._n += 1
            name = f"align{self._n % 2}"
            d = self.align_dec
            grammar = "#JSGF V1.0;\ngrammar g;\npublic <s> = " + " ".join(words) + ";\n"
            d.add_jsgf_string(name, grammar)
            d.activate_search(name)
            d.start_utt()
            d.process_raw(pcm, full_utt=True)
            d.end_utt()
            segs = self._segments(d) if d.hyp() else []
        return segs


# ---------------------------------------------------------------- one sample

def process_sample(path, recognizer, emotion_model, known_text=None, meta=None, y=None):
    """Everything Polk learns from one recording. Returns a catalog entry."""
    meta = dict(meta or {})
    if y is None:
        y = load_audio(path, SR)
    pcm = to_pcm16(y, SR)
    heard, heard_words = recognizer.hear(pcm)
    words = recognizer.align(pcm, known_text) if known_text else []
    if not words:
        if known_text:
            said = set(re.findall(r"[a-z']+", known_text.lower()))
            words = [w for w in heard_words if w["word"] in said]
        else:
            words = heard_words
    feats = emotion_features(y, SR)
    emotions = emotion_model.predict(feats)
    entry = {
        "id": meta.pop("id", None) or os.path.splitext(os.path.basename(path))[0],
        "file": path,
        "seconds": round(len(y) / SR, 2),
        "heard": heard,
        "text": known_text or heard,
        "emotion": max(emotions, key=emotions.get),
        "emotion_scores": emotions,
        "tone": describe_tone(feats),
        "words": [],
    }
    entry.update(meta)
    shift = voice_octave_shift(y, SR)
    entry["octave_shift"] = round(shift, 3)
    for i, w in enumerate(words):
        track, prosody = word_birdsong(y, w["start"], w["end"], shift)
        if track is None:
            continue
        notes = track_notes(track)
        entry["words"].append({
            "word": w["word"],
            "start": w["start"],
            "end": w["end"],
            "track": track,
            "notes": [[round(h, 1), d] for h, d in notes],
            "form": describe_form(track),
            "tone": word_tone(prosody),
        })
    if entry["words"]:
        mid = float(np.median([w["tone"]["loudness_db"] for w in entry["words"]]))
        for w in entry["words"]:
            d = w["tone"]["loudness_db"] - mid
            w["tone"]["stress"] = "stressed" if d > 3 else "unstressed" if d < -4 else "even"
    return entry


# ---------------------------------------------------------------- the catalog

class Catalog:
    """All samples Polk has learned from: the samples that ship with the program
    and the user's own (uploaded files and samples gathered from the internet)."""

    def __init__(self, path=None, include_bundled=True):
        self.path = path or os.path.join(user_data_dir(), "catalog.json.gz")
        self.bundled = []
        if include_bundled:
            p = bundled_path("bundled_catalog.json.gz")
            if os.path.isfile(p):
                with gzip.open(p, "rt", encoding="utf-8") as f:
                    self.bundled = json.load(f)["samples"]
        self.own = []
        if os.path.isfile(self.path):
            try:
                with gzip.open(self.path, "rt", encoding="utf-8") as f:
                    self.own = json.load(f)["samples"]
            except Exception:
                self.own = []
        self._lock = threading.Lock()

    def samples(self, include_bundled=True):
        return (self.bundled if include_bundled else []) + self.own

    def has(self, sample_id):
        return any(s["id"] == sample_id for s in self.samples())

    def add(self, entry):
        with self._lock:
            self.own = [s for s in self.own if s["id"] != entry["id"]] + [entry]

    def remove(self, sample_id):
        with self._lock:
            self.own = [s for s in self.own if s["id"] != sample_id]

    def save(self):
        with self._lock:
            tmp = self.path + ".tmp"
            with gzip.open(tmp, "wt", encoding="utf-8") as f:
                json.dump({"version": 1, "samples": self.own}, f)
            os.replace(tmp, self.path)

    def word_clips(self, include_bundled=True):
        by_word = defaultdict(list)
        for s in self.samples(include_bundled):
            for i, w in enumerate(s.get("words", [])):
                word = w["word"].lower()
                by_word[word].append((s, i, w))
        return by_word

    def sorted_view(self, key="word", include_bundled=True):
        """The catalog sorted into groups: by word, by emotion, by source or by speaker."""
        groups = defaultdict(list)
        for s in self.samples(include_bundled):
            if key == "word":
                for w in {w["word"] for w in s.get("words", [])}:
                    groups[w].append(s)
            elif key == "emotion":
                groups[s.get("emotion", "unknown")].append(s)
            elif key == "source":
                groups[s.get("source", "unknown")].append(s)
            else:
                groups[str(s.get("speaker", "unknown"))].append(s)
        return dict(sorted(groups.items(), key=lambda kv: -len(kv[1])))


# ---------------------------------------------------------------- building the dictionary

ENVELOPE_WEIGHT = 2.0          # how much a difference in the rhythm of bursts counts, in semitones per unit of loudness


def _forms(contours, members, max_forms=3, threshold=SAME_FORM_SEMITONES):
    """Groups birdsongs into forms, most common first. Two birdsongs are close
    when their melodies and their rhythm of bursts agree. A form is the birdsong
    that the most others lie close to; it is represented by its most central
    member (its medoid)."""
    if len(contours) == 0:
        return []
    c = np.asarray([p for p, _ in contours])
    v = np.asarray([e for _, e in contours])
    dist = np.abs(c[:, None, :] - c[None, :, :]).mean(axis=2) + ENVELOPE_WEIGHT * np.abs(v[:, None, :] - v[None, :, :]).mean(axis=2)
    left = np.arange(len(c))
    forms = []
    total = len(c)
    while len(left) >= 2 and len(forms) < max_forms:
        sub = dist[np.ix_(left, left)]
        close = sub < threshold
        count = close.sum(axis=1)
        spread = np.where(close, sub, 0).sum(axis=1) / np.maximum(count, 1)
        best = int(np.lexsort((spread, -count))[0])
        group = left[close[best]]
        inner = dist[np.ix_(group, group)]
        medoid = int(group[int(np.argmin(inner.sum(axis=1)))])
        forms.append({
            "medoid": members[medoid],
            "members": [members[g] for g in group],
            "count": int(len(group)),
            "share": round(len(group) / total, 3),
            "spread_semitones": round(float(inner.mean()), 2),
        })
        left = np.setdiff1d(left, group)
        if len(group) < 2:
            break
    return forms


def build_dictionary(catalog, include_bundled=True, min_samples=MIN_SAMPLES_PER_WORD, progress=None):
    by_word = catalog.word_clips(include_bundled)
    candidates = [w for w in FIRST_WORDS if len(by_word.get(w, [])) >= min_samples]
    others = sorted(
        (w for w, clips in by_word.items() if w not in FIRST_WORDS and len(clips) >= min_samples and re.fullmatch(r"[a-z']+", w)),
        key=lambda w: (-len(by_word[w]), w),
    )
    entries = []
    order = candidates + others
    for k, word in enumerate(order):
        if progress:
            progress(k, len(order), word)
        clips = by_word[word]
        contours, members, durations = [], [], []
        for s, i, w in clips:
            cont = track_contour(w["track"])
            if cont is None:
                continue
            contours.append((cont, track_envelope(w["track"])))
            members.append((s, i, w))
            durations.append(w["track"]["n"] / SR)
        if len(members) < min_samples:
            continue
        forms = _forms(contours, members)
        if not forms:
            continue

        def pack(form):
            s, i, w = form["medoid"]
            mem = form["members"]
            emo = Counter(m[0].get("emotion", "unknown") for m in mem)
            movement = Counter(m[2]["tone"]["movement"] for m in mem)
            return {
                "count": form["count"],
                "share": form["share"],
                "spread_semitones": form["spread_semitones"],
                "description": describe_form(w["track"]),
                "notes": w["notes"],
                "track": w["track"],
                "example": {"sample": s["id"], "source": s.get("source", ""), "speaker": s.get("speaker", ""), "word_index": i},
                "seconds": round(w["track"]["n"] / SR, 2),
                "emotions": dict(emo.most_common()),
                "pitch_movement": dict(movement.most_common()),
            }

        packed = [pack(f) for f in forms]
        labelled = Counter(m[0].get("labelled_emotion") for m in members if m[0].get("labelled_emotion"))
        detected = Counter(m[0].get("emotion", "unknown") for m in members)
        by_emotion = {}
        for emo in EMOTIONS:
            idx = [j for j, m in enumerate(members) if (m[0].get("labelled_emotion") or m[0].get("emotion")) == emo]
            if len(idx) >= min_samples:
                ef = _forms([contours[j] for j in idx], [members[j] for j in idx], max_forms=1)
                if ef:
                    p = pack(ef[0])
                    p["samples"] = len(idx)
                    main = contours[members.index(forms[0]["medoid"])]
                    this = contours[members.index(ef[0]["medoid"])]
                    p["differs_from_main_semitones"] = round(float(np.abs(main[0] - this[0]).mean() + ENVELOPE_WEIGHT * np.abs(main[1] - this[1]).mean()), 2)
                    by_emotion[emo] = p
        speakers = {(m[0].get("source"), m[0].get("speaker")) for m in members}
        entries.append({
            "word": word,
            "samples": len(members),
            "speakers": len(speakers),
            "median_seconds": round(float(np.median(durations)), 2),
            "forms": packed,
            "by_emotion": by_emotion,
            "labelled_emotions": dict(labelled.most_common()),
            "detected_emotions": dict(detected.most_common()),
            "sources": dict(Counter(m[0].get("source", "") for m in members).most_common()),
        })
    first_done = [e["word"] for e in entries if e["word"] in FIRST_WORDS]
    return {
        "version": 1,
        "built": time.strftime("%Y-%m-%d %H:%M"),
        "words": len(entries),
        "first_words_done": len(first_done),
        "first_words_complete": len(first_done) == len(FIRST_WORDS),
        "method": (
            "Each spoken word is turned into Polk birdsong. Its melody, in semitones around its own middle, and its "
            "loudness over time are stretched to a common length. Two birdsongs whose melodies and rhythms differ by "
            f"less than {SAME_FORM_SEMITONES} (semitones, with each unit of loudness counted as {ENVELOPE_WEIGHT}) are "
            "the same form. The form that the most samples share is the word's birdsong; its most central sample is "
            "the one kept."
        ),
        "entries": entries,
    }


def save_dictionary(d, path=None):
    path = path or os.path.join(user_data_dir(), "dictionary.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f)
    return path


def load_dictionary():
    own = os.path.join(user_data_dir(), "dictionary.json")
    for p in (own, bundled_path("dictionary.json")):
        if os.path.isfile(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    return json.load(f), p
            except Exception:
                continue
    return None, None


def export_dictionary(d, folder):
    """Writes the dictionary as birdsong WAV files with a CSV index."""
    import soundfile as sf

    os.makedirs(folder, exist_ok=True)
    rows = []
    for k, e in enumerate(d["entries"], 1):
        safe = re.sub(r"[^a-z0-9']+", "_", e["word"]).strip("_") or f"word{k}"
        wdir = os.path.join(folder, f"{k:02d}_{safe}")
        os.makedirs(wdir, exist_ok=True)
        for j, form in enumerate(e["forms"], 1):
            name = "most_common_form.wav" if j == 1 else f"form_{j}.wav"
            sf.write(os.path.join(wdir, name), render_track(form["track"]), SR)
        for emo, form in e["by_emotion"].items():
            sf.write(os.path.join(wdir, f"said_in_{emo}.wav"), render_track(form["track"]), SR)
        main = e["forms"][0]
        rows.append({
            "number": k,
            "word": e["word"],
            "birdsong form": main["description"],
            "samples": e["samples"],
            "speakers": e["speakers"],
            "share using this form": f"{round(100 * main['share'])}%",
            "seconds": main["seconds"],
            "other forms": " | ".join(f"{f['description']} ({round(100 * f['share'])}%)" for f in e["forms"][1:]),
            "emotions heard": ", ".join(f"{k2} {v}" for k2, v in (e["labelled_emotions"] or e["detected_emotions"]).items()),
            "form by emotion": " | ".join(f"{emo}: {f['description']}" for emo, f in e["by_emotion"].items()),
            "folder": os.path.basename(wdir),
        })
    with open(os.path.join(folder, "dictionary.csv"), "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["word"])
        wr.writeheader()
        wr.writerows(rows)
    with open(os.path.join(folder, "dictionary.json"), "w", encoding="utf-8") as f:
        json.dump(d, f)
    return folder


# ---------------------------------------------------------------- gathering samples from the internet

def _download(url, dest, timeout=60):
    if os.path.isfile(dest) and os.path.getsize(dest) > 0:
        return dest
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
    if data[:4] != b"RIFF":
        raise ValueError("not a WAV file")
    tmp = dest + ".part"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, dest)
    return dest


def _crema_table(cache):
    path = os.path.join(cache, "crema_summaryTable.csv")
    if not os.path.isfile(path):
        req = urllib.request.Request(CREMA_TABLE_URL, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
        with open(path, "wb") as f:
            f.write(data)
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def plan_internet_samples(sources, per_word, words=None, seed=None, catalog=None):
    """Chooses recordings to gather: for each wanted word, up to per_word new
    recordings from the chosen sources, spread over different speakers."""
    rng = random.Random(seed)
    cache = os.path.join(user_data_dir(), "downloads")
    os.makedirs(cache, exist_ok=True)
    wanted = [w for w in (words or FIRST_WORDS)]
    plan = []
    if "audiomnist" in sources:
        for digit, word in enumerate(DIGIT_WORDS):
            if word not in wanted:
                continue
            picks = [(sp, rep) for sp in range(1, 61) for rep in range(50)]
            rng.shuffle(picks)
            seen_speakers, n = set(), 0
            for sp, rep in picks:
                if n >= per_word:
                    break
                if sp in seen_speakers and len(seen_speakers) < 60:
                    continue
                sid = f"audiomnist_{digit}_{sp:02d}_{rep}"
                if catalog is not None and catalog.has(sid):
                    continue
                seen_speakers.add(sp)
                plan.append({
                    "id": sid, "source": "audiomnist", "speaker": f"AudioMNIST {sp:02d}",
                    "url": AUDIOMNIST_URL.format(speaker=sp, digit=digit, rep=rep),
                    "file": os.path.join(cache, "audiomnist", f"{digit}_{sp:02d}_{rep}.wav"),
                    "text": word, "labelled_emotion": None,
                })
                n += 1
    if "crema-d" in sources:
        table = _crema_table(cache)
        rng.shuffle(table)
        counts = Counter()
        for row in table:
            name = row["FileName"]
            code = name.split("_")[1]
            sentence = CREMA_SENTENCES.get(code)
            if not sentence:
                continue
            hits = [w for w in sentence.split() if w in wanted]
            if not hits or all(counts[w] >= per_word for w in hits):
                continue
            sid = f"crema_{name}"
            if catalog is not None and catalog.has(sid):
                continue
            for w in hits:
                counts[w] += 1
            vote = row.get("VoiceVote", "")
            plan.append({
                "id": sid, "source": "crema-d", "speaker": f"CREMA-D {name.split('_')[0]}",
                "url": CREMA_URL.format(name=name),
                "file": os.path.join(cache, "crema-d", name + ".wav"),
                "text": sentence,
                "labelled_emotion": CREMA_VOTE.get(vote) if vote in CREMA_VOTE else None,
                "acted_emotion": CREMA_ACTED.get(name.split("_")[2]),
                "emotion_rating": row.get("VoiceLevel"),
            })
    return plan


def gather_from_internet(plan, catalog, recognizer, emotion_model, progress=None, stop=None):
    """Downloads and learns from each planned recording. Returns (added, failed)."""
    added, failed = 0, []
    for k, item in enumerate(plan):
        if stop is not None and stop.is_set():
            break
        if progress:
            progress(k, len(plan), item["id"])
        try:
            os.makedirs(os.path.dirname(item["file"]), exist_ok=True)
            _download(item["url"], item["file"])
            meta = {key: item[key] for key in ("id", "source", "speaker", "labelled_emotion", "acted_emotion", "emotion_rating") if item.get(key) is not None}
            meta["url"] = item["url"]
            meta["licence"] = SOURCES[item["source"]]["licence"]
            entry = process_sample(item["file"], recognizer, emotion_model, known_text=item["text"], meta=meta)
            catalog.add(entry)
            added += 1
        except Exception as e:
            failed.append((item["id"], str(e)))
        if added and added % 25 == 0:
            catalog.save()
    catalog.save()
    return added, failed


def add_user_recordings(paths, catalog, recognizer, emotion_model, progress=None, stop=None):
    """Learns from the user's own recordings. They stay on this computer."""
    added, failed = 0, []
    for k, path in enumerate(paths):
        if stop is not None and stop.is_set():
            break
        if progress:
            progress(k, len(paths), os.path.basename(path))
        try:
            st = os.stat(path)
            sid = "mine_" + re.sub(r"[^A-Za-z0-9]+", "_", os.path.splitext(os.path.basename(path))[0]) + f"_{int(st.st_mtime)}"
            entry = process_sample(path, recognizer, emotion_model, meta={"id": sid, "source": "my recordings", "speaker": "me"})
            catalog.add(entry)
            added += 1
        except Exception as e:
            failed.append((os.path.basename(path), str(e)))
    catalog.save()
    return added, failed


def relabel_words(entry, text, recognizer, emotion_model):
    """Re-reads a sample with the words the user typed in, when recognition misheard."""
    meta = {k: v for k, v in entry.items() if k not in ("words", "heard", "text", "emotion", "emotion_scores", "tone", "seconds", "file")}
    fresh = process_sample(entry["file"], recognizer, emotion_model, known_text=text, meta=meta)
    fresh["heard"] = entry.get("heard", fresh["heard"])
    return fresh
