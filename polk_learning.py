"""Polk Speech Dictionary: learning that keeps going while the program is open.

While the switch is on, the program fetches a few public recordings at a time,
measures them, keeps only the measurements, deletes the audio and retrains its
emotion readings on this computer. Each round is scored on voices and species
the readings did not learn from, and the scores are kept so rounds can be
compared. The switch, the xeno-canto key and the pace are in settings.json in
the program's folder and in the Learning tab.

What it learns from:
- Human voices: CREMA-D recordings (emotion as listeners heard it) and the
  emotions you set on your own recordings in the catalog.
- Animals: xeno-canto recordings tagged by context (alarm call, aggressive
  call, distress call, begging call, call, song), which needs a free API key
  from a xeno-canto account; iNaturalist recordings (no key), labelled when
  the observer's description says what was happening; Freesound sounds (with
  a free Freesound key); and researchers' collections on Zenodo labelled by
  situation and by whether the animal's state was positive or negative. Only
  recordings whose licence allows adaptations are used. See
  polk_animal_sounds.py.
"""
import gzip
import json
import os
import random
import re
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import zlib

import numpy as np

import polk_speech_dictionary as psd

XC_API = "https://xeno-canto.org/api/3/recordings"
ADAPTABLE_LICENCES = ("/by/", "/by-sa/", "/by-nc/", "/by-nc-sa/", "/zero/", "publicdomain")

# Animal contexts and what they stand for. Arousal: how stirred up the animal is.
# Situation: whether the call is given against a threat or in courtship and contact.
CONTEXTS = {
    "alarm call": {"arousal": "stirred", "situation": "threat"},
    "aggressive call": {"arousal": "stirred", "situation": "threat"},
    "distress call": {"arousal": "stirred", "situation": "threat"},
    "begging call": {"arousal": "stirred", "situation": "need"},
    "call": {"arousal": "calm", "situation": "contact"},
    "song": {"arousal": None, "situation": "courtship"},
    "advertisement call": {"arousal": None, "situation": "courtship"},
}
STIRRED_EMOTIONS = ("anger", "fear", "happy")

# The pitch range each kind of animal's xeno-canto recordings are measured in. The recordings that ship with
# the program were measured this way, so new ones have to be too, or the two cannot be compared.
XC_PITCH_RANGES = {"birds": (800.0, 10000.0), "frogs": (100.0, 8000.0), "land mammals": (60.0, 8000.0)}
XC_OTHER_PITCH_RANGE = (300.0, 10000.0)
# Shipped xeno-canto recordings that are not birds or frogs.
XC_SHIPPED_MAMMALS = ("mammals", "Funambulus", "Pteronura", "Lagothrix", "Capreolus")

DEFAULT_SETTINGS = {
    "keep_learning": True,
    "xeno_canto_key": "",
    "freesound_key": "",
    # Animal sounds from iNaturalist (and Freesound, with a key) in each round, kept as clips in the
    # animal library for Compare with animals when animal_library is on.
    "internet_animals_per_round": 4,
    "animal_library": True,
    "animal_library_max": 400,
    "minutes_between_rounds": 10,
    "recordings_per_round": 6,
    # Larger public collections, fetched once each from Zenodo and measured; the audio is then deleted.
    "zenodo_pools": {"ravdess": True},
    "zenodo_pools_done": [],
    "species": [
        "Turdus merula", "Erithacus rubecula", "Parus major", "Cyanistes caeruleus", "Fringilla coelebs",
        "Troglodytes troglodytes", "Sylvia atricapilla", "Phylloscopus collybita", "Turdus philomelos",
        "Poecile atricapillus", "Cardinalis cardinalis", "Turdus migratorius", "Melospiza melodia",
        "Agelaius phoeniceus", "Thryothorus ludovicianus", "Baeolophus bicolor",
    ],
}


def _path(name):
    return os.path.join(psd.user_data_dir(), name)


def load_settings():
    s = dict(DEFAULT_SETTINGS)
    try:
        with open(_path("settings.json"), "r", encoding="utf-8") as f:
            s.update(json.load(f))
    except Exception:
        pass
    return s


def save_settings(s):
    with open(_path("settings.json"), "w", encoding="utf-8") as f:
        json.dump(s, f, indent=1)


# ---------------------------------------------------------------- a small model, trained with numpy alone

class SoftmaxModel:
    """Multinomial logistic regression, trained by gradient descent."""

    def __init__(self, labels=None, mean=None, scale=None, coef=None, intercept=None):
        self.labels, self.mean, self.scale, self.coef, self.intercept = labels, mean, scale, coef, intercept

    def fit(self, X, y, l2=1.0, steps=600, lr=0.1, balanced=True, groups=None, group_cap=None):
        X = np.asarray(X, dtype=float)
        self.labels = sorted(set(y))
        k = len(self.labels)
        yi = np.array([self.labels.index(v) for v in y])
        self.mean = X.mean(axis=0)
        self.scale = X.std(axis=0) + 1e-6
        Z = (X - self.mean) / self.scale
        n, d = Z.shape
        Y = np.zeros((n, k))
        Y[np.arange(n), yi] = 1
        w = np.ones(n)
        if groups is not None and group_cap:
            # Each group (species) counts as at most group_cap recordings, so one well-recorded
            # species cannot drown out the rest.
            _, inv, cnt = np.unique(np.asarray(groups, dtype=str), return_inverse=True, return_counts=True)
            w = np.minimum(1.0, group_cap / cnt)[inv]
        if balanced:
            totals = np.array([w[yi == c].sum() for c in range(k)])
            w = w * (w.sum() / (k * np.maximum(totals, 1e-9)))[yi]
        W = np.zeros((k, d))
        b = np.zeros(k)
        mW, vW, mb, vb = np.zeros_like(W), np.zeros_like(W), np.zeros_like(b), np.zeros_like(b)
        for t in range(1, steps + 1):
            L = Z @ W.T + b
            L -= L.max(axis=1, keepdims=True)
            P = np.exp(L)
            P /= P.sum(axis=1, keepdims=True)
            G = (P - Y) * w[:, None] / w.sum()
            gW = G.T @ Z + l2 * W / n
            gb = G.sum(axis=0)
            for g, m, v in ((gW, mW, vW), (gb, mb, vb)):
                m *= 0.9
                m += 0.1 * g
                v *= 0.999
                v += 0.001 * g * g
            W -= lr * (mW / (1 - 0.9 ** t)) / (np.sqrt(vW / (1 - 0.999 ** t)) + 1e-8)
            b -= lr * (mb / (1 - 0.9 ** t)) / (np.sqrt(vb / (1 - 0.999 ** t)) + 1e-8)
        self.coef, self.intercept = W, b
        return self

    def proba(self, X):
        Z = (np.atleast_2d(np.asarray(X, dtype=float)) - self.mean) / self.scale
        L = Z @ self.coef.T + self.intercept
        L -= L.max(axis=1, keepdims=True)
        P = np.exp(L)
        return P / P.sum(axis=1, keepdims=True)

    def predict(self, X):
        return [self.labels[i] for i in np.argmax(self.proba(X), axis=1)]

    def to_json(self):
        return {"labels": self.labels, "mean": np.asarray(self.mean).tolist(), "scale": np.asarray(self.scale).tolist(),
                "coef": np.asarray(self.coef).tolist(), "intercept": np.asarray(self.intercept).tolist()}

    @classmethod
    def from_json(cls, d):
        return cls(d["labels"], np.asarray(d["mean"]), np.asarray(d["scale"]), np.asarray(d["coef"]), np.asarray(d["intercept"]))


def balanced_accuracy(y_true, y_pred):
    labels = sorted(set(y_true))
    recalls = [np.mean([p == l for t, p in zip(y_true, y_pred) if t == l]) for l in labels]
    return float(np.mean(recalls)) if recalls else 0.0


def voice_emotion_features(y, sr, model):
    """The measurements the six-emotion voice reading learned from: the 54 voice ones, with the
    fuller 87 after them when the reading was trained on both."""
    vf = np.asarray(psd.emotion_features(y))
    if len(model.mean) == len(vf):
        return vf
    return np.concatenate([vf, general_features(y, sr)])


def voice_arousal_features(y, sr, model):
    """The measurements the voice calm-or-stirred reading learned from (the 14 structure ones, the
    fuller 87, or the 54 voice ones with the 87), and the names they are kept under in the learned
    recordings, for record_vector()."""
    f = np.asarray(psd.structure_features(y, sr))
    if len(model.mean) == len(f):
        return f, "structure"
    g = np.array(general_features(y, sr))
    if len(model.mean) == len(g):
        return g, "general"
    return np.concatenate([np.asarray(psd.emotion_features(y)), g]), "voice+general"


def record_vector(r, field):
    """A learned recording's measurements under a name from voice_arousal_features(), or None."""
    parts = [r.get(k) for k in field.split("+")]
    if any(not p for p in parts):
        return None
    return [v for p in parts for v in p]


def general_features(y, sr):
    """The fuller set of 87 sound measurements (the ones Identify uses). The situation reading
    learns from these; calm or stirred and positive or negative learn from the 14 structure ones."""
    import polk_identify
    return [round(float(v), 4) for v in polk_identify.general_features(y, sr)]


def pitch_range_of(rec):
    """The pitch range a learned xeno-canto recording was measured in; None for the other sources."""
    if rec.get("source", "xeno-canto") != "xeno-canto":
        return None
    if rec.get("pitch_range"):
        return tuple(rec["pitch_range"])
    if not str(rec.get("id", "")).startswith("XC"):
        return XC_OTHER_PITCH_RANGE  # learned on this computer before the range was kept
    if rec["type"] in ("distress call", "advertisement call"):
        return XC_PITCH_RANGES["frogs"]
    if rec["species"].split()[0] in XC_SHIPPED_MAMMALS:
        return XC_PITCH_RANGES["land mammals"]
    return XC_PITCH_RANGES["birds"]


def group_normalize(X, groups):
    """Each voice or species compared with itself: every measurement minus that group's
    average, divided by its spread. Groups with one recording keep the overall scale."""
    X = np.asarray(X, dtype=float)
    out = (X - X.mean(axis=0)) / (X.std(axis=0) + 1e-6)
    groups = np.asarray(groups)
    for g in set(groups.tolist()):
        m = groups == g
        if m.sum() >= 3:
            out[m] = (X[m] - X[m].mean(axis=0)) / (X[m].std(axis=0) + 1e-6)
    return out


# ---------------------------------------------------------------- what has been learned

def recording_key(rid):
    """One name for a recording however its id was written. The same xeno-canto recording is "XC123" in the
    measurements that ship with the program, "123" when learned here and "xc_123" in the animal library."""
    m = re.fullmatch(r"(?:XC|xc_)?(\d+)", str(rid))
    return "XC" + m.group(1) if m else str(rid)


class Store:
    """Measurements learned so far: shipped with the program, then added on this computer."""

    def __init__(self):
        self.path = _path("learned_measurements.json.gz")
        self.shipped = {"human": [], "animal": []}
        p = psd.bundled_path("learned_measurements.json.gz")
        if os.path.isfile(p):
            with gzip.open(p, "rt", encoding="utf-8") as f:
                self.shipped = json.load(f)
        self.local = {"human": [], "animal": []}
        if os.path.isfile(self.path):
            try:
                with gzip.open(self.path, "rt", encoding="utf-8") as f:
                    self.local = json.load(f)
            except Exception:
                pass
        self.lock = threading.Lock()

    def all(self, kind):
        """Everything learned, each recording once: one learned here that also ships with the program
        counts as the shipped one, and of one learned here twice the latest counts."""
        shipped = self.shipped.get(kind, [])
        have = {recording_key(r["id"]) for r in shipped}
        local = {}
        for r in list(self.local.get(kind, [])):
            k = recording_key(r["id"])
            if k not in have:
                local[k] = r
        return shipped + list(local.values())

    def ids(self, kind):
        """The recordings already learned, as recording_key() names."""
        return {recording_key(r["id"]) for r in self.all(kind)}

    def add(self, kind, rec):
        with self.lock:
            self.local.setdefault(kind, []).append(rec)

    def save(self):
        with self.lock:
            tmp = self.path + ".tmp"
            with gzip.open(tmp, "wt", encoding="utf-8") as f:
                json.dump(self.local, f)
            os.replace(tmp, self.path)


def history():
    try:
        with open(_path("learning_history.json"), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _add_history(entry):
    h = history()
    h.append(entry)
    with open(_path("learning_history.json"), "w", encoding="utf-8") as f:
        json.dump(h[-500:], f, indent=1)


# ---------------------------------------------------------------- training and scoring

def train_and_score(store):
    """Retrains the readings on everything learned and scores them on held-out voices and species."""
    result = {"time": time.strftime("%Y-%m-%d %H:%M"), "human_recordings": 0, "animal_recordings": 0}
    models = {}
    H = [r for r in store.all("human") if r.get("emotion") in psd.EMOTIONS]
    # The six emotions learn from the 54 voice measurements together with the fuller 87,
    # when nearly every voice recording has both.
    gw = next((len(r["general"]) for r in H if r.get("general")), 0)
    if gw and sum(len(r.get("general") or []) == gw for r in H) >= 0.9 * len(H):
        H = [r for r in H if len(r.get("general") or []) == gw]
        both = True
    else:
        both = False
    if len(H) >= 60:
        X = np.array([r["voice"] + r["general"] if both else r["voice"] for r in H])
        y = [r["emotion"] for r in H]
        g = [r["speaker"] for r in H]
        test = np.array([zlib.crc32(str(s).encode()) % 5 == 0 for s in g])
        m = SoftmaxModel().fit(X[~test], [v for v, t in zip(y, test) if not t])
        result["human_emotion_accuracy"] = round(balanced_accuracy([v for v, t in zip(y, test) if t], m.predict(X[test])), 3)
        models["human_emotion"] = SoftmaxModel().fit(X, y).to_json()
        # Calm or stirred learns from the 54 voice measurements and the fuller 87, each voice compared
        # with itself, when nearly every voice recording has them; otherwise from the 14 structure ones.
        width = next((len(r["general"]) for r in H if r.get("general")), 0)
        has = np.array([bool(width) and len(r.get("general") or []) == width for r in H])
        use_general = has.sum() >= 0.9 * len(H)
        if use_general:
            vw = len(H[0]["voice"])
            F = np.array([r["voice"] + r["general"] if h else [0.0] * (vw + width) for r, h in zip(H, has)])
            Z = np.zeros_like(F)
            Z[has] = group_normalize(F[has], [s for s, h in zip(g, has) if h])
        else:
            has = np.ones(len(H), dtype=bool)
            Z = group_normalize(np.array([r["structure"] for r in H]), g)
        ya = ["stirred" if v in STIRRED_EMOTIONS else "calm" for v in y]
        keep = np.array([v != "disgust" for v in y]) & has
        m = SoftmaxModel().fit(Z[keep & ~test], [a for a, k, t in zip(ya, keep, test) if k and not t])
        result["human_calm_vs_stirred_accuracy"] = round(balanced_accuracy(
            [a for a, k, t in zip(ya, keep, test) if k and t], m.predict(Z[keep & test])), 3)
        models["human_arousal"] = SoftmaxModel().fit(Z[keep], [a for a, k in zip(ya, keep) if k]).to_json()
        result["human_recordings"] = len(H)
    A = store.all("animal")
    result["animal_recordings"] = len(A)
    result["animal_species"] = len({r["species"] for r in A})
    if len(A) >= 30:
        S = np.array([r["structure"] for r in A])
        species = sorted({r["species"] for r in A})
        sp_all = [r["species"] for r in A]

        has_general = [bool(r.get("general")) for r in A]
        width = next((len(r["general"]) for r in A if r.get("general")), 1)
        G = np.array([r["general"] if r.get("general") and len(r["general"]) == width else [0.0] * width for r in A])
        has_general = [h and len(r["general"]) == width for h, r in zip(has_general, A)]

        def normalized(leave_out=(), general=False):
            """Every call compared with the other calls of its species, leaving out the sources a reading
            does not use, so those sources cannot shift that reading."""
            keep = [i for i, r in enumerate(A) if r.get("source") not in leave_out and (has_general[i] or not general)]
            F = G if general else S
            Xn = np.zeros_like(F)
            Xn[keep] = group_normalize(F[keep], [sp_all[i] for i in keep])
            return Xn
        for key, name in (("arousal", "animal_calm_vs_stirred"), ("situation", "animal_situation")):
            # CatMeows situations (brushed, waiting for food, alone) do not line up with the call types
            # and made the readings worse on unseen species, so they are left out of these two.
            # iNaturalist calls are labelled from their observers' own notes: they make the calm-or-stirred
            # reading better on unseen species but the situation reading worse, so they train calm or stirred only.
            idx = [i for i, r in enumerate(A) if CONTEXTS.get(r["type"], {}).get(key) and r.get("source") != "catmeows"
                   and not (key == "situation" and r.get("source") == "inaturalist")]
            # The situation reading learns from the fuller 87 measurements, which tell situations apart
            # better on unseen species; calm or stirred does better with the 14.
            general = key == "situation" and sum(has_general[i] for i in idx) >= 30
            if general:
                idx = [i for i in idx if has_general[i]]
            if len(idx) < 30:
                continue
            labels = [CONTEXTS[A[i]["type"]][key] for i in idx]
            if len(set(labels)) < 2:
                continue
            X = normalized(("inaturalist",) if key == "situation" else (), general)

            def weigh(rows):
                # The situation reading counts each species as at most 10 calls.
                return {"groups": [A[i]["species"] for i in rows], "group_cap": 10} if key == "situation" else {}
            # Score on whole species held out, a fifth at a time, so no species is both learned and tested.
            preds, truth = [], []
            for fold in range(5):
                # Folds by a stable hash of the species name, so species with no label here do not move them.
                held = {s for s in species if zlib.crc32(str(s).encode()) % 5 == fold}
                tr = [k for k, i in enumerate(idx) if A[i]["species"] not in held]
                te = [k for k, i in enumerate(idx) if A[i]["species"] in held]
                if not te or len({labels[k] for k in tr}) < 2:
                    continue
                m = SoftmaxModel().fit(X[[idx[k] for k in tr]], [labels[k] for k in tr], **weigh([idx[k] for k in tr]))
                preds += m.predict(X[[idx[k] for k in te]])
                truth += [labels[k] for k in te]
            if truth:
                result[name + "_accuracy"] = round(balanced_accuracy(truth, preds), 3)
                result[name + "_chance"] = round(1 / len(set(labels)), 3)
            models[name] = SoftmaxModel().fit(X[idx], labels, **weigh(idx)).to_json()
        # Positive or negative state, from calls labelled by situation (researchers' collections and yours).
        idx = [i for i, r in enumerate(A) if r.get("valence") in ("positive", "negative")]
        labels = [A[i]["valence"] for i in idx]
        if len(idx) >= 30 and len(set(labels)) == 2:
            X = normalized(("inaturalist",))
            vsp = sorted({A[i]["species"] for i in idx})
            folds = len(vsp) if len(vsp) <= 10 else 5
            preds, truth = [], []
            for fold in range(folds):
                held = {s for j, s in enumerate(vsp) if j % folds == fold}
                tr = [k for k, i in enumerate(idx) if A[i]["species"] not in held]
                te = [k for k, i in enumerate(idx) if A[i]["species"] in held]
                if not te or len({labels[k] for k in tr}) < 2:
                    continue
                m = SoftmaxModel().fit(X[[idx[k] for k in tr]], [labels[k] for k in tr])
                preds += m.predict(X[[idx[k] for k in te]])
                truth += [labels[k] for k in te]
            if truth:
                result["animal_valence_accuracy"] = round(balanced_accuracy(truth, preds), 3)
                result["animal_valence_chance"] = 0.5
            models["animal_valence"] = SoftmaxModel().fit(X[idx], labels).to_json()
            result["animal_valence_species"] = len(vsp)
    if models:
        with open(_path("learned_models.json"), "w", encoding="utf-8") as f:
            json.dump(models, f)
    return result


def learned_models():
    """The readings: those that ship with the program, replaced by any retrained on this computer."""
    models, where = {}, None
    for p in (psd.bundled_path("learned_models.json"), _path("learned_models.json")):
        if os.path.isfile(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    for k, v in json.load(f).items():
                        if isinstance(v, dict) and "coef" in v:
                            models[k] = SoftmaxModel.from_json(v)
                where = p
            except Exception:
                continue
    return models, where


def read_animal(y, sr, store=None, species=None, fmin=300.0, fmax=10000.0):
    """How stirred an animal sounds and what kind of situation its call fits, from the
    birdsong-free measurements. Comparing with other recordings of the same species
    makes it much more reliable; without them the reading is rough."""
    models, _ = learned_models()
    animals = store.all("animal") if store else []

    def compared(field, f):
        ref = [r[field] for r in animals if r.get(field) and species and r["species"] == species]
        if len(ref) >= 3:
            R = np.array(ref)
            return (f - R.mean(axis=0)) / (R.std(axis=0) + 1e-6), f"compared with {len(ref)} recordings of {species}"
        allr = [r[field] for r in animals if r.get(field)]
        if allr:
            R = np.array(allr)
            return (f - R.mean(axis=0)) / (R.std(axis=0) + 1e-6), "compared with all animals learned so far (rough)"
        return f, "compared with all animals learned so far (rough)"
    # Measure the call in the pitch range most of its species' recordings were measured in, and compare
    # it with those recordings only.
    ranges = {}
    for r in animals:
        if species and r["species"] == species and r.get("structure"):
            ranges.setdefault(pitch_range_of(r) or (fmin, fmax), []).append(r["structure"])
    best = max(ranges, key=lambda k: len(ranges[k])) if ranges else None
    if best and len(ranges[best]) >= 3:
        R = np.array(ranges[best])
        z = (psd.structure_features(y, sr, *best) - R.mean(axis=0)) / (R.std(axis=0) + 1e-6)
        basis = f"compared with {len(R)} recordings of {species}"
    else:
        z, basis = compared("structure", psd.structure_features(y, sr, fmin, fmax))
    zg = None
    out = {"basis": basis}
    for key in ("animal_calm_vs_stirred", "animal_situation", "animal_valence"):
        if key in models:
            if len(models[key].mean) != len(z):
                if zg is None:
                    zg, _ = compared("general", np.array(general_features(y, sr)))
                p = models[key].proba(zg)[0]
                out[key] = {lab: round(float(v), 3) for lab, v in zip(models[key].labels, p)}
                continue
            p = models[key].proba(z)[0]
            out[key] = {lab: round(float(v), 3) for lab, v in zip(models[key].labels, p)}
    return out


# ---------------------------------------------------------------- fetching

def _get(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": psd.USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def xeno_canto_search(key, species, call_type, page=1):
    q = f'sp:"{species}" type:"{call_type}"'
    url = XC_API + "?" + urllib.parse.urlencode({"query": q, "key": key, "per_page": 50, "page": page})
    return json.loads(_get(url).decode("utf-8")).get("recordings", [])


def _secs(length):
    try:
        m, s = str(length).split(":")[-2:]
        return int(m) * 60 + int(s)
    except Exception:
        return 9999


ZENODO_POOLS = {
    # RAVDESS: 24 actors, English, emotion in the file name (CC BY-NC-SA 4.0).
    "ravdess": {"record": "1188976", "file": "Audio_Speech_Actors_01-24.zip", "kind": "human"},
}
RAVDESS_EMOTION = {"01": "neutral", "02": "neutral", "03": "happy", "04": "sad", "05": "anger", "06": "fear", "07": "disgust"}
CATMEOWS_CONTEXT = {"B": "call", "F": "begging call", "I": "distress call"}  # brushing, waiting for food, isolation


def _zenodo_files(pool):
    try:
        rec = json.loads(_get("https://zenodo.org/api/records/" + pool["record"]).decode("utf-8"))
    except Exception:
        q = urllib.parse.urlencode({"q": "conceptrecid:" + pool.get("concept", pool["record"])})
        hits = json.loads(_get("https://zenodo.org/api/records?" + q).decode("utf-8"))["hits"]["hits"]
        rec = hits[0]
    files = rec.get("files") or []
    out = []
    for f in files:
        name = f.get("key") or f.get("filename") or ""
        link = (f.get("links") or {}).get("self") or (f.get("links") or {}).get("content")
        if name.endswith(pool["file"]) and link:
            out.append((name, link))
    return out


def learn_zenodo_pool(store, name, stop=None):
    """Fetches one Zenodo collection, measures every recording in it, then deletes it."""
    import zipfile
    import librosa
    pool = ZENODO_POOLS[name]
    added = 0
    known = store.ids(pool["kind"])
    for fname, link in _zenodo_files(pool):
        tmp = os.path.join(tempfile.gettempdir(), "polk_learn_" + os.path.basename(fname))
        try:
            req = urllib.request.Request(link, headers={"User-Agent": psd.USER_AGENT})
            with urllib.request.urlopen(req, timeout=600) as r, open(tmp, "wb") as f:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
            with zipfile.ZipFile(tmp) as z:
                for member in z.namelist():
                    if stop and stop.is_set():
                        break
                    base = os.path.basename(member)
                    if not base.lower().endswith(".wav"):
                        continue
                    rid = f"{name}_{base[:-4]}"
                    if rid in known:
                        continue
                    wav = os.path.join(tempfile.gettempdir(), "polk_learn_member.wav")
                    with open(wav, "wb") as out:
                        out.write(z.read(member))
                    try:
                        if name == "ravdess":
                            parts = base[:-4].split("-")
                            emo = RAVDESS_EMOTION.get(parts[2]) if len(parts) == 7 else None
                            if not emo:
                                continue
                            y = psd.load_audio(wav)
                            store.add("human", {"id": rid, "source": "ravdess", "speaker": "ravdess_" + parts[6], "emotion": emo,
                                                "voice": psd.emotion_features(y).tolist(), "structure": psd.structure_features(y).tolist(),
                                                "general": general_features(y, psd.SR)})
                        else:
                            ctype = CATMEOWS_CONTEXT.get(base[:1].upper())
                            if not ctype:
                                continue
                            y, _ = librosa.load(wav, sr=32000, mono=True)
                            store.add("animal", {"id": rid, "species": "Felis catus", "type": ctype, "source": "catmeows",
                                                 "structure": psd.structure_features(y, 32000, 150.0, 3000.0).tolist()})
                        added += 1
                    finally:
                        if os.path.exists(wav):
                            os.remove(wav)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    return added


def learn_round(store, settings, catalog=None, stop=None, progress=None):
    """One round: a few new recordings, measured and then deleted, then the readings retrained."""
    added = {"human": 0, "animal": 0}
    rng = random.Random()
    n = int(settings.get("recordings_per_round", 6))
    known = store.ids("human")
    # Human voices: CREMA-D recordings not yet learned on this computer.
    try:
        rows = psd._crema_table(os.path.join(psd.user_data_dir(), "downloads"))
        rng.shuffle(rows)
        for row in rows:
            if added["human"] >= n or (stop and stop.is_set()):
                break
            sid = "crema_" + row["FileName"]
            if sid in known or row.get("VoiceVote") not in psd.CREMA_VOTE:
                continue
            path = os.path.join(tempfile.gettempdir(), "polk_learn_" + row["FileName"] + ".wav")
            try:
                psd._download(psd.CREMA_URL.format(name=row["FileName"]), path)
                y = psd.load_audio(path)
                store.add("human", {"id": sid, "source": "crema-d", "speaker": row["FileName"].split("_")[0],
                                    "emotion": psd.CREMA_VOTE[row["VoiceVote"]],
                                    "voice": psd.emotion_features(y).tolist(),
                                    "structure": psd.structure_features(y).tolist(),
                                    "general": general_features(y, psd.SR)})
                added["human"] += 1
            finally:
                if os.path.exists(path):
                    os.remove(path)
    except Exception:
        pass
    # Your own recordings with an emotion you set in the catalog.
    if catalog is not None:
        for s in catalog.own:
            if s.get("my_emotion") in psd.EMOTIONS and ("mine_" + s["id"]) not in known and s.get("file") and os.path.isfile(s["file"]):
                try:
                    y = psd.load_audio(s["file"])
                    store.add("human", {"id": "mine_" + s["id"], "source": "my recordings", "speaker": "me",
                                        "emotion": s["my_emotion"], "voice": psd.emotion_features(y).tolist(),
                                        "structure": psd.structure_features(y).tolist(),
                                        "general": general_features(y, psd.SR)})
                    added["human"] += 1
                except Exception:
                    continue
    # Animals: xeno-canto, only with a key.
    key = (settings.get("xeno_canto_key") or "").strip()
    if key:
        known_a = store.ids("animal")
        tries = 0
        while added["animal"] < n and tries < 6 and not (stop and stop.is_set()):
            tries += 1
            sp = rng.choice(settings.get("species") or DEFAULT_SETTINGS["species"])
            ctype = rng.choice(["alarm call", "call", "song", "aggressive call", "begging call"])
            try:
                recs = xeno_canto_search(key, sp, ctype)
            except Exception:
                break
            rng.shuffle(recs)
            for r in recs:
                if added["animal"] >= n:
                    break
                if r.get("type") != ctype or recording_key(r.get("id")) in known_a or _secs(r.get("length")) > 180:
                    continue
                if not any(t in (r.get("lic") or "") for t in ADAPTABLE_LICENCES):
                    continue
                path = os.path.join(tempfile.gettempdir(), f"polk_learn_XC{r['id']}.mp3")
                try:
                    with open(path, "wb") as f:
                        f.write(_get(r["file"], timeout=120))
                    import librosa
                    y, _ = librosa.load(path, sr=32000, mono=True, duration=30.0)
                    pitch_range = XC_PITCH_RANGES.get(r.get("grp"), XC_OTHER_PITCH_RANGE)
                    store.add("animal", {"id": r["id"], "species": f"{r.get('gen', '')} {r.get('sp', '')}".strip() or sp,
                                         "type": ctype, "lic": r.get("lic"), "rec": r.get("rec"),
                                         "pitch_range": list(pitch_range),
                                         "structure": psd.structure_features(y, 32000, *pitch_range).tolist(),
                                         "general": general_features(y, 32000)})
                    known_a.add(recording_key(r["id"]))
                    added["animal"] += 1
                except Exception:
                    continue
                finally:
                    if os.path.exists(path):
                        os.remove(path)
                time.sleep(1.0)
    # Animal sounds from iNaturalist (no key) and Freesound (with a key); clips go to the animal library.
    per = int(settings.get("internet_animals_per_round", 4))
    if per > 0 and not (stop and stop.is_set()):
        try:
            import polk_animal_sounds as pas
            counts = pas.gather(settings, n=per, sources=("inaturalist", "freesound"), store=store,
                                library=bool(settings.get("animal_library", True)), stop=stop)
            added["animal"] += sum(counts.values())
        except Exception as e:
            added.setdefault("errors", []).append(f"animal sounds: {e}")
    # One larger collection per round, until each has been learned once.
    pools = settings.get("zenodo_pools") or {}
    done = set(settings.get("zenodo_pools_done") or [])
    shipped = {r.get("source") for kind in ("human", "animal") for r in store.shipped.get(kind, [])}
    for name, on in pools.items():
        if name in shipped:
            continue  # already measured and shipped with the program
        if on and name in ZENODO_POOLS and name not in done and not (stop and stop.is_set()):
            try:
                n_added = learn_zenodo_pool(store, name, stop)
                added[ZENODO_POOLS[name]["kind"]] += n_added
                if not (stop and stop.is_set()):
                    s2 = load_settings()
                    s2["zenodo_pools_done"] = sorted(set(s2.get("zenodo_pools_done") or []) | {name})
                    save_settings(s2)
            except Exception as e:
                added.setdefault("errors", []).append(f"{name}: {e}")
            break
    store.save()
    result = train_and_score(store)
    result["added"] = added
    _add_history(result)
    return result


class Learner(threading.Thread):
    """Runs learning rounds in the background while the switch is on."""

    def __init__(self, catalog=None, on_round=None):
        super().__init__(daemon=True)
        self.store = Store()
        self.catalog = catalog
        self.on_round = on_round
        self.stop_event = threading.Event()
        self.wake = threading.Event()
        self.busy = False

    def run(self):
        self.wake.wait(20)  # let the window open first
        while not self.stop_event.is_set():
            s = load_settings()
            if s.get("keep_learning"):
                self.run_round(s)
            self.wake.clear()
            self.wake.wait(max(1, int(s.get("minutes_between_rounds", 10))) * 60)

    def run_round(self, s=None):
        if self.busy:
            return None
        self.busy = True
        try:
            r = learn_round(self.store, s or load_settings(), self.catalog, self.stop_event)
        except Exception as e:
            r = {"time": time.strftime("%Y-%m-%d %H:%M"), "error": str(e)}
        finally:
            self.busy = False
        if self.on_round:
            self.on_round(r)
        return r

    def stop(self):
        self.stop_event.set()
        self.wake.set()
