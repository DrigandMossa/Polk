import os
import sys
import tempfile
import threading
import subprocess
import shutil
import zlib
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
        "contour": 'up-down', "notes": 1, "harmonics": 5, "noise": 0.05,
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
        "contour": 'flat', "notes": 1, "harmonics": 4, "noise": 0.05,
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
        "contour": 'down-up', "notes": 6, "harmonics": 4, "noise": 0.15,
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
        "contour": 'fall', "notes": 4, "harmonics": 3, "noise": 0.3,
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
        "contour": 'steps_down', "notes": 2, "note_on": 0.85, "harmonics": 1, "noise": 0.0,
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
        "contour": 'fall', "notes": 1, "harmonics": 1, "noise": 0.1,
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
        "contour": 'wobble', "notes": 1, "harmonics": 1, "noise": 0.0,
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
        "contour": 'up-down', "notes": 1, "harmonics": 4, "noise": 0.2,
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
        "contour": 'up-down', "notes": 1, "harmonics": 6, "noise": 0.05,
    },
]


# More animal calls with documented meanings. Pitch, length and shape are approximate
# values from published descriptions; the program builds each call from them.
# Optional shape fields: contour ("rise", "fall", "flat", "up-down", "down-up", "wobble",
# "sweep_up", "sweep_down", "steps_up", "steps_down"), notes (syllables), note_on (share of
# each syllable that sounds), harmonics (overtones), noise (0 = pure tone, 1 = pure noise).
ANIMAL_REPERTOIRE += [
    {
        "species": "Vervet Monkey", "scientific": "Chlorocebus pygerythrus", "id": "vervet_leopard",
        "name": "Leopard Alarm Bark", "category": "Primate — Referential Alarm",
        "meaning": "Signals a leopard or other big cat; listeners run up into the trees ('Leopard! Climb!').",
        "pitch_hz": (500, 2500), "duration_s": (0.30, 0.90), "bandwidth_hz": (800, 2500),
        "burst_hz": 0.0, "fm_hz": 6.0, "keywords": ["vervet", "leopard", "alarm"],
        "contour": "up-down", "notes": 3, "harmonics": 4, "noise": 0.45,
    },
    {
        "species": "Vervet Monkey", "scientific": "Chlorocebus pygerythrus", "id": "vervet_eagle",
        "name": "Eagle Alarm Chutter", "category": "Primate — Referential Alarm",
        "meaning": "Signals an eagle overhead; listeners look up and dive into bushes ('Eagle! Take cover!').",
        "pitch_hz": (400, 2000), "duration_s": (0.40, 1.20), "bandwidth_hz": (700, 2000),
        "burst_hz": 0.0, "fm_hz": 5.0, "keywords": ["vervet", "eagle", "alarm"],
        "contour": "flat", "notes": 8, "harmonics": 3, "noise": 0.5,
    },
    {
        "species": "Vervet Monkey", "scientific": "Chlorocebus pygerythrus", "id": "vervet_snake",
        "name": "Snake Alarm Chutter", "category": "Primate — Referential Alarm",
        "meaning": "Signals a snake; listeners stand up and scan the ground ('Snake! Look down!').",
        "pitch_hz": (1000, 3500), "duration_s": (0.40, 1.50), "bandwidth_hz": (1200, 3000),
        "burst_hz": 0.0, "fm_hz": 5.0, "keywords": ["vervet", "snake", "alarm"],
        "contour": "flat", "notes": 12, "harmonics": 2, "noise": 0.55,
    },
    {
        "species": "Meerkat", "scientific": "Suricata suricatta", "id": "meerkat_aerial",
        "name": "Aerial Predator Alarm", "category": "Mammal — Referential Alarm",
        "meaning": "Warns of a bird of prey; group members run to the nearest bolt hole ('Danger from the sky!').",
        "pitch_hz": (800, 3000), "duration_s": (0.15, 0.50), "bandwidth_hz": (900, 2600),
        "burst_hz": 0.0, "fm_hz": 8.0, "keywords": ["meerkat", "alarm", "aerial"],
        "contour": "fall", "notes": 1, "harmonics": 5, "noise": 0.3,
    },
    {
        "species": "Japanese Tit", "scientific": "Parus minor", "id": "japanese_tit_jar",
        "name": "Jar-Jar Snake Alarm", "category": "Songbird — Referential Alarm",
        "meaning": "Signals a snake near the nest; other tits come close and scan the ground ('Snake!').",
        "pitch_hz": (2500, 7000), "duration_s": (0.40, 1.20), "bandwidth_hz": (2500, 5000),
        "burst_hz": 0.0, "fm_hz": 10.0, "keywords": ["tit", "snake", "alarm"],
        "contour": "flat", "notes": 6, "harmonics": 2, "noise": 0.6,
    },
    {
        "species": "Domestic Chicken", "scientific": "Gallus gallus domesticus", "id": "chicken_aerial",
        "name": "Aerial Alarm Scream", "category": "Bird — Referential Alarm",
        "meaning": "Drawn-out scream given when a hawk flies over; hens crouch and look up ('Hawk overhead!').",
        "pitch_hz": (2500, 4000), "duration_s": (0.30, 1.00), "bandwidth_hz": (800, 2000),
        "burst_hz": 0.0, "fm_hz": 12.0, "keywords": ["chicken", "hawk", "alarm"],
        "contour": "flat", "notes": 1, "harmonics": 2, "noise": 0.25,
    },
    {
        "species": "Domestic Chicken", "scientific": "Gallus gallus domesticus", "id": "chicken_food",
        "name": "Food Call (Tidbitting)", "category": "Bird — Food Announcement",
        "meaning": "Rapid 'tuk-tuk' given by roosters on finding food, calling hens over ('Food here!').",
        "pitch_hz": (300, 1200), "duration_s": (0.40, 1.50), "bandwidth_hz": (500, 1500),
        "burst_hz": 0.0, "fm_hz": 4.0, "keywords": ["chicken", "food", "tuk"],
        "contour": "fall", "notes": 6, "harmonics": 6, "noise": 0.15,
    },
    {
        "species": "Domestic Dog", "scientific": "Canis familiaris", "id": "dog_bark",
        "name": "Alert Bark", "category": "Carnivore — Alert / Disturbance",
        "meaning": "Short, harsh bark at a stranger or sudden noise ('Someone's here / I noticed that').",
        "pitch_hz": (300, 2000), "duration_s": (0.10, 0.40), "bandwidth_hz": (800, 2500),
        "burst_hz": 0.0, "fm_hz": 5.0, "keywords": ["dog", "bark", "alert"],
        "contour": "up-down", "notes": 1, "harmonics": 6, "noise": 0.35,
    },
    {
        "species": "Domestic Dog", "scientific": "Canis familiaris", "id": "dog_growl",
        "name": "Warning Growl", "category": "Carnivore — Threat / Warning",
        "meaning": "Low, rumbling growl that warns another animal or a person to back off ('Stay away from this').",
        "pitch_hz": (80, 600), "duration_s": (0.60, 2.50), "bandwidth_hz": (300, 1200),
        "burst_hz": 25.0, "fm_hz": 3.0, "keywords": ["dog", "growl", "warning"],
        "contour": "flat", "notes": 1, "harmonics": 10, "noise": 0.4,
    },
    {
        "species": "Domestic Cat", "scientific": "Felis catus", "id": "cat_hiss",
        "name": "Defensive Hiss", "category": "Carnivore — Defensive Threat",
        "meaning": "Broadband hiss of a frightened or cornered cat ('Back off, I will defend myself').",
        "pitch_hz": (2000, 9000), "duration_s": (0.40, 1.20), "bandwidth_hz": (4000, 8000),
        "burst_hz": 0.0, "fm_hz": 0.0, "keywords": ["cat", "hiss", "threat"],
        "contour": "flat", "notes": 1, "harmonics": 0, "noise": 1.0,
    },
    {
        "species": "Gray Wolf", "scientific": "Canis lupus", "id": "wolf_howl",
        "name": "Howl", "category": "Carnivore — Long-Distance Contact",
        "meaning": "Long, smooth call that rallies the pack and marks territory to rival packs ('Gather here / This is our ground').",
        "pitch_hz": (150, 1100), "duration_s": (1.50, 3.00), "bandwidth_hz": (300, 1500),
        "burst_hz": 0.0, "fm_hz": 5.0, "keywords": ["wolf", "howl"],
        "contour": "up-down", "notes": 1, "harmonics": 4, "noise": 0.02,
    },
    {
        "species": "Common Loon", "scientific": "Gavia immer", "id": "loon_wail",
        "name": "Wail", "category": "Waterbird — Contact",
        "meaning": "Haunting two- or three-note call used to find a mate or chick ('Where are you?').",
        "pitch_hz": (600, 1600), "duration_s": (1.50, 3.00), "bandwidth_hz": (300, 1200),
        "burst_hz": 0.0, "fm_hz": 4.0, "keywords": ["loon", "wail"],
        "contour": "steps_up", "notes": 3, "note_on": 0.95, "harmonics": 4, "noise": 0.02,
    },
    {
        "species": "Common Loon", "scientific": "Gavia immer", "id": "loon_tremolo",
        "name": "Tremolo", "category": "Waterbird — Alarm / Distress",
        "meaning": "Wavering, laugh-like call given when disturbed or alarmed ('I am threatened, stay away').",
        "pitch_hz": (900, 2200), "duration_s": (0.80, 2.00), "bandwidth_hz": (500, 1600),
        "burst_hz": 0.0, "fm_hz": 6.0, "keywords": ["loon", "tremolo", "alarm"],
        "contour": "flat", "notes": 10, "harmonics": 3, "noise": 0.05,
    },
    {
        "species": "Blue Jay", "scientific": "Cyanocitta cristata", "id": "blue_jay_jeer",
        "name": "Jeer Call", "category": "Songbird — Mobbing / Alarm",
        "meaning": "Harsh, loud 'jay' that rallies other birds to mob a hawk or owl ('Predator here, everyone gather!').",
        "pitch_hz": (1500, 5000), "duration_s": (0.20, 0.60), "bandwidth_hz": (2000, 4500),
        "burst_hz": 0.0, "fm_hz": 8.0, "keywords": ["jay", "jeer", "mobbing"],
        "contour": "fall", "notes": 2, "harmonics": 4, "noise": 0.45,
    },
    {
        "species": "Mourning Dove", "scientific": "Zenaida macroura", "id": "mourning_dove_coo",
        "name": "Perch Coo", "category": "Dove — Courtship / Advertising",
        "meaning": "Soft, mournful 'coo-OO-oo-oo-oo' sung by males looking for a mate ('Available, looking for a partner').",
        "pitch_hz": (300, 700), "duration_s": (2.00, 3.00), "bandwidth_hz": (150, 500),
        "burst_hz": 0.0, "fm_hz": 3.0, "keywords": ["dove", "coo", "courtship"],
        "contour": "up-down", "notes": 5, "harmonics": 2, "noise": 0.0,
    },
    {
        "species": "Red-winged Blackbird", "scientific": "Agelaius phoeniceus", "id": "redwing_song",
        "name": "Conk-la-ree Song", "category": "Songbird — Territory",
        "meaning": "Gurgling song ending in a trill, sung from a perch to claim a marsh territory ('This patch is mine').",
        "pitch_hz": (1500, 5500), "duration_s": (0.80, 1.40), "bandwidth_hz": (1500, 4500),
        "burst_hz": 30.0, "fm_hz": 20.0, "keywords": ["blackbird", "territory", "song"],
        "contour": "rise", "notes": 3, "harmonics": 2, "noise": 0.2,
    },
    {
        "species": "Killdeer", "scientific": "Charadrius vociferus", "id": "killdeer_alarm",
        "name": "Kill-deer Alarm Call", "category": "Shorebird — Alarm / Nest Defense",
        "meaning": "Loud, repeated 'kill-dee' given when an intruder nears the nest ('Danger, keep away from my eggs').",
        "pitch_hz": (2500, 4500), "duration_s": (0.30, 0.60), "bandwidth_hz": (800, 2000),
        "burst_hz": 0.0, "fm_hz": 10.0, "keywords": ["killdeer", "alarm", "nest"],
        "contour": "fall", "notes": 2, "harmonics": 2, "noise": 0.05,
    },
    {
        "species": "American Bullfrog", "scientific": "Lithobates catesbeianus", "id": "bullfrog_call",
        "name": "Advertisement Call", "category": "Amphibian — Courtship / Territory",
        "meaning": "Deep 'jug-o-rum' given by males to attract females and warn other males ('Big male here').",
        "pitch_hz": (100, 400), "duration_s": (0.50, 1.20), "bandwidth_hz": (200, 800),
        "burst_hz": 12.0, "fm_hz": 3.0, "keywords": ["bullfrog", "frog", "advertisement"],
        "contour": "flat", "notes": 1, "harmonics": 8, "noise": 0.1,
    },
    {
        "species": "Spring Peeper", "scientific": "Pseudacris crucifer", "id": "peeper_peep",
        "name": "Peep Advertisement Call", "category": "Amphibian — Courtship",
        "meaning": "High, rising 'peep' repeated by males in spring choruses to attract females ('Here I am, choose me').",
        "pitch_hz": (2500, 3300), "duration_s": (0.10, 0.25), "bandwidth_hz": (300, 900),
        "burst_hz": 0.0, "fm_hz": 0.0, "keywords": ["peeper", "frog", "peep"],
        "contour": "rise", "notes": 1, "harmonics": 1, "noise": 0.0,
    },
    {
        "species": "Fall Field Cricket", "scientific": "Gryllus pennsylvanicus", "id": "cricket_song",
        "name": "Calling Song", "category": "Insect — Courtship",
        "meaning": "Rhythmic chirps made by males rubbing their wings together to attract females ('Come find me').",
        "pitch_hz": (4000, 5200), "duration_s": (0.30, 1.00), "bandwidth_hz": (300, 1200),
        "burst_hz": 30.0, "fm_hz": 0.0, "keywords": ["cricket", "chirp", "insect"],
        "contour": "flat", "notes": 4, "note_on": 0.5, "harmonics": 1, "noise": 0.05,
    },
    {
        "species": "Western Diamondback Rattlesnake", "scientific": "Crotalus atrox", "id": "rattlesnake_rattle",
        "name": "Rattle", "category": "Reptile — Warning",
        "meaning": "Buzzing rattle shaken at a threat ('Back off or I will strike').",
        "pitch_hz": (2500, 10000), "duration_s": (1.00, 3.00), "bandwidth_hz": (4000, 9000),
        "burst_hz": 50.0, "fm_hz": 0.0, "keywords": ["rattlesnake", "rattle", "warning"],
        "contour": "flat", "notes": 1, "harmonics": 0, "noise": 1.0,
    },
    {
        "species": "Laughing Kookaburra", "scientific": "Dacelo novaeguineae", "id": "kookaburra_laugh",
        "name": "Laugh Chorus", "category": "Kingfisher — Territory",
        "meaning": "Raucous rising and falling laugh given by family groups at dawn and dusk to claim territory ('This family owns this land').",
        "pitch_hz": (500, 3000), "duration_s": (1.50, 3.00), "bandwidth_hz": (1000, 3000),
        "burst_hz": 0.0, "fm_hz": 6.0, "keywords": ["kookaburra", "laugh", "territory"],
        "contour": "up-down", "notes": 10, "harmonics": 4, "noise": 0.3,
    },
    {
        "species": "Koala", "scientific": "Phascolarctos cinereus", "id": "koala_bellow",
        "name": "Male Bellow", "category": "Marsupial — Mating / Size Advertisement",
        "meaning": "Very deep snoring-and-belching bellow by males that tells females and rivals how big he is.",
        "pitch_hz": (60, 400), "duration_s": (1.50, 3.00), "bandwidth_hz": (300, 1500),
        "burst_hz": 3.0, "fm_hz": 2.0, "keywords": ["koala", "bellow", "mating"],
        "contour": "flat", "notes": 1, "harmonics": 15, "noise": 0.3,
    },
    {
        "species": "Red Deer", "scientific": "Cervus elaphus", "id": "red_deer_roar",
        "name": "Rutting Roar", "category": "Deer — Mating / Rivalry",
        "meaning": "Deep roar by stags in the autumn rut that tells rivals and hinds how big and fit he is.",
        "pitch_hz": (100, 400), "duration_s": (1.00, 2.50), "bandwidth_hz": (300, 1500),
        "burst_hz": 0.0, "fm_hz": 3.0, "keywords": ["deer", "roar", "rut"],
        "contour": "up-down", "notes": 1, "harmonics": 12, "noise": 0.35,
    },
    {
        "species": "Mantled Howler Monkey", "scientific": "Alouatta palliata", "id": "howler_howl",
        "name": "Howl", "category": "Primate — Spacing / Territory",
        "meaning": "Loud, roaring call heard far through the forest that keeps rival troops apart ('This part of the forest is taken').",
        "pitch_hz": (300, 1200), "duration_s": (1.00, 3.00), "bandwidth_hz": (600, 2000),
        "burst_hz": 8.0, "fm_hz": 3.0, "keywords": ["howler", "monkey", "roar"],
        "contour": "up-down", "notes": 1, "harmonics": 6, "noise": 0.55,
    },
    {
        "species": "Lar Gibbon", "scientific": "Hylobates lar", "id": "gibbon_great_call",
        "name": "Great Call", "category": "Primate — Pair Bond / Territory",
        "meaning": "Rising, speeding-up whoops sung by a mated female, often in duet with her mate, to bond and claim territory.",
        "pitch_hz": (500, 1600), "duration_s": (1.50, 3.00), "bandwidth_hz": (400, 1200),
        "burst_hz": 0.0, "fm_hz": 4.0, "keywords": ["gibbon", "great call", "duet"],
        "contour": "rise", "notes": 8, "harmonics": 2, "noise": 0.0,
    },
    {
        "species": "Horse", "scientific": "Equus ferus caballus", "id": "horse_whinny",
        "name": "Whinny (Neigh)", "category": "Mammal — Separation / Contact",
        "meaning": "Long, shaking call given when separated from companions ('Where are you? I'm here').",
        "pitch_hz": (400, 1500), "duration_s": (1.00, 2.00), "bandwidth_hz": (500, 2000),
        "burst_hz": 12.0, "fm_hz": 10.0, "keywords": ["horse", "whinny", "neigh"],
        "contour": "fall", "notes": 1, "harmonics": 6, "noise": 0.1,
    },
    {
        "species": "Domestic Cow", "scientific": "Bos taurus", "id": "cow_moo",
        "name": "Mother–Calf Contact Moo", "category": "Mammal — Contact / Identity",
        "meaning": "Low, long moo between a cow and her calf that carries each one's identity ('I'm your mother / come here').",
        "pitch_hz": (80, 300), "duration_s": (1.00, 2.50), "bandwidth_hz": (200, 900),
        "burst_hz": 0.0, "fm_hz": 2.0, "keywords": ["cow", "moo", "calf"],
        "contour": "up-down", "notes": 1, "harmonics": 10, "noise": 0.05,
    },
    {
        "species": "Rhesus Macaque", "scientific": "Macaca mulatta", "id": "macaque_coo",
        "name": "Coo Call", "category": "Primate — Contact",
        "meaning": "Soft, tonal call that keeps group members in touch while foraging ('I'm over here').",
        "pitch_hz": (300, 900), "duration_s": (0.20, 0.60), "bandwidth_hz": (300, 1000),
        "burst_hz": 0.0, "fm_hz": 4.0, "keywords": ["macaque", "coo", "contact"],
        "contour": "up-down", "notes": 1, "harmonics": 5, "noise": 0.03,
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
        "contour": 'wobble', "notes": 5, "harmonics": 2, "noise": 0.15,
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
        "contour": 'up-down', "notes": 1, "harmonics": 4, "noise": 0.05,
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
        "contour": 'flat', "notes": 1, "harmonics": 6, "noise": 0.25,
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
        "contour": 'flat', "notes": 1, "harmonics": 1, "noise": 0.7,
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
        "contour": 'fall', "notes": 1, "harmonics": 2, "noise": 0.8,
    },
]


# More vocalizations with no documented meaning (acoustic match only).
UNMAPPED_ANIMAL_REPERTOIRE += [
    {
        "species": "Sperm Whale", "scientific": "Physeter macrocephalus", "id": "sperm_whale_coda",
        "name": "Coda (Click Pattern)", "category": "Cetacean — Unmapped / Acoustic Match Only",
        "meaning": None, "pitch_hz": (2000, 9000), "duration_s": (0.50, 1.50), "bandwidth_hz": (3000, 8000),
        "burst_hz": 0.0, "fm_hz": 0.0, "keywords": ["sperm whale", "coda", "click"],
        "contour": "flat", "notes": 5, "note_on": 0.08, "harmonics": 0, "noise": 1.0,
    },
    {
        "species": "Killer Whale", "scientific": "Orcinus orca", "id": "orca_pulsed_call",
        "name": "Pulsed Call", "category": "Cetacean — Unmapped / Acoustic Match Only",
        "meaning": None, "pitch_hz": (800, 3000), "duration_s": (0.50, 1.50), "bandwidth_hz": (1000, 4000),
        "burst_hz": 0.0, "fm_hz": 8.0, "keywords": ["orca", "pulsed", "call"],
        "contour": "up-down", "notes": 1, "harmonics": 6, "noise": 0.1,
    },
    {
        "species": "Beluga Whale", "scientific": "Delphinapterus leucas", "id": "beluga_whistle",
        "name": "Whistle", "category": "Cetacean — Unmapped / Acoustic Match Only",
        "meaning": None, "pitch_hz": (2000, 6000), "duration_s": (0.30, 1.50), "bandwidth_hz": (1500, 4000),
        "burst_hz": 0.0, "fm_hz": 0.0, "keywords": ["beluga", "whistle"],
        "contour": "wobble", "notes": 1, "harmonics": 2, "noise": 0.0,
    },
    {
        "species": "Bowhead Whale", "scientific": "Balaena mysticetus", "id": "bowhead_song",
        "name": "Song Note", "category": "Cetacean — Unmapped / Acoustic Match Only",
        "meaning": None, "pitch_hz": (100, 1000), "duration_s": (1.00, 3.00), "bandwidth_hz": (300, 1200),
        "burst_hz": 0.0, "fm_hz": 3.0, "keywords": ["bowhead", "whale", "song"],
        "contour": "up-down", "notes": 1, "harmonics": 6, "noise": 0.1,
    },
    {
        "species": "Bottlenose Dolphin", "scientific": "Tursiops truncatus", "id": "dolphin_burst_pulse",
        "name": "Burst-Pulse Sound", "category": "Marine Mammal — Unmapped / Acoustic Match Only",
        "meaning": None, "pitch_hz": (2000, 10000), "duration_s": (0.30, 1.20), "bandwidth_hz": (4000, 8000),
        "burst_hz": 60.0, "fm_hz": 0.0, "keywords": ["dolphin", "burst", "pulse"],
        "contour": "flat", "notes": 1, "harmonics": 0, "noise": 0.8,
    },
    {
        "species": "Leopard Seal", "scientific": "Hydrurga leptonyx", "id": "leopard_seal_trill",
        "name": "Low Descending Trill", "category": "Pinniped — Unmapped / Acoustic Match Only",
        "meaning": None, "pitch_hz": (150, 800), "duration_s": (1.50, 3.00), "bandwidth_hz": (200, 800),
        "burst_hz": 30.0, "fm_hz": 0.0, "keywords": ["seal", "trill"],
        "contour": "sweep_down", "notes": 1, "harmonics": 4, "noise": 0.05,
    },
    {
        "species": "Common Nightingale", "scientific": "Luscinia megarhynchos", "id": "nightingale_phrase",
        "name": "Song Phrase", "category": "Songbird — Unmapped / Acoustic Match Only",
        "meaning": None, "pitch_hz": (1500, 8000), "duration_s": (1.00, 3.00), "bandwidth_hz": (2000, 6000),
        "burst_hz": 0.0, "fm_hz": 15.0, "keywords": ["nightingale", "song"],
        "contour": "sweep_up", "notes": 12, "harmonics": 1, "noise": 0.1,
    },
    {
        "species": "Superb Lyrebird", "scientific": "Menura novaehollandiae", "id": "lyrebird_mimicry",
        "name": "Mimicry Sequence", "category": "Songbird — Unmapped / Acoustic Match Only",
        "meaning": None, "pitch_hz": (500, 6000), "duration_s": (1.00, 3.00), "bandwidth_hz": (1500, 5000),
        "burst_hz": 0.0, "fm_hz": 12.0, "keywords": ["lyrebird", "mimic"],
        "contour": "up-down", "notes": 8, "harmonics": 2, "noise": 0.2,
    },
    {
        "species": "Northern Mockingbird", "scientific": "Mimus polyglottos", "id": "mockingbird_medley",
        "name": "Mimicry Medley", "category": "Songbird — Unmapped / Acoustic Match Only",
        "meaning": None, "pitch_hz": (1500, 6000), "duration_s": (0.80, 2.50), "bandwidth_hz": (1500, 4500),
        "burst_hz": 0.0, "fm_hz": 18.0, "keywords": ["mockingbird", "mimic"],
        "contour": "down-up", "notes": 6, "harmonics": 2, "noise": 0.1,
    },
    {
        "species": "Song Thrush", "scientific": "Turdus philomelos", "id": "song_thrush_phrase",
        "name": "Repeated Phrase", "category": "Songbird — Unmapped / Acoustic Match Only",
        "meaning": None, "pitch_hz": (1500, 6000), "duration_s": (0.60, 2.00), "bandwidth_hz": (1200, 4000),
        "burst_hz": 0.0, "fm_hz": 10.0, "keywords": ["thrush", "song"],
        "contour": "fall", "notes": 6, "harmonics": 2, "noise": 0.05,
    },
    {
        "species": "Rock Hyrax", "scientific": "Procavia capensis", "id": "hyrax_song",
        "name": "Song (Wails, Chucks and Snorts)", "category": "Mammal — Unmapped / Acoustic Match Only",
        "meaning": None, "pitch_hz": (500, 4000), "duration_s": (1.00, 3.00), "bandwidth_hz": (1000, 3500),
        "burst_hz": 0.0, "fm_hz": 6.0, "keywords": ["hyrax", "song"],
        "contour": "down-up", "notes": 5, "harmonics": 4, "noise": 0.4,
    },
]


# Values measured by reading spectrograms of real recordings on xeno-canto
# (https://xeno-canto.org). They replace the published estimates above for these calls.
# Where a recording's licence allows sharing, a short clip of it is bundled in
# animal_sounds/ and used as the call itself instead of a built call.
MEASURED_FROM_RECORDINGS = {
    "chickadee_alarm": {"pitch_hz": (3500, 8000), "duration_s": (0.40, 0.90), "notes": 5, "contour": "flat",
                        "harmonics": 3, "noise": 0.2, "measured_from": ["XC1095084", "XC1185403", "XC1087463"]},
    "chickadee_fee_bee": {"pitch_hz": (3100, 3900), "duration_s": (0.90, 1.20), "contour": "steps_down",
                          "notes": 2, "note_on": 0.9, "measured_from": ["XC1161644", "XC1047654"]},
    "cardinal_chip": {"pitch_hz": (4500, 8000), "duration_s": (0.05, 0.12), "contour": "fall", "harmonics": 1,
                      "noise": 0.05, "measured_from": ["XC1195960", "XC1149457"]},
    "japanese_tit_jar": {"pitch_hz": (1500, 9000), "duration_s": (1.50, 2.20), "notes": 1, "burst_hz": 12.0,
                         "noise": 0.85, "contour": "flat", "harmonics": 2, "measured_from": ["XC1090075"]},
    "blue_jay_jeer": {"pitch_hz": (1500, 3000), "duration_s": (0.25, 0.45), "notes": 1, "contour": "fall",
                      "harmonics": 6, "noise": 0.2, "measured_from": ["XC1020596"]},
    "mourning_dove_coo": {"pitch_hz": (450, 700), "duration_s": (2.50, 3.00), "measured_from": ["XC940517", "XC995957"]},
    "redwing_song": {"pitch_hz": (2000, 6000), "duration_s": (1.00, 1.60), "notes": 4, "burst_hz": 30.0,
                     "noise": 0.3, "measured_from": ["XC1148215", "XC1136859"]},
    "killdeer_alarm": {"pitch_hz": (3500, 4800), "duration_s": (0.50, 0.80), "notes": 2, "contour": "fall",
                       "measured_from": ["XC1103909", "XC1021947"]},
    "loon_tremolo": {"pitch_hz": (700, 1400), "duration_s": (0.40, 1.00), "notes": 8, "contour": "up-down",
                     "measured_from": ["XC488028"]},
    "loon_wail": {"pitch_hz": (900, 1900), "duration_s": (2.00, 3.00), "measured_from": ["XC1154922"]},
    "kookaburra_laugh": {"pitch_hz": (600, 2400), "recording": "laughing_kookaburra_XC1200595.ogg",
                         "measured_from": ["XC1200595"]},
    "peeper_peep": {"pitch_hz": (2600, 3250), "duration_s": (0.10, 0.20), "harmonics": 2,
                    "recording": "spring_peeper_XC935226.ogg", "measured_from": ["XC935226"]},
    "cricket_song": {"pitch_hz": (4200, 4600), "duration_s": (0.80, 1.40), "notes": 3, "note_on": 0.4,
                     "burst_hz": 30.0, "measured_from": ["XC909110", "XC907104"]},
    "gibbon_great_call": {"pitch_hz": (700, 1500), "duration_s": (2.50, 3.00), "notes": 4, "harmonics": 4,
                          "measured_from": ["XC1200267"]},
    "howler_howl": {"pitch_hz": (400, 800), "duration_s": (2.00, 3.00), "notes": 6, "harmonics": 6, "noise": 0.5,
                    "burst_hz": 0.0, "measured_from": ["XC1177102", "XC1106414"]},
    "wolf_howl": {"pitch_hz": (420, 520), "duration_s": (2.50, 3.00), "contour": "fall", "harmonics": 5,
                  "noise": 0.0, "measured_from": ["XC1091826"]},
    "red_deer_roar": {"pitch_hz": (150, 400), "duration_s": (1.00, 1.60), "harmonics": 15, "noise": 0.3,
                      "measured_from": ["XC1178233"]},
    "koala_bellow": {"pitch_hz": (100, 350), "harmonics": 15, "noise": 0.4, "burst_hz": 4.0,
                     "measured_from": ["XC1107493"]},
    "hyrax_song": {"pitch_hz": (1200, 3000), "duration_s": (1.20, 1.80), "notes": 5, "contour": "fall",
                   "harmonics": 4, "noise": 0.3, "measured_from": ["XC1098997"]},
    "starling_mimic": {"pitch_hz": (2000, 8500), "notes": 4, "contour": "wobble",
                       "measured_from": ["XC1101346", "XC1101010"]},
    "frog_croak": {"pitch_hz": (400, 700), "duration_s": (1.00, 2.00), "burst_hz": 15.0, "harmonics": 4,
                   "noise": 0.2, "measured_from": ["XC893469", "XC893471"]},
    "owl_screech": {"pitch_hz": (1500, 7000), "duration_s": (1.50, 3.00), "contour": "flat", "harmonics": 3,
                    "noise": 0.8, "measured_from": ["XC1201393", "XC1200813"]},
    "nightingale_phrase": {"pitch_hz": (1800, 7500), "measured_from": ["XC1167044"]},
    "lyrebird_mimicry": {"pitch_hz": (800, 6000), "measured_from": ["XC1163854"]},
    "mockingbird_medley": {"pitch_hz": (1500, 6000), "notes": 9, "measured_from": ["XC1084110", "XC1184331"]},
    "song_thrush_phrase": {"pitch_hz": (2000, 7000), "measured_from": ["XC1198493"]},
}
for _entry in ANIMAL_REPERTOIRE + UNMAPPED_ANIMAL_REPERTOIRE:
    _entry.update(MEASURED_FROM_RECORDINGS.get(_entry["id"], {}))


def _resource_dir():
    """Folder that holds the bundled animal recordings (works from source and from Polk.exe)."""
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "animal_sounds")


def synthesize_call(entry, sr=22050, duration=None):
    """Build a call from its measured pitch range, length and shape."""
    import numpy as np
    from scipy.signal import butter, sosfiltfilt

    nyq = sr * 0.5 - 200.0
    p_lo, p_hi = (float(v) for v in entry["pitch_hz"])
    p_lo, p_hi = min(p_lo, nyq * 0.95), min(p_hi, nyq)
    d_lo, d_hi = entry["duration_s"]
    dur = float(duration) if duration else 0.5 * (d_lo + d_hi)
    dur = float(np.clip(dur, 0.05, 3.0))
    n = max(16, int(sr * dur))
    t = np.arange(n) / float(sr)
    u_all = t / dur

    notes = max(1, int(entry.get("notes", 1)))
    note_on = float(entry.get("note_on", 0.75 if notes > 1 else 1.0))
    idx = np.minimum((u_all * notes).astype(int), notes - 1)
    u = u_all * notes - idx  # position inside the current syllable, 0..1
    contour = entry.get("contour", "rise")
    step = idx / float(max(1, notes - 1))
    shapes = {
        "rise": u, "fall": 1.0 - u, "flat": np.full_like(u, 0.5),
        "up-down": np.sin(np.pi * np.clip(u / max(note_on, 1e-3), 0, 1)),
        "down-up": 1.0 - np.sin(np.pi * np.clip(u / max(note_on, 1e-3), 0, 1)),
        "wobble": 0.5 + 0.5 * np.sin(2.0 * np.pi * 1.5 * u_all),
        "sweep_up": u_all, "sweep_down": 1.0 - u_all,
        "steps_up": step, "steps_down": 1.0 - step,
    }
    shape = shapes.get(contour, u)
    f0 = p_lo + (p_hi - p_lo) * shape
    fm_hz = float(entry.get("fm_hz", 0.0))
    if fm_hz > 0:
        f0 = f0 * (1.0 + 0.03 * np.sin(2.0 * np.pi * fm_hz * t))
    phase = 2.0 * np.pi * np.cumsum(f0) / sr

    harmonics = int(entry.get("harmonics", 2))
    noise_share = float(np.clip(entry.get("noise", 0.0), 0.0, 1.0))
    tone = np.zeros(n)
    for k in range(1, max(1, harmonics) + 1):
        if harmonics == 0:
            break
        amp = 1.0 / k ** 1.2
        tone += np.where(k * f0 < nyq, amp * np.sin(k * phase), 0.0)
    if np.max(np.abs(tone)) > 0:
        tone /= np.max(np.abs(tone))

    rng = np.random.default_rng(zlib.crc32(entry["id"].encode("utf-8")))
    noise = rng.standard_normal(n)
    bw = float(np.mean(entry.get("bandwidth_hz", (p_hi - p_lo, p_hi - p_lo))))
    lo = max(30.0, p_lo - 0.25 * bw)
    hi = min(nyq, max(lo + 200.0, p_hi + 0.25 * bw))
    noise = sosfiltfilt(butter(4, [lo, hi], btype="bandpass", fs=sr, output="sos"), noise)
    if np.max(np.abs(noise)) > 0:
        noise /= np.max(np.abs(noise))

    y = (1.0 - noise_share) * tone + noise_share * noise
    gate = np.clip(u / max(note_on, 1e-3), 0.0, 1.0)
    env = np.where(u < note_on, np.sin(np.pi * gate) ** 0.6, 0.0)
    burst_hz = float(entry.get("burst_hz", 0.0))
    if burst_hz > 0:
        env = env * (0.5 + 0.5 * np.sin(2.0 * np.pi * burst_hz * t)) ** 1.4
    fade = max(1, int(0.008 * sr))
    env[:fade] *= np.linspace(0, 1, fade)
    env[-fade:] *= np.linspace(1, 0, fade)
    y = y * env
    peak = np.max(np.abs(y))
    return (0.85 * y / peak).astype(np.float32) if peak > 0 else y.astype(np.float32)


_REFERENCE_CACHE = {}


def reference_audio(entry, sr=22050):
    """The animal audio for a library entry: its bundled recording, or its built call."""
    key = (entry["id"], sr)
    if key in _REFERENCE_CACHE:
        return _REFERENCE_CACHE[key]["audio"]
    y = None
    rec = entry.get("recording")
    if rec:
        try:
            import librosa
            y, _ = librosa.load(os.path.join(_resource_dir(), rec), sr=sr, mono=True)
        except Exception:
            y = None
    if y is None or len(y) == 0:
        y = synthesize_call(entry, sr)
    _REFERENCE_CACHE[key] = {"audio": y}
    return y


def _spectrogram_frames(y, sr, max_frames=240):
    """Log-mel spectrogram of the sounding part, one unit-length column per frame."""
    import numpy as np
    import librosa

    hop = 256
    S = librosa.feature.melspectrogram(
        y=y, sr=sr, n_fft=1024, hop_length=hop, n_mels=64, fmin=50.0, fmax=sr / 2.0
    )
    S_db = librosa.power_to_db(S + 1e-12, ref=np.max)
    times = librosa.frames_to_time(np.arange(S_db.shape[1]), sr=sr, hop_length=hop)
    # Remove steady background (wind, hum, distant noise): subtract each band's quiet level
    S_db = S_db - np.percentile(S_db, 20, axis=1, keepdims=True)
    S_db = np.maximum(S_db - (S_db.max() - 35.0), 0.0)  # keep the top 35 dB above background
    energy = S_db.sum(axis=0)
    active = energy > 0.15 * energy.max() if energy.max() > 0 else np.ones(S_db.shape[1], dtype=bool)
    if np.count_nonzero(active) < 2:
        active = np.ones(S_db.shape[1], dtype=bool)
    F = S_db[:, active]
    times = times[active]
    if F.shape[1] > max_frames:
        keep = np.linspace(0, F.shape[1] - 1, max_frames).astype(int)
        F, times = F[:, keep], times[keep]
    # Centre each frame and the overall spectrum so the comparison follows where the energy
    # peaks are (the shape of the spectrum), not how much broadband sound there is.
    mean = F.mean(axis=1)
    mean = mean - mean.mean()
    mean = mean / (np.linalg.norm(mean) + 1e-9)
    F = F - F.mean(axis=0, keepdims=True)
    F = F / (np.linalg.norm(F, axis=0, keepdims=True) + 1e-9)
    return F, times, mean


def _reference_frames(entry, sr):
    key = (entry["id"], sr)
    reference_audio(entry, sr)
    cached = _REFERENCE_CACHE[key]
    if "frames" not in cached:
        cached["frames"] = _spectrogram_frames(cached["audio"], sr)
    return cached["frames"]


def spectrogram_similarity(query_frames, ref_frames):
    """Compare two spectrograms.

    Dynamic time warping lines up the frames of the shorter sound with the best-fitting
    stretch of the longer one, so the same shape matches even when one is faster or longer.
    The score mixes how well the aligned frames agree (shape over time) with how alike the
    two overall spectra are (which frequencies carry the energy). Returns the score (0-1)
    and the matched stretch of the reference in seconds.
    """
    import numpy as np
    import librosa

    Q, q_times, q_mean = query_frames
    R, r_times, r_mean = ref_frames
    query_is_short = Q.shape[1] <= R.shape[1]
    A, B = (Q, R) if query_is_short else (R, Q)
    C = (1.0 - A.T @ B) / 2.0  # 0 = same spectrum shape, 1 = opposite
    D, wp = librosa.sequence.dtw(C=C, subseq=True)
    path_cost = float(D[wp[0, 0], wp[0, 1]]) / max(1, len(wp))
    shape_score = max(0.0, 1.0 - path_cost)
    spectrum_score = float(np.clip((1.0 + q_mean @ r_mean) / 2.0, 0.0, 1.0))
    q_len = max(1e-3, q_times[-1] - q_times[0])
    r_len = max(1e-3, r_times[-1] - r_times[0])
    length_ratio = min(q_len, r_len) / max(q_len, r_len)
    score = (0.5 * shape_score + 0.5 * spectrum_score) * (0.85 + 0.15 * length_ratio)
    if query_is_short:
        cols = wp[:, 1]
        a, b = float(r_times[cols.min()]), float(r_times[cols.max()])
        segment = (a, max(b, a + 0.05))
    else:
        segment = (float(r_times[0]), float(r_times[-1]))
    return score, segment


def rank_by_spectrogram(y, sr, repertoire, top=5):
    """Rank a library of animal calls by how closely each one's spectrogram matches y."""
    query = _spectrogram_frames(y, sr)
    ranked = []
    for entry in repertoire:
        try:
            score, segment = spectrogram_similarity(query, _reference_frames(entry, sr))
        except Exception:
            continue
        pct = int(round(max(1, min(99, score * 100))))
        ranked.append((entry, pct, segment, score))
    ranked.sort(key=lambda r: r[3], reverse=True)
    return [(e, pct, seg) for e, pct, seg, _ in ranked[:top]]



def call_source_note(entry):
    """Where an animal call's pitch, length and shape come from."""
    measured = entry.get("measured_from")
    if entry.get("recording"):
        return (
            "This is a real recording: xeno-canto " + ", ".join(measured or [])
            + " (see README for credits)."
        )
    if measured:
        return (
            "Built call shaped from measurements of xeno-canto recordings "
            + ", ".join(measured) + " (see README for credits)."
        )
    return "Built call shaped from published descriptions of this call."


class BirdsongGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Speech to Birdsong — Spectrogram Animal Call Matcher (v12)")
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
        self.matched_segment = None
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
            text="  |  Side-by-Side Original vs. Altered Audio & Animal Call Spectrogram Matcher",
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
            text="Convert & Match Animal Calls",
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
            text="No match yet — record or load speech, then click 'Convert & Match Animal Calls'.",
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
        match_segment=None,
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
        if matched_y is not None and match_segment is not None:
            for ax in (self.ax_match_wave, self.ax_match_spec):
                ax.axvspan(match_segment[0], match_segment[1], color="#f59e0b", alpha=0.18, lw=0)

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
        self.status_text.set(f"Recorded {duration:.1f}s. Click 'Convert & Match Animal Calls' to analyze.")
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
            self.status_text.set("Loaded input file. Click 'Convert & Match Animal Calls'.")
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

            # Compare the birdsong's spectrogram with every animal call in both libraries
            features = analyze_audio_features(bird, sr)
            self.after(0, self.status_text.set, "Comparing spectrograms with every animal call...")
            ranked = rank_by_spectrogram(bird, sr, ANIMAL_REPERTOIRE)
            unmapped_ranked = rank_by_spectrogram(bird, sr, UNMAPPED_ANIMAL_REPERTOIRE)
            if not ranked or not unmapped_ranked:
                raise RuntimeError("No animal call could be compared with this audio.")

            call_entry = ranked[0][0]
            self.matched_audio = reference_audio(call_entry, self.sr)
            self.matched_sr = self.sr
            self.matched_segment = ranked[0][2]

            unmapped_entry = unmapped_ranked[0][0]
            self.unmapped_audio = reference_audio(unmapped_entry, self.sr)
            self.unmapped_sr = self.sr

            self.after(0, self._on_success, out_path, duration, features, ranked, unmapped_ranked)
        except Exception as exc:
            self.after(0, self._on_error, str(exc))

    def _on_success(self, out_path, duration, features, ranked, unmapped_ranked):
        self.progress.stop()
        self.convert_btn.config(state="normal")
        self.play_btn.config(state="normal")
        self.open_btn.config(state="normal")
        self.play_match_btn.config(state="normal")
        if self.unmapped_audio is not None and len(self.unmapped_audio) > 0:
            self.play_unmapped_btn.config(state="normal")

        # Update 3-column side-by-side waveforms & spectrograms
        self._update_plots(
            orig_y=self.orig_audio,
            orig_sr=self.orig_sr,
            bird_y=self.bird_audio,
            bird_sr=self.bird_sr,
            matched_y=self.matched_audio,
            matched_sr=self.matched_sr,
            match_segment=self.matched_segment,
        )

        def describe(entry):
            return f"{entry['species']} — {entry['name']}"

        call_entry, confidence, segment = ranked[0]
        self.match_title.config(
            text=(
                f"Closest Match: {call_entry['species']} ({call_entry['scientific']}) — {call_entry['name']}  "
                f"[{call_entry['category']}]  ({confidence}% spectrogram match)"
            )
        )
        self.match_translation.config(
            text=(
                f"Known Translation / Meaning: {call_entry['meaning']}\n"
                f"Your altered audio profile: median freq ~{int(features['centroid'])} Hz, "
                f"bandwidth ~{int(features['bandwidth'])} Hz, active duration ~{features['active_dur']:.2f}s. "
                f"Best-matching stretch of the animal call: {segment[0]:.2f}–{segment[1]:.2f}s (shaded in column 3)."
            )
        )
        others = ", ".join(f"{describe(e)} ({pct}%)" for e, pct, _ in ranked[1:4])
        self.match_source.config(
            text=(
                f"Next closest: {others}.\n"
                f"{call_source_note(call_entry)}"
            )
        )

        unmapped_entry, unmapped_conf, _ = unmapped_ranked[0]
        self.unmapped_title.config(
            text=(
                f"Closest Unmapped Match: {unmapped_entry['species']} ({unmapped_entry['scientific']}) "
                f"— {unmapped_entry['name']}  [{unmapped_entry['category']}]  ({unmapped_conf}% spectrogram match)"
            )
        )
        u_others = ", ".join(f"{describe(e)} ({pct}%)" for e, pct, _ in unmapped_ranked[1:3])
        self.unmapped_detail.config(
            text=(
                "Translation / Meaning: None documented / unmapped (acoustic similarity only). "
                f"Next closest: {u_others}. {call_source_note(unmapped_entry)}"
            )
        )

        self.status_text.set(
            f"Done! Saved {os.path.basename(out_path)} ({duration:.2f}s). Matched to {describe(call_entry)}."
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
