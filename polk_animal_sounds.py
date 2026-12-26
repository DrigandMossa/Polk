"""Polk Speech Dictionary: animal sounds from the internet.

The program fetches openly licensed animal recordings and uses them in two ways:

- Compare with animals: a short clip of each recording is kept in an animal
  library on this computer, and Polk's comparison window matches your
  birdsong against these recordings as well as its own animal calls.
- Learning: each recording is measured, and the measurements train the
  animal readings (calm or stirred, the situation a call fits, and whether
  the animal's state is positive or negative).

Where the recordings come from:
- iNaturalist (no key needed): recordings people uploaded with their
  observations, under Creative Commons licences or CC0. When the observer's
  own description says what was happening (an alarm call, a fight, begging),
  that becomes the recording's label and meaning.
- xeno-canto (needs your free API key): bird, frog, insect and mammal
  recordings tagged by call type.
- Freesound (needs your free API key): animal sounds tagged by the people who
  recorded them.
- Zenodo, on request: researchers' collections labelled by what was
  happening (farm animals separated or reunited, waiting for food, fighting;
  cats brushed, waiting for food or alone). Its measurements already come with
  the program; the request downloads examples of each situation for the
  library.

Only recordings whose licence allows adaptation are used, and every clip
keeps its credit, licence and link. The library is in the program's folder in
your user profile (animal_library) and can be emptied at any time.
"""
import io
import json
import os
import random
import re
import tempfile
import time
import urllib.parse
import urllib.request

import numpy as np

import polk_speech_dictionary as psd

SR = 22050
CLIP_SECONDS = 8.0
DEFAULT_LIBRARY_MAX = 400
INAT_API = "https://api.inaturalist.org/v1/observations"
INAT_LICENCES = "cc0,cc-by,cc-by-nc,cc-by-sa,cc-by-nc-sa"
# Formats the program can read without extra software (iNaturalist's .m4a files are skipped).
READABLE_TYPES = ("audio/mpeg", "audio/mp3", "audio/x-wav", "audio/wav", "audio/wave", "audio/ogg", "audio/flac", "audio/x-flac")
INAT_GROUPS = ("Aves", "Mammalia", "Amphibia", "Insecta", "Reptilia")
FREESOUND_API = "https://freesound.org/apiv2/search/text/"
FREESOUND_LICENCES = 'license:("Creative Commons 0" OR "Attribution" OR "Attribution NonCommercial")'
FREESOUND_QUERIES = [
    ("dog growl", "Dog", "Canis familiaris"), ("dog whine", "Dog", "Canis familiaris"), ("dog bark", "Dog", "Canis familiaris"),
    ("cat purr", "Cat", "Felis catus"), ("cat hiss", "Cat", "Felis catus"), ("cat meow", "Cat", "Felis catus"),
    ("horse whinny", "Horse", "Equus caballus"), ("cow moo", "Cow", "Bos taurus"), ("goat bleat", "Goat", "Capra hircus"),
    ("sheep bleat", "Sheep", "Ovis aries"), ("pig grunt", "Pig", "Sus scrofa domesticus"), ("rooster crow", "Chicken", "Gallus gallus"),
    ("hen cluck", "Chicken", "Gallus gallus"), ("crow alarm call", "Crow", "Corvus"), ("bird alarm call", "Bird", "Aves"),
    ("owl hoot", "Owl", "Strigiformes"), ("frog croak", "Frog", "Anura"), ("squirrel alarm", "Squirrel", "Sciuridae"),
]

# What each kind of call stands for, shown as the meaning in the comparison window.
CONTEXT_MEANINGS = {
    "alarm call": "Alarm: warns others that a predator or danger is near.",
    "aggressive call": "Aggression: threatens or fights a rival or intruder.",
    "distress call": "Distress: the animal is caught, hurt, trapped or left alone.",
    "begging call": "Begging: a young animal (or a hungry one) asking to be fed.",
    "call": "Contact: a calm call that keeps in touch with its group or mate.",
    "song": "Song: claims a territory or courts a mate.",
    "mating call": "Courtship: calls to attract or court a mate.",
}
# Words in an observer's description or a sound's tags, and the kind of call they name.
CONTEXT_WORDS = [
    (r"\balarm", "alarm call"), (r"\bmobbing\b", "alarm call"),
    (r"\baggress|\bgrowl|\bsnarl|\bhiss(es|ing)?\b|\bfight(ing)?\b|\bterritorial dispute", "aggressive call"),
    (r"\bdistress|\btrapped\b|\binjured\b", "distress call"),
    (r"\bbegging\b|\bbeg(s)?\b|\bfeeding (the )?(chicks|young|babies|nestlings)", "begging call"),
    (r"\bcontact call|\bpurr(s|ing)?\b", "call"),
    (r"\bsong\b|\bsinging\b", "song"),
    (r"\bmating call|\bcourtship|\bcourting\b", "mating call"),
]


# ---------------------------------------------------------------- the library on this computer

def library_dir():
    d = os.path.join(psd.user_data_dir(), "animal_library")
    os.makedirs(d, exist_ok=True)
    return d


def load_library():
    try:
        with open(os.path.join(library_dir(), "library.json"), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def save_library(entries):
    p = os.path.join(library_dir(), "library.json")
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(entries, f, indent=1)
    os.replace(p + ".tmp", p)


def library_summary():
    lib = load_library()
    sources = sorted({e.get("source", "") for e in lib})
    return {"recordings": len(lib), "with_meaning": sum(1 for e in lib if e.get("meaning")),
            "species": len({e.get("scientific") for e in lib}), "sources": sources}


def clear_library():
    d = library_dir()
    for e in load_library():
        try:
            os.remove(os.path.join(d, e["file"]))
        except OSError:
            pass
    save_library([])


def label_from_text(text):
    """The kind of call that a description or a list of tags names, when it names exactly one
    and does not question it ("distress?" is left unlabelled)."""
    t = " " + (text or "").lower() + " "
    found = set()
    for pattern, ctype in CONTEXT_WORDS:
        for m in re.finditer(pattern, t):
            if "?" in t[m.end():m.end() + 12]:
                return None
            found.add(ctype)
    return found.pop() if len(found) == 1 else None


def _loudest_clip(y, sr, seconds=CLIP_SECONDS):
    n = int(seconds * sr)
    if len(y) <= n:
        return y
    hop = sr // 4
    rms = np.array([np.sqrt(np.mean(y[i:i + hop] ** 2)) for i in range(0, len(y) - hop, hop)])
    win = max(1, n // hop)
    energy = np.convolve(rms, np.ones(win), mode="valid")
    start = int(np.argmax(energy)) * hop
    return y[start:start + n]


def _pitch_range(y, sr):
    """Where most of the energy sits, for Polk's library entry."""
    import librosa
    c = librosa.feature.spectral_centroid(y=y, sr=sr)[0]
    c = c[c > 0]
    if len(c) == 0:
        return (500.0, 4000.0)
    return (float(np.percentile(c, 10)), float(np.percentile(c, 90)))


def add_to_library(y, sr, meta, settings=None):
    """Keeps a clip of a recording in the library. Returns the entry, or None when it is full
    or already there."""
    import soundfile as sf
    lib = load_library()
    if any(e["id"] == meta["id"] for e in lib):
        return None
    limit = int((settings or {}).get("animal_library_max", DEFAULT_LIBRARY_MAX))
    if len(lib) >= limit:
        return None
    clip = _loudest_clip(np.asarray(y, dtype=np.float32), sr)
    peak = float(np.max(np.abs(clip))) if len(clip) else 0.0
    if peak <= 0:
        return None
    clip = 0.9 * clip / peak
    fname = re.sub(r"[^A-Za-z0-9_.-]", "_", meta["id"]) + ".ogg"
    path = os.path.join(library_dir(), fname)
    try:
        sf.write(path, clip, sr, format="OGG", subtype="VORBIS")
    except Exception:
        fname = fname[:-4] + ".flac"
        path = os.path.join(library_dir(), fname)
        sf.write(path, clip, sr, format="FLAC")
    ctx = meta.get("context")
    entry = {
        "id": meta["id"], "file": fname, "source": meta["source"],
        "species": meta.get("species") or meta.get("scientific") or "Unknown animal",
        "scientific": meta.get("scientific") or "", "context": ctx,
        "valence": meta.get("valence"), "situation": meta.get("situation"),
        "meaning": meta.get("meaning") or CONTEXT_MEANINGS.get(ctx),
        "credit": meta.get("credit", ""), "licence": meta.get("licence", ""), "url": meta.get("url", ""),
        "pitch_hz": _pitch_range(clip, sr), "seconds": round(len(clip) / sr, 2),
        "added": time.strftime("%Y-%m-%d"),
    }
    lib = load_library()
    lib.append(entry)
    save_library(lib)
    return entry


# ---------------------------------------------------------------- fetching

def _get(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": psd.USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _decode(data, suffix):
    import librosa
    path = os.path.join(tempfile.gettempdir(), "polk_animal_download" + suffix)
    with open(path, "wb") as f:
        f.write(data)
    try:
        y, _ = librosa.load(path, sr=SR, mono=True, duration=60.0)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    return y


def inaturalist_observations(taxon=None, group=None, page=1, per_page=50):
    params = {"sounds": "true", "sound_license": INAT_LICENCES, "quality_grade": "research",
              "per_page": per_page, "page": page, "order_by": "created_at"}
    if taxon:
        params["taxon_name"] = taxon
    if group:
        params["iconic_taxa"] = group
    url = INAT_API + "?" + urllib.parse.urlencode(params)
    return json.loads(_get(url).decode("utf-8")).get("results", [])


def fetch_inaturalist(n, taxon=None, known=(), stop=None, rng=None):
    """Up to n new recordings from iNaturalist, as (audio, metadata)."""
    rng = rng or random.Random()
    known = set(known)
    out, tries = [], 0
    while len(out) < n and tries < 6 and not (stop and stop.is_set()):
        tries += 1
        group = None if taxon else rng.choice(INAT_GROUPS)
        try:
            obs = inaturalist_observations(taxon, group, page=rng.randint(1, 20 if not taxon else 3))
        except Exception:
            break
        time.sleep(1.0)  # iNaturalist asks for no more than about one request a second
        rng.shuffle(obs)
        for o in obs:
            if len(out) >= n or (stop and stop.is_set()):
                break
            tx = o.get("taxon") or {}
            for s in o.get("sounds") or []:
                rid = f"inat_{s.get('id')}"
                if rid in known or (s.get("file_content_type") or "") not in READABLE_TYPES or not s.get("file_url"):
                    continue
                if (s.get("license_code") or "") not in INAT_LICENCES.split(","):
                    continue
                try:
                    suffix = ".mp3" if "mpeg" in s["file_content_type"] or "mp3" in s["file_content_type"] else ".wav"
                    if "ogg" in s["file_content_type"]:
                        suffix = ".ogg"
                    if "flac" in s["file_content_type"]:
                        suffix = ".flac"
                    y = _decode(_get(s["file_url"], timeout=120), suffix)
                    time.sleep(1.0)
                except Exception:
                    continue
                if len(y) < SR // 4:
                    continue
                ctx = label_from_text(o.get("description"))
                known.add(rid)
                out.append((y, {
                    "id": rid, "source": "iNaturalist", "species": tx.get("preferred_common_name") or tx.get("name"),
                    "scientific": tx.get("name") or "", "context": ctx,
                    "credit": s.get("attribution") or "", "licence": s.get("license_code") or "",
                    "url": o.get("uri") or f"https://www.inaturalist.org/observations/{o.get('id')}",
                }))
                break
    return out


def fetch_xeno_canto(key, n, species_list, known=(), stop=None, rng=None):
    """Up to n new recordings from xeno-canto (needs your key), tagged by call type."""
    import polk_learning as plearn
    rng = rng or random.Random()
    known = set(known)
    out, tries = [], 0
    while key and len(out) < n and tries < 6 and not (stop and stop.is_set()):
        tries += 1
        sp = rng.choice(species_list)
        ctype = rng.choice(["alarm call", "call", "song", "aggressive call", "begging call"])
        try:
            recs = plearn.xeno_canto_search(key, sp, ctype)
        except Exception:
            break
        rng.shuffle(recs)
        for r in recs:
            if len(out) >= n:
                break
            rid = f"xc_{r.get('id')}"
            if r.get("type") != ctype or plearn.recording_key(rid) in known or plearn._secs(r.get("length")) > 180:
                continue
            if not any(t in (r.get("lic") or "") for t in plearn.ADAPTABLE_LICENCES):
                continue
            try:
                y = _decode(_get(r["file"], timeout=120), ".mp3")
            except Exception:
                continue
            lic = r.get("lic") or ""
            known.add(plearn.recording_key(rid))
            out.append((y, {
                "id": rid, "source": "xeno-canto", "species": r.get("en") or sp,
                "scientific": f"{r.get('gen', '')} {r.get('sp', '')}".strip() or sp, "context": ctype,
                "credit": f"{r.get('rec', '')}, xeno-canto XC{r.get('id')}", "licence": lic,
                "url": f"https://xeno-canto.org/{r.get('id')}",
            }))
            time.sleep(1.0)
    return out


def fetch_freesound(key, n, known=(), stop=None, rng=None, query=None):
    """Up to n new animal sounds from Freesound (needs your key)."""
    rng = rng or random.Random()
    known = set(known)
    out, tries = [], 0
    while key and len(out) < n and tries < 6 and not (stop and stop.is_set()):
        tries += 1
        if query:
            q, species, scientific = query, query, ""
        else:
            q, species, scientific = rng.choice(FREESOUND_QUERIES)
        params = {"query": q, "filter": FREESOUND_LICENCES + " duration:[0.3 TO 60]", "page_size": 30,
                  "fields": "id,name,username,license,previews,tags,description,url", "token": key}
        try:
            res = json.loads(_get(FREESOUND_API + "?" + urllib.parse.urlencode(params)).decode("utf-8")).get("results", [])
        except Exception:
            break
        rng.shuffle(res)
        for r in res:
            if len(out) >= n:
                break
            rid = f"freesound_{r.get('id')}"
            preview = (r.get("previews") or {}).get("preview-hq-mp3")
            if rid in known or not preview:
                continue
            try:
                y = _decode(_get(preview, timeout=120), ".mp3")
            except Exception:
                continue
            ctx = label_from_text(" ".join(r.get("tags") or []) + " " + (r.get("name") or "") + " " + (r.get("description") or "")[:400])
            lic = r.get("license") or ""
            known.add(rid)
            out.append((y, {
                "id": rid, "source": "Freesound", "species": species, "scientific": scientific, "context": ctx,
                "credit": f"\"{r.get('name', '')}\" by {r.get('username', '')}, Freesound", "licence": lic,
                "url": r.get("url") or f"https://freesound.org/s/{r.get('id')}/",
            }))
            time.sleep(1.0)
    return out


# ---------------------------------------------------------------- labelled research collections (Zenodo)

ZENODO_SETS = {
    "ungulates": {
        "record": "14636641", "file": "SoundsDatabase.zip", "licence": "CC BY 4.0",
        "credit": "Lefèvre, Sypherd and Briefer, Emotional valence across ungulate vocalizations (Zenodo 14636641)",
        "size_mb": 287,
    },
    "pigs": {
        "record": "8252482", "file": "Soundwel Dataset - Audio and Spectrograms.zip", "key": "SoundwelDatasetKey.xlsx",
        "licence": "CC BY 4.0", "credit": "Briefer et al., The Soundwel Database: labeled pig vocalizations (Zenodo 8252482)",
        "size_mb": 328,
    },
    "cats": {
        "record": "4008297", "file": "dataset.zip", "licence": "CC BY 4.0",
        "credit": "Ludovico et al., CatMeows: a dataset of cat vocalizations (Zenodo 4008297)", "size_mb": 9,
    },
}
UNGULATE_SPECIES = {"Cow": "Bos taurus", "Goat": "Capra hircus", "Horse": "Equus caballus", "Pig": "Sus scrofa domesticus",
                    "PrzewalskiHorse": "Equus ferus przewalskii", "Sheep": "Ovis aries", "WildBoar": "Sus scrofa",
                    "WidlBoar": "Sus scrofa"}
CAT_SITUATIONS = {"B": ("being brushed", None, "call"), "F": ("waiting for food", None, "begging call"),
                  "I": ("alone in a strange place", None, "distress call")}


def _words(camel):
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", camel).lower()


def _situation_meaning(species, situation, valence):
    feel = {"positive": " The researchers judged this a positive state for the animal.",
            "negative": " The researchers judged this a negative state for the animal."}.get(valence, "")
    return f"{species} call in this situation: {situation}.{feel}"


def _download_to_temp(url, name, stop=None, progress=None):
    path = os.path.join(tempfile.gettempdir(), "polk_zenodo_" + re.sub(r"[^A-Za-z0-9_.-]", "_", name))
    req = urllib.request.Request(url, headers={"User-Agent": psd.USER_AGENT})
    with urllib.request.urlopen(req, timeout=600) as r, open(path, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        while True:
            if stop and stop.is_set():
                raise RuntimeError("stopped")
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            if progress and total:
                progress(got, total, f"downloading {name}")
    return path


def _read_xlsx_rows(path):
    """Rows of the first sheet of an .xlsx file, read without extra software."""
    import zipfile
    import xml.etree.ElementTree as ET
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
        sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    rows = []
    for row in sheet.iter("{%s}row" % ns["m"]):
        vals = {}
        for c in row.findall("m:c", ns):
            ref = c.get("r", "")
            col = 0
            for ch in ref:
                if ch.isalpha():
                    col = col * 26 + (ord(ch.upper()) - 64)
            v = c.find("m:v", ns)
            text = None
            if c.get("t") == "s" and v is not None:
                text = shared[int(v.text)]
            elif c.get("t") == "inlineStr":
                text = "".join(t.text or "" for t in c.iter("{%s}t" % ns["m"]))
            elif v is not None:
                text = v.text
            vals[col - 1] = text
        if vals:
            rows.append([vals.get(i) for i in range(max(vals) + 1)])
    return rows


def zenodo_examples(name, per_situation=3, stop=None, progress=None, rng=None):
    """Downloads one labelled collection, keeps a few recordings of each situation, then deletes
    the download. Returns (audio, metadata) pairs."""
    import zipfile
    import soundfile as sf
    import librosa
    rng = rng or random.Random(7)
    zs = ZENODO_SETS[name]
    base = f"https://zenodo.org/api/records/{zs['record']}/files/"
    key = {}
    if zs.get("key"):
        kpath = _download_to_temp(base + urllib.parse.quote(zs["key"]) + "/content", zs["key"], stop)
        try:
            rows = _read_xlsx_rows(kpath)
        finally:
            os.remove(kpath)
        head = rows[0]
        for r in rows[1:]:
            d = dict(zip(head, r))
            if d.get("Audio Filename") and d.get("Valence") in ("Pos", "Neg"):
                key[d["Audio Filename"]] = d
    zpath = _download_to_temp(base + urllib.parse.quote(zs["file"]) + "/content", zs["file"], stop, progress)
    out = []
    try:
        with zipfile.ZipFile(zpath) as z:
            groups = {}
            for m in z.namelist():
                b = os.path.basename(m)
                if not b.lower().endswith(".wav"):
                    continue
                if name == "ungulates":
                    p = b[:-4].split("-")
                    if len(p) < 4:
                        continue
                    sp = "WildBoar" if p[1] == "WidlBoar" else p[1]
                    label = (sp, p[2], p[3].lower())
                elif name == "pigs":
                    d = key.get(b)
                    if not d:
                        continue
                    label = ("Pig", d.get("Context Category") or d.get("Context"), {"Pos": "positive", "Neg": "negative"}[d["Valence"]])
                else:
                    if b[:1] not in CAT_SITUATIONS:
                        continue
                    label = ("Cat", b[:1], CAT_SITUATIONS[b[:1]][1])
                groups.setdefault(label, []).append(m)
            for (sp, situation, valence), members in sorted(groups.items()):
                rng.shuffle(members)
                for m in members[:per_situation]:
                    if stop and stop.is_set():
                        break
                    y, sr = sf.read(io.BytesIO(z.read(m)), dtype="float32", always_2d=True)
                    y = librosa.resample(y.mean(axis=1), orig_sr=sr, target_sr=SR)
                    b = os.path.basename(m)[:-4]
                    if name == "cats":
                        words, ctx = CAT_SITUATIONS[situation][0], CAT_SITUATIONS[situation][2]
                        species, scientific = "Domestic Cat", "Felis catus"
                    else:
                        words, ctx = _words(situation), None
                        species = {"PrzewalskiHorse": "Przewalski's Horse", "WildBoar": "Wild Boar"}.get(sp, sp)
                        scientific = UNGULATE_SPECIES.get(sp, "")
                    out.append((y, {
                        "id": f"zenodo_{name}_{b}", "source": "Zenodo", "species": species, "scientific": scientific,
                        "context": ctx, "valence": valence, "situation": words,
                        "meaning": _situation_meaning(species, words, valence),
                        "credit": zs["credit"], "licence": zs["licence"],
                        "url": f"https://zenodo.org/records/{zs['record']}",
                    }))
    finally:
        try:
            os.remove(zpath)
        except OSError:
            pass
    return out


# ---------------------------------------------------------------- gathering

def gather(settings, n=20, sources=("inaturalist", "xeno-canto", "freesound"), taxon=None, zenodo=(),
           store=None, library=True, stop=None, progress=None):
    """Fetches animal recordings, measures them for learning (when a store is given) and keeps a
    clip of each in the library (when library is True). Returns counts by source."""
    rng = random.Random()
    import polk_learning as plearn
    in_library = {plearn.recording_key(e["id"]) for e in load_library()}
    known = set(in_library)
    if store is not None:
        known |= store.ids("animal")
    got = []
    want = [s for s in sources if s in ("inaturalist", "xeno-canto", "freesound")]
    if "xeno-canto" in want and not (settings.get("xeno_canto_key") or "").strip():
        want.remove("xeno-canto")
    if "freesound" in want and not (settings.get("freesound_key") or "").strip():
        want.remove("freesound")
    share = max(1, n // max(1, len(want))) if want else 0
    for i, src in enumerate(want):
        if stop and stop.is_set():
            break
        if progress:
            progress(i, len(want), f"asking {src}")
        if src == "inaturalist":
            got += fetch_inaturalist(share, taxon, known, stop, rng)
        elif src == "xeno-canto":
            sp = [taxon] if taxon else (settings.get("species") or [])
            # These clips go to the library only and are not learned from here, so a recording that was
            # learned but has no clip yet can still be fetched.
            got += fetch_xeno_canto(settings["xeno_canto_key"].strip(), share, sp, in_library, stop, rng)
        elif src == "freesound":
            got += fetch_freesound(settings["freesound_key"].strip(), share, known, stop, rng, taxon)
    for name in zenodo:
        if stop and stop.is_set():
            break
        try:
            got += zenodo_examples(name, stop=stop, progress=progress)
        except Exception as e:
            if str(e) == "stopped":
                break
            raise
    counts = {}
    for k, (y, meta) in enumerate(got):
        if progress:
            progress(k, len(got), f"{meta['species']} ({meta['source']})")
        if library:
            add_to_library(y, SR, meta, settings)
        if store is not None and meta["source"] not in ("Zenodo", "xeno-canto"):
            rec = {"id": meta["id"], "species": meta.get("scientific") or meta.get("species"),
                   "type": meta.get("context") or "unlabelled", "source": meta["source"].lower(),
                   "lic": meta.get("licence"), "rec": meta.get("credit"),
                   "structure": psd.structure_features(y, SR, 60.0, 10000.0).tolist()}
            try:
                import polk_learning
                rec["general"] = polk_learning.general_features(y, SR)
            except Exception:
                pass
            if meta.get("valence"):
                rec["valence"] = meta["valence"]
            store.add("animal", rec)
        counts[meta["source"]] = counts.get(meta["source"], 0) + 1
    if store is not None:
        store.save()
    return counts


# ---------------------------------------------------------------- Polk's comparison window

def library_repertoire():
    """The library as entries for Polk's animal libraries: those with a known meaning go with the
    mapped calls, the rest with the unmapped calls."""
    mapped, unmapped = [], []
    d = library_dir()
    for e in load_library():
        path = os.path.join(d, e["file"])
        if not os.path.isfile(path):
            continue
        ctx = e.get("context")
        title = ctx.capitalize() if ctx else "Recording"
        if e.get("situation"):
            title = "Situation: " + e["situation"]
        lo, hi = e.get("pitch_hz") or (500.0, 4000.0)
        entry = {
            "species": e["species"], "scientific": e.get("scientific") or "", "id": "library_" + e["id"],
            "name": title + f" ({e['source']})",
            "category": f"Downloaded from {e['source']}" + (" — " + ctx if ctx else " — not labelled"),
            "meaning": e.get("meaning"), "pitch_hz": (float(lo), float(max(hi, lo + 100.0))),
            "duration_s": (0.5 * float(e.get("seconds", 2.0)), float(e.get("seconds", 2.0))),
            "recording": path, "keywords": [], "credit": e.get("credit", ""), "licence": e.get("licence", ""),
            "url": e.get("url", ""), "source": e["source"],
        }
        (mapped if e.get("meaning") else unmapped).append(entry)
    return mapped, unmapped


def add_library_to(app):
    """Adds the downloaded recordings to Polk's comparison window (the module
    speech_to_birdsong_gui, passed in as app) for this run of the window."""
    mapped, unmapped = library_repertoire()
    have = {e["id"] for e in app.ANIMAL_REPERTOIRE + app.UNMAPPED_ANIMAL_REPERTOIRE}
    app.ANIMAL_REPERTOIRE.extend(e for e in mapped if e["id"] not in have)
    app.UNMAPPED_ANIMAL_REPERTOIRE.extend(e for e in unmapped if e["id"] not in have)
    original = app.call_source_note
    if not getattr(original, "_polk_library", False):
        def call_source_note(entry):
            if entry.get("source") and entry.get("credit") is not None and str(entry.get("id", "")).startswith("library_"):
                lic = entry.get("licence") or ""
                if lic.lower().replace("-", " ") in entry["credit"].lower().replace("-", " "):
                    lic = ""
                lic = f" ({lic})" if lic else ""
                return f"This is a real recording from {entry['source']}: {entry['credit']}{lic}, {entry.get('url', '')}."
            return original(entry)
        call_source_note._polk_library = True
        app.call_source_note = call_source_note
    return len(mapped), len(unmapped)
