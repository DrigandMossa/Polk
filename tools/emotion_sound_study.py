"""Emotion from the sound of a voice, whatever the words, and how it compares
across languages and with animal calls of known meaning.

Usage (from the repository's top folder):
    python tools/emotion_sound_study.py features CREMA_DIR URDU_DIR SHEMO_DIR WORKDIR
    python tools/emotion_sound_study.py study WORKDIR
    python tools/emotion_sound_study.py dictionary WORKDIR

CREMA-D (English) trains everything that ships with the program. The Urdu and
Persian recordings are only used to test it; nothing from them is kept.
"""
import glob
import json
import os
import sys
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import polk_speech_dictionary as psd  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "speech_dictionary")
URDU = {"A": "anger", "H": "happy", "N": "neutral", "S": "sad"}
SHEMO = {"A": "anger", "F": "fear", "H": "happy", "N": "neutral", "S": "sad"}  # W (surprise) has no English match


def _feats(item):
    path, meta = item
    try:
        y = psd.load_audio(path)
        meta = dict(meta)
        meta["voice"] = psd.emotion_features(y).tolist()
        meta["structure"] = psd.structure_features(y, psd.SR, 65.0, 500.0).tolist()
        return meta
    except Exception as e:
        return {"error": str(e), **meta}


def features(crema_dir, urdu_dir, shemo_dir, work):
    items = []
    for p in sorted(glob.glob(os.path.join(urdu_dir, "*", "*.wav"))):
        b = os.path.basename(p)[:-4]
        sp, _, em = b.split("_")
        if em[0] in URDU:
            items.append((p, {"set": "urdu", "name": b, "speaker": sp, "emotion": URDU[em[0]]}))
    for p in sorted(glob.glob(os.path.join(shemo_dir, "*", "*.wav"))):
        b = os.path.basename(p)[:-4]
        if b[3] in SHEMO:
            items.append((p, {"set": "persian", "name": b, "speaker": b[:3], "emotion": SHEMO[b[3]]}))
    for p in sorted(glob.glob(os.path.join(crema_dir, "*.wav"))):
        b = os.path.basename(p)[:-4]
        items.append((p, {"set": "english", "name": b, "speaker": b.split("_")[0]}))
    with Pool(4) as pool:
        res = pool.map(_feats, items, chunksize=16)
    with open(os.path.join(work, "sound_features.json"), "w") as f:
        json.dump([r for r in res if "error" not in r], f)
    print("features for", sum(1 for r in res if "error" not in r), "recordings;", sum(1 for r in res if "error" in r), "failed")


def speaker_normalize(X, speakers):
    X = np.array(X, dtype=float)
    out = np.empty_like(X)
    for s in set(speakers):
        m = np.array([v == s for v in speakers])
        mu = X[m].mean(axis=0)
        sd = X[m].std(axis=0) + 1e-6
        out[m] = (X[m] - mu) / sd
    return out


def _fit(X, y):
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    sc = StandardScaler().fit(X)
    return sc, LogisticRegression(max_iter=5000, C=0.5, class_weight="balanced").fit(sc.transform(X), y)


def _score(sc, clf, X, y, labels):
    from sklearn.metrics import balanced_accuracy_score

    proba = clf.predict_proba(sc.transform(X))
    keep = [list(clf.classes_).index(l) for l in labels]
    pred = np.array(labels)[np.argmax(proba[:, keep], axis=1)]
    return {
        "balanced_accuracy": round(float(balanced_accuracy_score(y, pred)), 3),
        "chance": round(1 / len(labels), 3),
        "recall_by_emotion": {l: round(float((pred[y == l] == l).mean()), 3) for l in labels},
        "recordings": int(len(y)),
    }


SIGNATURE = [  # (index in emotion_features, plain name, unit)
    (0, "pitch", "semitones"), (2, "pitch range", "semitones"), (8, "pitch jumps", "semitones per step"),
    (5, "loudness", "dB"), (6, "loudness variation", "dB"), (14, "pace", "sound onsets per second"),
    (9, "brightness", "log Hz"), (11, "breathiness or harshness", "log flatness"), (4, "share of voiced sound", "share"),
]


def signatures(X, y, speakers, emotions):
    """For each emotion: how far each measurement moves from the same speaker's neutral voice."""
    X = np.asarray(X, dtype=float)
    out = {}
    for e in emotions:
        if e == "neutral":
            continue
        diffs = []
        for s in set(speakers):
            ms = np.array([v == s for v in speakers])
            n, k = ms & (y == "neutral"), ms & (y == e)
            if n.sum() and k.sum():
                diffs.append(X[k].mean(axis=0) - X[n].mean(axis=0))
        if diffs:
            d = np.mean(diffs, axis=0)
            out[e] = {name: round(float(d[i]), 2) for i, name, _ in SIGNATURE}
            out[e]["speakers"] = len(diffs)
    return out


def study(work):
    data = json.load(open(os.path.join(work, "sound_features.json")))
    import csv
    vote = {}
    table = os.path.join(os.path.dirname(work), "data", "summaryTable.csv")
    with open(table, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            vote[r["FileName"]] = r["VoiceVote"]
    for d in data:
        if d["set"] == "english":
            d["emotion"] = psd.CREMA_VOTE.get(vote.get(d["name"], ""))
    data = [d for d in data if d.get("emotion")]
    en = [d for d in data if d["set"] == "english"]
    report = {}

    actor = np.array([int(d["speaker"]) for d in en])
    sent = np.array([d["name"].split("_")[1] for d in en])
    held_sent = {"IEO", "TIE", "IOM", "IWW", "TAI", "MTI"}
    test = (actor % 5 == 0) & np.isin(sent, list(held_sent))
    train = (actor % 5 != 0) & ~np.isin(sent, list(held_sent))
    y = np.array([d["emotion"] for d in en])
    spk = [d["speaker"] for d in en]
    V = np.array([d["voice"] for d in en])
    S = np.array([d["structure"] for d in en])
    sets = {
        "pitch_loudness_rhythm_voice_quality": V[:, :15],
        "plus_timbre_mfcc": V,
        "structure_only": S,
    }
    report["english_unseen_speakers_and_sentences"] = {}
    for name, X in sets.items():
        for norm in (False, True):
            Xn = speaker_normalize(X, spk) if norm else X
            sc, clf = _fit(Xn[train], y[train])
            key = name + (" (each voice compared with itself)" if norm else " (one recording)")
            report["english_unseen_speakers_and_sentences"][key] = _score(sc, clf, Xn[test], y[test], psd.EMOTIONS)
    report["english_split"] = {"train_recordings": int(train.sum()), "test_recordings": int(test.sum()),
                               "test_actors": int(len(set(actor[test]))), "test_sentences": sorted(held_sent)}

    # Other languages: models trained on all English recordings.
    report["other_languages"] = {}
    for lang in ("urdu", "persian"):
        L = [d for d in data if d["set"] == lang]
        ly = np.array([d["emotion"] for d in L])
        labels = [e for e in psd.EMOTIONS if (ly == e).any()]
        lspk = [d["speaker"] for d in L]
        res = {"recordings": len(L), "speakers": len(set(lspk)), "emotions": labels,
               "counts": {e: int((ly == e).sum()) for e in labels}}
        for name in ("pitch_loudness_rhythm_voice_quality", "plus_timbre_mfcc"):
            X = sets[name]
            LX = np.array([d["voice"] for d in L])[:, : X.shape[1]]
            for norm in (False, True):
                Xtr = speaker_normalize(X, spk) if norm else X
                Xte = speaker_normalize(LX, lspk) if norm else LX
                m = np.isin(y, labels)
                sc, clf = _fit(Xtr[m], y[m])
                key = name + (" (each voice compared with itself)" if norm else " (one recording)")
                res[key] = _score(sc, clf, Xte, ly, labels)
        res["signature"] = signatures(np.array([d["voice"] for d in L]), ly, lspk, labels)
        report["other_languages"][lang] = res

    # The emotion sound dictionary: each emotion against the same speaker's neutral voice.
    report["english_signature"] = signatures(V, y, spk, psd.EMOTIONS)
    agree = {}
    for lang in ("urdu", "persian"):
        sig = report["other_languages"][lang]["signature"]
        same, total = 0, 0
        for e, vals in sig.items():
            for _, name, _ in SIGNATURE:
                a, b = report["english_signature"][e][name], vals[name]
                if abs(a) > 1e-9:
                    total += 1
                    same += int(np.sign(a) == np.sign(b))
        agree[lang] = {"same_direction": same, "measurements": total}
    report["signature_agreement"] = agree

    # Animal calls with known meanings, measured the same way and read with a model that only
    # uses measurements that do not depend on how high a species' voice is.
    import speech_to_birdsong_gui as polk
    sc, clf = _fit(speaker_normalize(S, spk), y)
    sc1, clf1 = _fit(S, y)
    family = {
        "aggression": ["dog_growl", "cat_hiss", "rattlesnake_rattle", "red_deer_roar", "dog_bark", "koala_bellow"],
        "alarm": ["chickadee_alarm", "prairiedog_alarm", "vervet_leopard", "vervet_eagle", "vervet_snake", "meerkat_aerial",
                  "japanese_tit_jar", "chicken_aerial", "loon_tremolo", "blue_jay_jeer", "killdeer_alarm", "cardinal_chip"],
        "contact": ["zf_distance", "zf_tet", "wolf_howl", "loon_wail", "horse_whinny", "cow_moo", "macaque_coo",
                    "dolphin_signature", "cat_meow"],
        "courtship_food_territory": ["zf_song", "chickadee_fee_bee", "chicken_food", "mourning_dove_coo", "redwing_song",
                                     "bullfrog_call", "peeper_peep", "cricket_song", "kookaburra_laugh", "howler_howl",
                                     "gibbon_great_call"],
    }
    expected = {"aggression": "anger", "alarm": "fear", "contact": "neutral", "courtship_food_territory": "happy"}
    calls = []
    for e in polk.ANIMAL_REPERTOIRE:
        fam = next((f for f, ids in family.items() if e["id"] in ids), None)
        if fam is None:
            continue
        a = polk.reference_audio(e, psd.SR)
        lo, hi = e["pitch_hz"]
        f = psd.structure_features(a, psd.SR, max(30.0, lo * 0.7), min(psd.SR / 2 * 0.95, hi * 1.3))
        p = dict(zip(clf1.classes_, clf1.predict_proba(sc1.transform([f]))[0]))
        calls.append({"id": e["id"], "name": f"{e['species']}: {e['name']}", "family": fam,
                      "recording": bool(e.get("recording")), "features": f.tolist(),
                      "emotion": max(p, key=p.get), "scores": {k: round(float(v), 3) for k, v in p.items()}})
    hits = sum(c["emotion"] == expected[c["family"]] for c in calls)
    rng = np.random.default_rng(0)
    fams = np.array([c["family"] for c in calls])
    preds = np.array([c["emotion"] for c in calls])
    null = []
    for _ in range(5000):
        pf = rng.permutation(fams)
        null.append(sum(preds[i] == expected[pf[i]] for i in range(len(calls))))
    report["animals"] = {
        "calls": len(calls), "matches_expected": int(hits),
        "expected": expected,
        "p_value_shuffled_families": round(float(np.mean(np.array(null) >= hits)), 4),
        "by_family": {fam: dict(zip(*np.unique(preds[fams == fam], return_counts=True))) for fam in family},
        "calls_detail": [{k: v for k, v in c.items() if k != "features"} for c in calls],
    }
    for fam in report["animals"]["by_family"]:
        report["animals"]["by_family"][fam] = {k: int(v) for k, v in report["animals"]["by_family"][fam].items()}
    # Plain structural comparison: harshness and pitch movement by family, next to the human emotions.
    names = psd.STRUCTURE_FEATURE_NAMES
    fam_means = {fam: {n: round(float(np.mean([c["features"][i] for c in calls if c["family"] == fam])), 2)
                       for i, n in enumerate(names)} for fam in family}
    emo_means = {e: {n: round(float(np.mean(S[y == e, i])), 2) for i, n in enumerate(names)} for e in psd.EMOTIONS}
    report["structure_means"] = {"animal_families": fam_means, "human_emotions": emo_means}
    sc_e, clf_e = _fit(S[train], y[train])
    report["structure_model_english_test"] = _score(sc_e, clf_e, S[test], y[test], psd.EMOTIONS)

    with open(os.path.join(work, "emotion_sound_study.json"), "w") as f:
        json.dump(report, f, indent=1, default=str)
    return report


def calm_vs_stirred(work):
    """Stirred (anger, fear, happy) against calm (neutral, sad), from pitch alone, each voice
    compared with itself, trained on English and tried on the other languages."""
    import csv
    from sklearn.metrics import balanced_accuracy_score

    data = json.load(open(os.path.join(work, "sound_features.json")))
    vote = {}
    with open(os.path.join(os.path.dirname(work), "data", "summaryTable.csv"), newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            vote[r["FileName"]] = r["VoiceVote"]
    for d in data:
        if d["set"] == "english":
            d["emotion"] = psd.CREMA_VOTE.get(vote.get(d["name"], ""))
    data = [d for d in data if d.get("emotion")]
    pitch = [0, 1, 2, 3, 8]
    stirred = {"anger", "fear", "happy"}

    def part(name):
        L = [d for d in data if d["set"] == name]
        X = speaker_normalize(np.array([d["voice"] for d in L])[:, pitch], [d["speaker"] for d in L])
        y = np.array(["stirred" if d["emotion"] in stirred else "calm" for d in L])
        keep = np.array([d["emotion"] != "disgust" for d in L])
        return X[keep], y[keep]

    X, y = part("english")
    sc, clf = _fit(X, y)
    out = {"chance": 0.5}
    for lang in ("urdu", "persian"):
        LX, ly = part(lang)
        out[lang] = round(float(balanced_accuracy_score(ly, clf.predict(sc.transform(LX)))), 3)
    return out


def build_dictionary(work):
    """speech_dictionary/emotion_sound_dictionary.json: what each emotion sounds like, from both studies."""
    s = json.load(open(os.path.join(work, "emotion_sound_study.json")))
    b = json.load(open(os.path.join(work, "birdsong_emotion_study.json")))
    speech = s["english_unseen_speakers_and_sentences"]["plus_timbre_mfcc (one recording)"]
    bird = b["birdsong_polk_setting"]
    bmeans = {f["feature"]: f["means"] for f in b["features_ranked"]}
    bird_keys = ["pitch level", "highest note", "lowest note", "share of rising steps", "share of time sounding",
                 "bursts per second", "average burst length", "loudness variation"]
    animals = s["animals"]
    entries = []
    for e in psd.EMOTIONS:
        entry = {
            "emotion": e,
            "voice_vs_neutral": s["english_signature"].get(e),
            "voice_vs_neutral_persian": s["other_languages"]["persian"]["signature"].get(e),
            "birdsong": {k: bmeans[k][e] for k in bird_keys},
            "birdsong_vs_neutral": {k: round(bmeans[k][e] - bmeans[k]["neutral"], 2) for k in bird_keys},
            "recognised_from_speech": speech["recall_by_emotion"][e],
            "recognised_from_birdsong": bird["recall_by_emotion"][e],
            "animal_calls_read_as_this": [c["name"] for c in animals["calls_detail"] if c["emotion"] == e],
        }
        entries.append(entry)
    calm = calm_vs_stirred(work)
    out = {
        "version": 1,
        "summary": {
            "speech_unseen_speakers_and_sentences": speech["balanced_accuracy"],
            "birdsong_unseen_speakers": bird["balanced_accuracy"],
            "chance_six_emotions": speech["chance"],
            "other_languages": {
                lang: {
                    "one_recording": s["other_languages"][lang]["plus_timbre_mfcc (one recording)"]["balanced_accuracy"],
                    "each_voice_compared_with_itself": s["other_languages"][lang]["plus_timbre_mfcc (each voice compared with itself)"]["balanced_accuracy"],
                    "chance": s["other_languages"][lang]["plus_timbre_mfcc (one recording)"]["chance"],
                    "recordings": s["other_languages"][lang]["recordings"],
                } for lang in ("urdu", "persian")
            },
            "calm_vs_stirred_from_pitch": calm,
            "animals": {"calls": animals["calls"], "matches_expected": animals["matches_expected"],
                        "p_value": animals["p_value_shuffled_families"], "expected": animals["expected"]},
        },
        "entries": entries,
    }
    with open(os.path.join(OUT, "emotion_sound_dictionary.json"), "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps(out["summary"], indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "features":
        features(*sys.argv[2:6])
    elif sys.argv[1] == "dictionary":
        build_dictionary(sys.argv[2])
    else:
        r = study(sys.argv[2])
        print(json.dumps({k: v for k, v in r.items() if k not in ("animals", "structure_means")}, indent=1)[:6000])
        print(json.dumps({k: v for k, v in r["animals"].items() if k != "calls_detail"}, indent=1))
