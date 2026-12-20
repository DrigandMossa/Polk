"""Can emotion be told from Polk's birdsong alone?

Turns every CREMA-D recording into birdsong, measures the birdsong (never the
speech), and checks whether the emotion listeners heard in the voice can be
read back from those measurements, on actors the model never saw.

Usage (from the repository's top folder):
    python tools/birdsong_emotion_study.py features CREMA_DIR SUMMARY_TABLE WORKDIR
    python tools/birdsong_emotion_study.py study WORKDIR
"""
import csv
import glob
import json
import os
import sys
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import polk_speech_dictionary as psd  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "speech_dictionary")


def _one(path):
    try:
        y = psd.load_audio(path)
        out = {}
        # Polk's own setting: three octaves up for every voice.
        t = psd.birdsong_track(y, octave_shift=3.0)
        out["fixed"] = psd.birdsong_emotion_features(psd.render_track(t)).tolist() if t else None
        # The dictionary's setting: each voice moved to the same middle note.
        t = psd.birdsong_track(y, octave_shift=psd.voice_octave_shift(y))
        out["voice"] = psd.birdsong_emotion_features(psd.render_track(t)).tolist() if t else None
        return os.path.basename(path)[:-4], out
    except Exception as e:
        return os.path.basename(path)[:-4], {"error": str(e)}


def features(crema_dir, table, work):
    with open(table, newline="", encoding="utf-8") as f:
        rows = {r["FileName"]: r for r in csv.DictReader(f)}
    files = sorted(glob.glob(os.path.join(crema_dir, "*.wav")))
    with Pool(4) as p:
        res = p.map(_one, files, chunksize=16)
    data = [{"name": n, "vote": rows[n]["VoiceVote"], **o} for n, o in res if n in rows and "error" not in o]
    with open(os.path.join(work, "birdsong_features.json"), "w") as f:
        json.dump(data, f)
    print("birdsong features for", len(data), "recordings")


def _fit(X, y, C=0.5):
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    sc = StandardScaler().fit(X)
    clf = LogisticRegression(max_iter=5000, C=C, class_weight="balanced").fit(sc.transform(X), y)
    return sc, clf


def study(work):
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.feature_selection import f_classif
    from sklearn.metrics import balanced_accuracy_score, confusion_matrix

    data = [d for d in json.load(open(os.path.join(work, "birdsong_features.json")))
            if d["vote"] in psd.CREMA_VOTE and d.get("fixed") and d.get("voice")]
    speech = {d["name"]: d["f"] for d in json.load(open(os.path.join(work, "crema_features.json")))}
    labels = psd.EMOTIONS
    y = np.array([psd.CREMA_VOTE[d["vote"]] for d in data])
    actor = np.array([int(d["name"].split("_")[0]) for d in data])
    test = actor % 5 == 0
    names = psd.BIRDSONG_FEATURE_NAMES
    report = {"recordings": int(len(y)), "test_recordings": int(test.sum()), "test_actors": int(len(set(actor[test]))),
              "chance": round(1 / len(labels), 3), "by_emotion_counts": {e: int((y == e).sum()) for e in labels}}

    def evaluate(X, tag):
        X = np.nan_to_num(np.asarray(X, dtype=float))
        sc, clf = _fit(X[~test], y[~test])
        pred = clf.predict(sc.transform(X[test]))
        rf = RandomForestClassifier(n_estimators=400, min_samples_leaf=3, class_weight="balanced", random_state=0, n_jobs=4).fit(X[~test], y[~test])
        rpred = rf.predict(X[test])
        rng = np.random.default_rng(0)
        shuffled = []
        for _ in range(20):
            yp = rng.permutation(y[~test])
            s2, c2 = _fit(X[~test], yp)
            shuffled.append(balanced_accuracy_score(y[test], c2.predict(s2.transform(X[test]))))
        res = {
            "balanced_accuracy": round(float(balanced_accuracy_score(y[test], pred)), 3),
            "accuracy": round(float((pred == y[test]).mean()), 3),
            "forest_balanced_accuracy": round(float(balanced_accuracy_score(y[test], rpred)), 3),
            "shuffled_labels_mean": round(float(np.mean(shuffled)), 3),
            "shuffled_labels_max": round(float(np.max(shuffled)), 3),
            "recall_by_emotion": {e: round(float((pred[y[test] == e] == e).mean()), 3) for e in labels},
            "confusion": {"rows_true_cols_pred": labels, "matrix": confusion_matrix(y[test], pred, labels=labels).tolist()},
        }
        report[tag] = res
        return X

    Xf = evaluate([d["fixed"] for d in data], "birdsong_polk_setting")
    evaluate([d["voice"] for d in data], "birdsong_dictionary_setting")
    evaluate([speech[d["name"]] for d in data], "speech_for_comparison")

    # Which birdsong measurements carry emotion: how far apart the emotions sit on each one.
    F, p = f_classif(np.nan_to_num(Xf), y)
    means = {n: {e: round(float(np.mean(Xf[y == e, i])), 2) for e in labels} for i, n in enumerate(names)}
    report["features_ranked"] = [
        {"feature": names[i], "F": round(float(F[i]), 1), "p": float(p[i]), "means": means[names[i]]}
        for i in np.argsort(-F)
    ]
    single = []
    for i, n in enumerate(names):
        sc, clf = _fit(Xf[~test][:, [i]], y[~test])
        single.append((n, round(float(balanced_accuracy_score(y[test], clf.predict(sc.transform(Xf[test][:, [i]])))), 3)))
    report["single_feature_balanced_accuracy"] = sorted(single, key=lambda t: -t[1])

    # Two emotions at a time: which pairs the birdsong tells apart best.
    pairs = {}
    for a in range(len(labels)):
        for b in range(a + 1, len(labels)):
            m = (y == labels[a]) | (y == labels[b])
            tr, te = m & ~test, m & test
            sc, clf = _fit(Xf[tr], y[tr])
            pairs[f"{labels[a]} vs {labels[b]}"] = round(float(balanced_accuracy_score(y[te], clf.predict(sc.transform(Xf[te])))), 3)
    report["pairs"] = dict(sorted(pairs.items(), key=lambda kv: -kv[1]))
    with open(os.path.join(work, "birdsong_emotion_study.json"), "w") as f:
        json.dump(report, f, indent=1)

    # The model the program uses: trained on every recording, Polk's own setting.
    sc, clf = _fit(Xf, y)
    model = {
        "labels": list(clf.classes_), "mean": sc.mean_.tolist(), "scale": sc.scale_.tolist(),
        "coef": clf.coef_.tolist(), "intercept": clf.intercept_.tolist(), "features": names,
        "info": {
            "trained_on": "Polk birdsong (three octaves up) of CREMA-D recordings, labelled with the emotion listeners heard in the voice",
            "clips": int(len(y)),
            "held_out_accuracy": report["birdsong_polk_setting"]["balanced_accuracy"],
            "held_out_accuracy_by_emotion": report["birdsong_polk_setting"]["recall_by_emotion"],
            "chance": report["chance"],
        },
    }
    with open(os.path.join(OUT, "birdsong_emotion_model.json"), "w") as f:
        json.dump(model, f)
    print(json.dumps({k: v for k, v in report.items() if k not in ("features_ranked",)}, indent=1))
    print("top features:", [(r["feature"], r["F"]) for r in report["features_ranked"][:8]])


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "features":
        features(*sys.argv[2:5])
    else:
        study(sys.argv[2])
