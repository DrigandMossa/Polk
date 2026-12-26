"""Polk Speech Dictionary: identify any recording.

Given a recording, the program works out on its own:

1. Whether it is a person or an animal.
2. For a person: which of 107 languages it is (the VoxLingua107 language model),
   the words (English only, with PocketSphinx), the emotion (six emotions) and
   whether the voice sounds calm or stirred.
3. For an animal: which kind of animal it sounds like (bird, mammal, frog or
   toad, insect), the closest known animal calls and their meanings, the
   situation the call fits, whether it sounds calm or stirred, and whether the
   animal's state sounds positive or negative.

Each part comes with how sure the program is, and the identification models
ship with their scores on recordings they never learned from
(speech_dictionary/identify_models.json). The models were trained on openly
licensed recordings; no recordings are included.
"""
import json
import os

import numpy as np

import polk_speech_dictionary as psd

SR = psd.SR
MAX_SECONDS = 30.0
GENERAL_FEATURE_NAMES = (
    [f"mfcc {i} mean" for i in range(20)] + [f"mfcc {i} spread" for i in range(20)]
    + [f"mfcc {i} change" for i in range(13)]
    + ["centroid", "centroid spread", "bandwidth", "bandwidth spread", "rolloff", "rolloff spread",
       "flatness", "flatness spread"] + [f"contrast {i}" for i in range(7)]
    + ["zero crossings", "zero crossings spread", "pitch (log)", "pitch spread", "pitched share"]
    + [f"structure: {n}" for n in psd.STRUCTURE_FEATURE_NAMES]
)


def _speech_part(y, sr, top_db=35.0):
    import librosa
    iv = librosa.effects.split(y, top_db=top_db, frame_length=1024, hop_length=256)
    if len(iv) == 0:
        return y
    return np.concatenate([y[a:b] for a, b in iv])


def general_features(y, sr=SR):
    """Measurements that tell a person from an animal and one kind of animal from another."""
    import librosa
    y = np.asarray(y, dtype=np.float32)[: int(MAX_SECONDS * sr)]
    # Everything is measured at 16 kHz (sound up to 8 kHz), so recordings made at different
    # sample rates and with different microphones are measured alike.
    if sr != 16000:
        y = librosa.resample(y, orig_sr=sr, target_sr=16000)
        sr = 16000
    if len(y) < sr // 4:
        y = np.pad(y, (0, sr // 4 - len(y)))
    peak = float(np.max(np.abs(y))) or 1.0
    y = y / peak
    hop = 256
    S = np.abs(librosa.stft(y, n_fft=1024, hop_length=hop)) ** 2
    db = librosa.power_to_db(S.sum(axis=0) + 1e-12)
    on = db > db.max() - 35
    if on.sum() < 3:
        on[:] = True
    mel = librosa.feature.melspectrogram(S=S, sr=sr, n_mels=64, fmin=50.0, fmax=8000.0)
    mf = librosa.feature.mfcc(S=librosa.power_to_db(mel + 1e-12), n_mfcc=20)[:, on]
    d = np.abs(np.diff(mf[:13], axis=1)).mean(axis=1) if mf.shape[1] > 1 else np.zeros(13)
    spec = {
        "c": librosa.feature.spectral_centroid(S=np.sqrt(S), sr=sr)[0][on],
        "b": librosa.feature.spectral_bandwidth(S=np.sqrt(S), sr=sr)[0][on],
        "r": librosa.feature.spectral_rolloff(S=np.sqrt(S), sr=sr)[0][on],
        "f": librosa.feature.spectral_flatness(S=np.sqrt(S))[0][on],
    }
    con = librosa.feature.spectral_contrast(S=np.sqrt(S), sr=sr)[:, on].mean(axis=1)
    zcr = librosa.feature.zero_crossing_rate(y, frame_length=1024, hop_length=hop)[0]
    n = min(len(zcr), len(on))
    zcr = zcr[:n][on[:n]]
    f0 = librosa.yin(y, fmin=60.0, fmax=4000.0, sr=sr, frame_length=2048, hop_length=hop)[: len(on)]
    lf = np.log2(np.maximum(f0, 1.0))
    steady = np.zeros(len(lf), dtype=bool)
    steady[1:-1] = (np.abs(lf[1:-1] - lf[:-2]) < 0.05) & (np.abs(lf[2:] - lf[1:-1]) < 0.05)
    pitched = steady & on[: len(lf)]
    fv = lf[pitched]
    feats = (
        list(mf.mean(axis=1)) + list(mf.std(axis=1)) + list(d)
        + [np.log(spec["c"].mean() + 1), np.log(spec["c"].std() + 1), np.log(spec["b"].mean() + 1), np.log(spec["b"].std() + 1),
           np.log(spec["r"].mean() + 1), np.log(spec["r"].std() + 1), np.log(spec["f"].mean() + 1e-6), np.std(np.log(spec["f"] + 1e-6))]
        + list(con)
        + [zcr.mean() if len(zcr) else 0.0, zcr.std() if len(zcr) else 0.0,
           float(np.median(fv)) if len(fv) else 0.0, float(np.std(fv)) if len(fv) > 1 else 0.0,
           float(pitched.sum() / max(on.sum(), 1))]
        + list(psd.structure_features(y, sr, 60.0, 7600.0))
    )
    return np.nan_to_num(np.asarray(feats, dtype=np.float64))


_PHONE_DECODER = {}


def english_phones(y, sr=SR):
    """The sequence of speech sounds in a recording, as PocketSphinx's English phone recognizer
    hears them. The language reading compares which sounds follow which."""
    import threading
    import librosa
    from pocketsphinx import Decoder, get_model_path
    if "d" not in _PHONE_DECODER:
        _PHONE_DECODER["d"] = Decoder(allphone=os.path.join(get_model_path(), "en-us", "en-us-phone.lm.bin"),
                                      lw=2.0, beam=1e-10, pbeam=1e-10, samprate=16000, logfn=os.devnull)
        _PHONE_DECODER["lock"] = threading.Lock()
    y = np.asarray(y, dtype=np.float32)[: int(MAX_SECONDS * sr)]
    if sr != 16000:
        y = librosa.resample(y, orig_sr=sr, target_sr=16000)
    pcm = (np.clip(y, -1, 1) * 32767).astype(np.int16).tobytes()
    with _PHONE_DECODER["lock"]:
        d = _PHONE_DECODER["d"]
        d.start_utt()
        d.process_raw(pcm, full_utt=True)
        d.end_utt()
        return [seg.word for seg in d.seg()]


def phone_vector(phones, phone_list):
    """How often each speech sound, and each pair of sounds in a row, occurs."""
    idx = {p: i for i, p in enumerate(phone_list)}
    n = len(phone_list)
    ph = [p for p in phones if p in idx]
    u = np.zeros(n)
    b = np.zeros(n * n)
    for p in ph:
        u[idx[p]] += 1
    for a, c in zip(ph, ph[1:]):
        b[idx[a] * n + idx[c]] += 1
    u = u / max(1, u.sum())
    b = b / max(1, b.sum())
    return np.concatenate([np.sqrt(u), np.sqrt(b)])


class LanguageModel:
    """Which language a voice sounds like, from the pattern of its speech sounds."""

    def __init__(self, d):
        import polk_learning as plearn
        self.languages = d["languages"]
        self.names = d.get("names", {})
        self.phones = d["phones"]
        self.model = plearn.SoftmaxModel.from_json(d["model"])
        self.unsure_below = float(d.get("unsure_below", 0.6))

    def proba(self, y, sr=SR):
        ph = english_phones(y, sr)
        if sum(1 for p in ph if p in self.phones) < 8:
            return {}
        p = self.model.proba(phone_vector(ph, self.phones))[0]
        return dict(zip(self.model.labels, p.tolist()))


class VoxLinguaModel:
    """Which language a voice is in, read by the VoxLingua107 model (SpeechBrain's ECAPA-TDNN
    language model, trained on YouTube speech in 107 languages; Apache 2.0). The model runs with
    ONNX Runtime from speech_dictionary/voxlingua107_int8.onnx, and its sound measurements
    (60 log mel bands, 25 ms windows every 10 ms) are computed here with numpy."""

    def __init__(self, folder, unsure_below=0.5):
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = max(1, min(4, (os.cpu_count() or 2)))
        self.session = ort.InferenceSession(os.path.join(folder, "voxlingua107_int8.onnx"), opts,
                                            providers=["CPUExecutionProvider"])
        self.mel = np.load(os.path.join(folder, "voxlingua107_fbank.npy"))
        with open(os.path.join(folder, "voxlingua107_languages.json"), "r", encoding="utf-8") as f:
            d = json.load(f)
        self.codes, self.names = d["codes"], d["names"]
        self.languages = self.codes
        self.unsure_below = unsure_below

    def features(self, y16):
        y = np.asarray(y16, dtype=np.float32)
        x = np.pad(y, (200, 200))
        n = 1 + len(y) // 160
        w = (0.54 - 0.46 * np.cos(2 * np.pi * np.arange(400) / 400)).astype(np.float32)
        frames = x[np.arange(400)[None, :] + 160 * np.arange(n)[:, None]] * w
        power = np.abs(np.fft.rfft(frames, n=400, axis=1)) ** 2
        db = 10 * np.log10(np.maximum(power @ self.mel, 1e-10))
        db = np.maximum(db, db.max() - 80.0)
        return (db - db.mean(axis=0, keepdims=True)).astype(np.float32)

    def proba(self, y, sr=SR):
        import librosa
        y = np.asarray(y, dtype=np.float32)[: int(MAX_SECONDS * sr)]
        if sr != 16000:
            y = librosa.resample(y, orig_sr=sr, target_sr=16000)
        if len(y) < 16000:
            return {}
        lp = self.session.run(None, {"feats": self.features(y)[None]})[0][0]
        p = np.exp(lp - lp.max())
        p /= p.sum()
        return dict(zip(self.codes, p.tolist()))


_MODELS = {}


def models():
    """The identification models that ship with the program."""
    if "d" not in _MODELS:
        with open(psd.bundled_path("identify_models.json"), "r", encoding="utf-8") as f:
            d = json.load(f)
        import polk_learning as plearn
        _MODELS["d"] = d
        _MODELS["kind"] = plearn.SoftmaxModel.from_json(d["human_or_animal"])
        _MODELS["group"] = plearn.SoftmaxModel.from_json(d["animal_kind"])
        if d.get("language_model") == "voxlingua107":
            _MODELS["language"] = VoxLinguaModel(os.path.dirname(psd.bundled_path("identify_models.json")),
                                                 float(d.get("language_unsure_below", 0.5)))
        else:
            _MODELS["language"] = LanguageModel(d["language"])
    return _MODELS


def scores():
    return models()["d"].get("scores", {})


def _top(p, n=3):
    return sorted(p.items(), key=lambda kv: -kv[1])[:n]


def identify(y, sr=SR, recognizer=None, store=None, species=None, polk_calls=None):
    """Works out what a recording is and reads its meaning and emotion.

    Returns a dictionary with "human_or_animal" (probabilities), then either "human" or
    "animal" with each reading and its probabilities. recognizer (psd.Recognizer) is
    needed for the words; store (polk_learning.Store) makes the animal readings compare
    the call with the animals already learned; polk_calls is Polk's library of animal
    calls (speech_to_birdsong_gui.ANIMAL_REPERTOIRE and the downloaded sounds) for the
    closest calls and their meanings."""
    import polk_learning as plearn
    import librosa
    y = np.asarray(y, dtype=np.float32)
    if sr != SR:
        y = librosa.resample(y, orig_sr=sr, target_sr=SR)
        sr = SR
    y = y[: int(MAX_SECONDS * sr)]
    M = models()
    g = general_features(y, sr)
    pk = dict(zip(M["kind"].labels, M["kind"].proba(g)[0].tolist()))
    out = {"human_or_animal": pk, "seconds": round(len(y) / sr, 2)}
    learned, _ = plearn.learned_models()
    if pk.get("human", 0) >= 0.5:
        h = {}
        lp = M["language"].proba(y, sr)
        h["language"] = lp
        h["language_names"] = M["language"].names
        top = _top(lp, 1)
        h["language_sure"] = bool(top and top[0][1] >= M["language"].unsure_below)
        if recognizer is not None:
            try:
                text, _segments = recognizer.hear(psd.to_pcm16(y, sr))
            except Exception:
                text = ""
            h["words"] = text
        if "human_emotion" in learned:
            m = learned["human_emotion"]
            vf = plearn.voice_emotion_features(y, sr, m)
            h["emotion"] = dict(zip(m.labels, m.proba(vf)[0].tolist()))
        if "human_arousal" in learned and store is not None and store.all("human"):
            m = learned["human_arousal"]
            f, field = plearn.voice_arousal_features(y, sr, m)
            known = [v for v in (plearn.record_vector(r, field) for r in store.all("human")) if v and len(v) == len(f)]
            R = np.array(known) if known else f[None, :]
            z = (f - R.mean(axis=0)) / (R.std(axis=0) + 1e-6)
            h["calm_or_stirred"] = dict(zip(m.labels, m.proba(z)[0].tolist()))
        out["human"] = h
    else:
        a = {}
        pg = dict(zip(M["group"].labels, M["group"].proba(g)[0].tolist()))
        a["kind"] = pg
        r = plearn.read_animal(y, sr, store, species, 60.0, 10000.0)
        for k_in, k_out in (("animal_situation", "situation"), ("animal_calm_vs_stirred", "calm_or_stirred"),
                            ("animal_valence", "positive_or_negative")):
            if k_in in r:
                a[k_out] = r[k_in]
        a["basis"] = r.get("basis")
        if polk_calls:
            try:
                import speech_to_birdsong_gui as polk
                ranked = polk.rank_by_spectrogram(y, sr, [e for e in polk_calls if e.get("meaning")], top=3)
                a["closest_calls"] = [{"species": e["species"], "name": e["name"], "meaning": e["meaning"], "match": pct}
                                      for e, pct, _ in ranked]
            except Exception:
                pass
        out["animal"] = a
    return out


GROUP_NAMES = {"bird": "a bird", "mammal": "a mammal", "frog": "a frog or toad", "insect": "an insect"}


def describe(result):
    """The result as plain sentences, with how sure the program is for each part."""
    sc = scores()

    def pc(v):
        return f"{int(round(100 * v))}%"

    def line(p, names=None):
        return ", ".join(f"{(names or {}).get(k, k)} {pc(v)}" for k, v in _top(p, 3))

    lines = []
    pk = result["human_or_animal"]
    who = "a person" if pk.get("human", 0) >= 0.5 else "an animal"
    lines.append(f"It sounds like {who} ({pc(max(pk.values()))} sure). "
                 f"[Right {pc(sc.get('human_or_animal', 0))} of the time on recordings it never learned from.]")
    if "human" in result:
        h = result["human"]
        names = h.get("language_names", {})
        if "language" in h and not h["language"]:
            lines.append("Language: too short to tell.")
        if h.get("language"):
            top = _top(h["language"], 1)[0]
            if h.get("language_sure"):
                lines.append(f"Language: {names.get(top[0], top[0])} ({pc(top[1])} sure; also {line(dict(_top(h['language'], 3)[1:]), names) or 'none'}). "
                             f"[{sc.get('language_note', '')}]")
            else:
                lines.append(f"Language: not sure. Closest: {line(h['language'], names)}. It may be a language the program "
                             f"does not know; it knows {len(names)} languages.")
            if sc.get("language_other_recordings"):
                lines.append(f"[{sc['language_other_recordings']}]")
        if "words" in h:
            if h.get("language") and not _top(h["language"], 1)[0][0].startswith("en"):
                lines.append("Words: the program can only write out English, so the words are not shown.")
            else:
                lines.append(f"Words (English): \"{h['words'] or '(none heard)'}\". "
                             f"[About {pc(sc.get('words_english', 0))} of words come out right on clear English speech.]")
        if "emotion" in h:
            lines.append(f"Emotion: {line(h['emotion'])}. [Right {pc(sc.get('voice_emotion', 0))} of the time; guessing would be 17%.]")
        if "calm_or_stirred" in h:
            lines.append(f"Calm or stirred: {line(h['calm_or_stirred'])}. [Right {pc(sc.get('voice_calm_or_stirred', 0))} of the time.]")
    if "animal" in result:
        a = result["animal"]
        lines.append(f"Kind of animal: {line(a['kind'], GROUP_NAMES)}. [Right {pc(sc.get('animal_kind', 0))} of the time "
                     f"on species it never learned from; guessing would be 25%.]")
        for c in a.get("closest_calls", []):
            lines.append(f"Closest known call: {c['species']}, {c['name']} ({c['match']}% match). Meaning: {c['meaning']}")
            break
        if "situation" in a:
            lines.append(f"Situation the call fits: {line(a['situation'])}. [Right {pc(sc.get('animal_situation', 0))}; guessing would be 25%.]")
        if "calm_or_stirred" in a:
            lines.append(f"Calm or stirred: {line(a['calm_or_stirred'])}. [Right {pc(sc.get('animal_calm_or_stirred', 0))}; guessing would be 50%.]")
        if "positive_or_negative" in a:
            lines.append(f"Positive or negative state: {line(a['positive_or_negative'])}. "
                         f"[Right {pc(sc.get('animal_positive_or_negative', 0))}; guessing would be 50%.]")
        if a.get("basis"):
            lines.append(f"(Animal readings {a['basis']}.)")
    return "\n".join(lines)
