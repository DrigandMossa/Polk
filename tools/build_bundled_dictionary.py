"""Builds the files in speech_dictionary/ that ship with Polk Speech Dictionary.

Usage (from the repository's top folder, with the recordings downloaded):
    python tools/build_bundled_dictionary.py features AUDIOMNIST_DIR CREMA_DIR SUMMARY_TABLE WORKDIR
    python tools/build_bundled_dictionary.py train WORKDIR
    python tools/build_bundled_dictionary.py catalog AUDIOMNIST_DIR CREMA_DIR SUMMARY_TABLE WORKDIR
    python tools/build_bundled_dictionary.py tracks AUDIOMNIST_DIR CREMA_DIR WORKDIR   (only to remake the birdsong)
    python tools/build_bundled_dictionary.py dictionary WORKDIR

The recordings themselves are not kept in the repository. The catalog keeps
only what Polk learned from them: words, timings, tone, emotion and each
word's birdsong melody.
"""
import csv
import glob
import gzip
import json
import os
import sys
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import polk_speech_dictionary as psd  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "speech_dictionary")


def crema_rows(table):
    with open(table, newline="", encoding="utf-8") as f:
        return {r["FileName"]: r for r in csv.DictReader(f)}


def _feat(path):
    try:
        return os.path.basename(path)[:-4], psd.emotion_features(psd.load_audio(path)).tolist()
    except Exception as e:
        return os.path.basename(path)[:-4], None


def features(crema_dir, table, work):
    files = sorted(glob.glob(os.path.join(crema_dir, "*.wav")))
    with Pool(4) as p:
        res = p.map(_feat, files, chunksize=20)
    rows = crema_rows(table)
    out = []
    for name, f in res:
        if f is None or name not in rows:
            continue
        out.append({"name": name, "vote": rows[name]["VoiceVote"], "level": rows[name]["VoiceLevel"], "f": f})
    with open(os.path.join(work, "crema_features.json"), "w") as fh:
        json.dump(out, fh)
    print("features for", len(out), "clips")


def train(work):
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    data = json.load(open(os.path.join(work, "crema_features.json")))
    data = [d for d in data if d["vote"] in psd.CREMA_VOTE]
    X = np.array([d["f"] for d in data])
    y = np.array([psd.CREMA_VOTE[d["vote"]] for d in data])
    actor = np.array([int(d["name"].split("_")[0]) for d in data])
    test = actor % 5 == 0  # about one actor in five held out
    sc = StandardScaler().fit(X[~test])
    clf = LogisticRegression(max_iter=4000, C=0.5, class_weight="balanced").fit(sc.transform(X[~test]), y[~test])
    acc = float((clf.predict(sc.transform(X[test])) == y[test]).mean())
    per = {lab: round(float((clf.predict(sc.transform(X[test & (y == lab)])) == lab).mean()), 3) for lab in psd.EMOTIONS}
    print("held-out accuracy", round(acc, 3), per, "test clips", int(test.sum()))
    sc = StandardScaler().fit(X)
    clf = LogisticRegression(max_iter=4000, C=0.5, class_weight="balanced").fit(sc.transform(X), y)
    labels = list(clf.classes_)
    model = {
        "labels": labels,
        "mean": sc.mean_.tolist(),
        "scale": sc.scale_.tolist(),
        "coef": clf.coef_.tolist(),
        "intercept": clf.intercept_.tolist(),
        "info": {
            "trained_on": "CREMA-D, emotion as rated by listeners from the voice alone (VoiceVote)",
            "clips": int(len(y)),
            "held_out_accuracy": round(acc, 3),
            "held_out_accuracy_by_emotion": per,
            "chance": round(1 / len(labels), 3),
        },
    }
    with open(os.path.join(OUT, "emotion_model.json"), "w") as fh:
        json.dump(model, fh)


_REC = _EMO = None


def _init():
    global _REC, _EMO
    _REC = psd.Recognizer()
    _EMO = psd.EmotionModel()


def _proc(item):
    try:
        e = psd.process_sample(item["file"], _REC, _EMO, known_text=item["text"], meta=item["meta"])
        e["file"] = ""  # the recording is not shipped
        return e
    except Exception as ex:
        return {"error": str(ex), "id": item["meta"]["id"]}


def catalog(amnist_dir, crema_dir, table, work):
    items = []
    for path in sorted(glob.glob(os.path.join(amnist_dir, "*.wav"))):
        digit, sp, rep = os.path.basename(path)[:-4].split("_")
        items.append({"file": path, "text": psd.DIGIT_WORDS[int(digit)], "meta": {
            "id": f"audiomnist_{digit}_{sp}_{rep}", "source": "audiomnist", "speaker": f"AudioMNIST {sp}",
            "url": psd.AUDIOMNIST_URL.format(speaker=int(sp), digit=int(digit), rep=int(rep)), "licence": psd.SOURCES["audiomnist"]["licence"]}})
    rows = crema_rows(table)
    for path in sorted(glob.glob(os.path.join(crema_dir, "*.wav"))):
        name = os.path.basename(path)[:-4]
        r = rows.get(name)
        code = name.split("_")
        if r is None or code[1] not in psd.CREMA_SENTENCES:
            continue
        meta = {"id": f"crema_{name}", "source": "crema-d", "speaker": f"CREMA-D {code[0]}",
                "url": psd.CREMA_URL.format(name=name), "licence": psd.SOURCES["crema-d"]["licence"],
                "acted_emotion": psd.CREMA_ACTED.get(code[2]), "emotion_rating": r.get("VoiceLevel")}
        if r["VoiceVote"] in psd.CREMA_VOTE:
            meta["labelled_emotion"] = psd.CREMA_VOTE[r["VoiceVote"]]
        items.append({"file": path, "text": psd.CREMA_SENTENCES[code[1]], "meta": meta})
    print("processing", len(items), "recordings")
    out, errors = [], []
    with Pool(4, initializer=_init) as p:
        for k, e in enumerate(p.imap(_proc, items, chunksize=8)):
            (errors if "error" in e else out).append(e)
            if k % 500 == 0:
                print(k, flush=True)
    print("done", len(out), "errors", len(errors), errors[:5])
    with gzip.open(os.path.join(OUT, "bundled_catalog.json.gz"), "wt", encoding="utf-8") as fh:
        json.dump({"version": 1, "samples": out}, fh, separators=(",", ":"))


def _retrack(args):
    sample, path = args
    try:
        y = psd.load_audio(path)
        shift = psd.voice_octave_shift(y)
        sample["octave_shift"] = round(shift, 3)
        words = []
        for w in sample["words"]:
            track, prosody = psd.word_birdsong(y, w["start"], w["end"], shift)
            if track is None:
                continue
            notes = psd.track_notes(track)
            w.update(track=track, notes=[[round(h, 1), d] for h, d in notes], form=psd.describe_form(track))
            words.append(w)
        sample["words"] = words
        return sample
    except Exception as e:
        return sample


def tracks(amnist_dir, crema_dir, work):
    """Makes each word's birdsong again from the recordings, keeping the words,
    timings, tone and emotion already in the catalog."""
    path = os.path.join(OUT, "bundled_catalog.json.gz")
    samples = json.load(gzip.open(path, "rt", encoding="utf-8"))["samples"]
    jobs = []
    for s in samples:
        if s["source"] == "audiomnist":
            _, digit, sp, rep = s["id"].split("_")
            f = os.path.join(amnist_dir, f"{digit}_{sp}_{rep}.wav")
        else:
            f = os.path.join(crema_dir, s["id"][len("crema_"):] + ".wav")
        jobs.append((s, f))
    with Pool(4) as p:
        out = p.map(_retrack, jobs, chunksize=16)
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump({"version": 1, "samples": out}, fh, separators=(",", ":"))
    print("re-made birdsong for", len(out), "recordings")


def dictionary(work):
    cat = psd.Catalog(path=os.path.join(work, "empty_catalog.json.gz"))
    d = psd.build_dictionary(cat, progress=lambda k, n, w: print(k, n, w, flush=True))
    with open(os.path.join(OUT, "dictionary.json"), "w") as fh:
        json.dump(d, fh, separators=(",", ":"))
    print("words", d["words"], "first 20 done", d["first_words_done"])


if __name__ == "__main__":
    cmd = sys.argv[1]
    {"features": lambda a: features(a[1], a[2], a[3]), "train": lambda a: train(a[0]),
     "catalog": lambda a: catalog(*a), "tracks": lambda a: tracks(*a), "dictionary": lambda a: dictionary(a[0])}[cmd](sys.argv[2:])
