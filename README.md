# Polk: Speech to Birdsong

Polk turns speech into birdsong. You record your voice or pick an audio file, and the program follows the pitch and rhythm of your speech, moves it up into a bird's range and sings it back as a synthesized birdsong. It then compares the birdsong's spectrogram with 54 animal calls from 44 species and shows the call that looks and sounds most like it, and what that call means to the animal when its meaning is known.

This repository also holds a second program, [Polk Speech Dictionary](#polk-speech-dictionary), which builds a dictionary of the birdsong forms Polk gives to spoken words.

## What it does

- **Record or load speech:** record from your microphone, or open a WAV, MP3, FLAC, OGG or M4A file.
- **Make birdsong:** sliders set the octave shift, how smoothly notes glide and how much chirp vibrato there is. Notes can snap to a pentatonic scale. The result is saved as a WAV file.
- **Compare side by side:** three columns show the waveform and spectrogram of the original speech, the birdsong, and the closest animal call. The stretch of the animal call that best matches the birdsong is shaded. Each column has its own Play button and a volume slider you can move while it plays.
- **Match spectrograms:** the program compares the birdsong's spectrogram with every animal call's spectrogram. It removes steady background sound, lines the two up in time with dynamic time warping so a faster or slower call can still match, and scores how closely the shape of the sound agrees frame by frame and how alike the two overall spectra are. The closest call is shown with its percentage match, followed by the next three closest.
- **Calls with known meanings:** 38 calls whose meaning is documented, from alarm calls that name a predator to courtship songs and contact calls. The closest one is shown with its meaning.
- **Calls with no known meaning:** 16 calls whose meaning has not been worked out, such as whale songs, mimicry and click patterns. The closest one has its own Play button and volume slider.
- **Where the animal audio comes from:** two calls are real recordings, bundled as short clips in `animal_sounds/`. The rest are built by the program from each call's pitch range, length, rhythm, shape and noisiness. For 24 of those, the values were measured from spectrograms of real xeno-canto recordings; the others use published descriptions. The program says which kind each match is.

## Animal calls

Calls with known meanings:

- Zebra Finch: Distance Call (DC)
- Zebra Finch: Tet Call (Te)
- Zebra Finch: Directed / Undirected Song (Sg)
- Black-capped Chickadee: Chick-a-dee Mobbing Call (measured)
- Black-capped Chickadee: Fee-Bee Territory Song (measured)
- Northern Cardinal: Metallic Chip Call (measured)
- Bottlenose Dolphin: Signature Whistle
- Gunnison's Prairie Dog: Descriptor Alarm Bark
- Domestic Cat: Soliciting Meow
- Vervet Monkey: Leopard Alarm Bark
- Vervet Monkey: Eagle Alarm Chutter
- Vervet Monkey: Snake Alarm Chutter
- Meerkat: Aerial Predator Alarm
- Japanese Tit: Jar-Jar Snake Alarm (measured)
- Domestic Chicken: Aerial Alarm Scream
- Domestic Chicken: Food Call (Tidbitting)
- Domestic Dog: Alert Bark
- Domestic Dog: Warning Growl
- Domestic Cat: Defensive Hiss
- Gray Wolf: Howl (measured)
- Common Loon: Wail (measured)
- Common Loon: Tremolo (measured)
- Blue Jay: Jeer Call (measured)
- Mourning Dove: Perch Coo (measured)
- Red-winged Blackbird: Conk-la-ree Song (measured)
- Killdeer: Kill-deer Alarm Call (measured)
- American Bullfrog: Advertisement Call
- Spring Peeper: Peep Advertisement Call (real recording)
- Fall Field Cricket: Calling Song (measured)
- Western Diamondback Rattlesnake: Rattle
- Laughing Kookaburra: Laugh Chorus (real recording)
- Koala: Male Bellow (measured)
- Red Deer: Rutting Roar (measured)
- Mantled Howler Monkey: Howl (measured)
- Lar Gibbon: Great Call (measured)
- Horse: Whinny (Neigh)
- Domestic Cow: Mother–Calf Contact Moo
- Rhesus Macaque: Coo Call

Calls with no known meaning:

- European Starling: Complex Mimicry / Whistle Cluster (measured)
- Humpback Whale: Song Unit / Moan
- Common Frog: Low Pulsed Croak (measured)
- Cicada: High-Frequency Harmonic Buzz
- Barn Owl: Spectral Screech (measured)
- Sperm Whale: Coda (Click Pattern)
- Killer Whale: Pulsed Call
- Beluga Whale: Whistle
- Bowhead Whale: Song Note
- Bottlenose Dolphin: Burst-Pulse Sound
- Leopard Seal: Low Descending Trill
- Common Nightingale: Song Phrase (measured)
- Superb Lyrebird: Mimicry Sequence (measured)
- Northern Mockingbird: Mimicry Medley (measured)
- Song Thrush: Repeated Phrase (measured)
- Rock Hyrax: Song (Wails, Chucks and Snorts) (measured)

## Polk Speech Dictionary

Polk Speech Dictionary is the second program in this repository, beside Polk. It learns which birdsong Polk gives to each spoken word, the way animal calls are matched to their meanings, and keeps the result as a dictionary of birdsong audio.

- **Gathers human speech:** it downloads openly licensed recordings of people speaking from the internet (AudioMNIST spoken digits and CREMA-D emotional sentences), and it takes your own recordings, from files or from your microphone. Your recordings stay on your computer.
- **Turns every word into birdsong:** speech recognition (PocketSphinx, running on your computer) finds each word and when it starts and ends, and each word is turned into birdsong with Polk's own conversion.
- **Catalogs meaning, tone and emotion:** each sample is cataloged with what was said, its tone (pitch, how the pitch moves, loudness, pace, which words are stressed) and its emotion (anger, disgust, fear, happy, neutral or sad). For CREMA-D recordings the catalog also keeps the emotion that listeners heard. The catalog can be sorted by word, emotion, source or speaker. A misheard recording of yours can be corrected by typing its words.
- **Finds the most common birdsong form of each word:** for each word it compares the melody of every birdsong made from it, groups the melodies that match, and keeps the form most samples share. It also keeps the next most common forms and the form the word takes in each emotion.
- **Compares your voice with animal calls:** Compare with animals opens Polk's comparison window. Record or load a human recording, and it turns it into birdsong, finds the closest animal calls with their meanings, and shows and plays the human audio, the birdsong and the matched animal side by side. It matches against Polk's own animal calls and against every animal sound the program has downloaded (see Animal sounds from the internet).
- **Dictionary of birdsong audio:** the dictionary shows each word's form, how many samples and speakers use it and how emotion changes it, plays each form, and plays a person saying the word. Export writes every form as a WAV file with a CSV index.

The dictionary that ships with the program was built from 11,042 recordings and covers its first 20 words: zero, one, two, three, four, five, six, seven, eight, nine, eleven, clock, happened, meeting, airplane, tomorrow, cold, jacket, stop and minutes. Gathering more samples or adding your own and pressing Build dictionary adds every word with at least 5 samples.

How sure it is: speech recognition is reliable for short words and clear speech and makes mistakes on longer sentences; recordings from the internet use their known text to place each word. The emotion model names the emotion listeners heard about half the time on voices it never saw (guessing would be right one time in six), so read it as a hint.

### Emotion from sound

The Emotion from sound tab is a dictionary of what each emotion (anger, disgust, fear, happy, neutral, sad) sounds like, whatever the words: how the voice changes against the same speaker's neutral voice, and how Polk's birdsong of it changes. It reads the emotion of any recording, from the voice and from its birdsong, and of any birdsong file Polk made.

- **From the voice, whatever the words:** on English speakers and sentences it never learned from, it names the emotion listeners heard 46% of the time. Guessing among six would be right 17% of the time. Anger (61%) and sadness (72%) are the clearest; fear (23%) is the hardest.
- **From the birdsong alone:** on speakers it never learned from, 44%. Sadness (66%), anger (51%) and happiness (49%) carry through the birdsong; fear (16%) does not. Anger against sadness is told apart 91% of the time. What carries it: how high the notes sit, the highest note, how much of the time the birdsong sounds, and how many of its steps rise.
- **Other languages:** tried on Persian (ShEMO, 2,775 recordings) and Urdu (400 recordings). Naming one of the six emotions falls close to guessing in both: Persian 18%, or 29% when each voice is compared with its own other recordings, against 20%; Urdu 28% against 25%. Whether a voice is calm (neutral, sad) or stirred (anger, fear, happy) does carry into Persian: 72% from pitch alone, against 50%. In both English and Persian, anger, fear and happiness raise the pitch, by about 2.5 to 5 semitones.
- **Calm or stirred:** a second reading says whether a voice sounds calm (neutral, sad) or stirred (anger, fear, happy). From the voice it uses its 54 voice measurements and 87 more (the ones Identify uses), each voice compared with its own other recordings, and it is right 81% of the time on English speakers it never learned from. It is steadier when the voice can be compared with three or more of its own recordings. From Polk's birdsong of a single recording it is right 80% of the time in English, 62% in Persian and 73% in Urdu, against 50% by guessing, so the birdsong keeps calm against stirred across languages better than the voice does.
- **Animal calls:** the readings for animals were trained on 421 xeno-canto recordings tagged by what was happening (bird alarm, contact, begging calls and songs from 41 species; frog distress and advertisement calls; mammal alarm and contact calls) and on 10,068 calls of cows, goats, horses, Przewalski's horses, pigs, sheep and wild boar that researchers recorded in situations they judged positive (reunion, food coming, enrichment, nursing) or negative (separation, isolation, frustration, restraint, fighting). The calm-or-stirred reading also learned from 631 iNaturalist calls of 383 species whose observers wrote what was happening (alarm, aggression, begging, distress, contact calls, songs, courtship). Each species is compared with itself. The situation reading uses 87 sound measurements (the same ones Identify uses) and counts each species as at most 10 calls, and the other two use 14 pitch-independent ones. On species they never learned from, they tell a stirred call (alarm, distress, begging) from a calm contact call 60% of the time against 50%, name the situation (threat, need, contact or courtship) 48% of the time against 25%, and tell a positive state from a negative one 62% of the time against 50%. On animals of a known species that they never heard, positive against negative is right 69% of the time.
- **Human and animal:** the Human and animal button shows a simplified dictionary that sets each human emotion beside animal calls made in a matching situation, measured the same way. Bird begging calls sound like human sadness against neutral (longer, steadier bursts with smaller loudness swings), and bird alarm calls against songs sound like anger against neutral in Persian (harsher sound); both patterns match more closely than shuffled labels would. A reading learned only from human voices rates bird alarm calls as more stirred than songs 60% of the time and more than contact calls 58% of the time. Fear against frog distress calls and happiness against bird song show no clear match, and there were too few mammal recordings to tell.

The English recordings (CREMA-D and RAVDESS), the xeno-canto measurements and the farm animal collections train the readings that ship with the program; with RAVDESS added, and with the 87 sound measurements Identify uses beside its own, the voice reading names the emotion 53% of the time on actors it never heard. The Persian and Urdu recordings were only used to test them. No recordings are included, only measurements and the trained readings. `tools/birdsong_emotion_study.py` and `tools/emotion_sound_study.py` make the speech results.

### Learning while it runs

The Learning tab has a switch, on until you turn it off, that lets the program keep learning while it is open. Every 10 minutes it fetches a few public recordings, keeps its measurements of them, deletes the audio (apart from the animal clips it keeps in the animal library) and retrains its readings on your computer. Each round is scored on voices and species it did not learn from, and the scores are listed so you can see whether it is improving.

It learns from English voices in CREMA-D, the emotions you set on your own recordings in Catalog (Set the emotion), xeno-canto animal recordings tagged by context, iNaturalist animal recordings, Freesound animal sounds, and animal recordings you add yourself with what was happening (danger nearby, fighting, caught or hurt, begging, calm contact, singing or courting). xeno-canto and Freesound each need a free API key from an account there, typed into the Learning tab; the keys are kept only on your computer. Only recordings whose licence allows adaptations are used. Read animal emotion from a recording gives an animal's calm or stirred reading, the situation its call fits and whether its state sounds positive or negative.

### Identify

Identify a sound (at the top of the window) and the Identify tab take any recording, from a file or the microphone, and work out on their own whether it is a person or an animal. For a person they give the language it sounds like, the words (English only), the emotion and whether the voice sounds calm or stirred. For an animal they give the kind of animal, the closest known animal call and its meaning, the situation the call fits, calm or stirred, and whether the animal's state sounds positive or negative. Every part shows how sure the program is, and how often that part was right on recordings it never learned from:

- **Person or animal:** right 98% of the time on speakers and species it never learned from (4,600 recordings of people in 8 languages and 2,412 animal recordings). Persian and Urdu speakers, from collections and languages it never learned from, were named people 94% of the time. Whole collections it never heard ranged from 85% to 100%, apart from single spoken digits (53%), which are too short.
- **Language:** one of 107 languages, read by the VoxLingua107 language model (SpeechBrain's ECAPA-TDNN model, trained on YouTube speech; Apache 2.0), which runs inside the program with ONNX Runtime. On FLEURS speakers of 24 languages it is right 94% of the time. On 13 other speech collections (English, Spanish, French, Arabic, Turkish, Bengali, Telugu, Yoruba, Persian and Urdu, recorded in studios, from broadcasts and by actors) it is right 85% of the time on average: English 60% to 89%, Urdu 48% (often heard as Hindi), the rest 78% to 100%. When it is at least 70% sure, which happens 82% of the time, it is right 93% of the time; below that it says it is not sure. Words are written out only when the language is English.
- **Words:** PocketSphinx's English model gets about 48% of words right on clear English sentences. Other languages are not written out.
- **Emotion in a voice:** six emotions right 53% of the time (guessing 17%); calm or stirred 82%.
- **Kind of animal:** bird, mammal, frog or toad, or insect, right 68% of the time on species it never learned from (guessing 25%): mammals 82%, birds 74%, insects 66%, frogs and toads 52%.
- **Animal readings:** situation 48% (guessing 25%), calm or stirred 60% and positive or negative 62% (guessing 50%), on species they never learned from.

The identification models were trained on openly licensed recordings listed in `speech_dictionary/identify_sources.txt`; only the trained models are in this repository. `polk_identify.py` holds the identification step.

### Animal sounds from the internet

The program fetches openly licensed animal recordings itself, keeps an 8-second clip of each in an animal library on your computer with its credit, licence and link, and learns from its measurements. Compare with animals matches your birdsong against every clip in the library, and shows each match's meaning when the recording has one.

- **iNaturalist:** recordings people attached to their observations, under Creative Commons licences or CC0. No key is needed. When the observer's description says what was happening (an alarm call, a growl or fight, begging, a song), that becomes the recording's label and meaning; otherwise it is matched as a sound with no known meaning. Only MP3, WAV, OGG and FLAC files are used.
- **xeno-canto:** recordings tagged by call type, with your xeno-canto key.
- **Freesound:** animal sounds under CC0, CC BY or CC BY-NC, with your Freesound key, labelled from their tags when a tag names the situation.
- **Zenodo, on request:** examples of each situation from the researchers' collections: cows, goats, horses, pigs, sheep and wild boar in positive and negative situations (287 MB download), pigs in 17 situations (328 MB) and cats brushed, waiting for food or alone (9 MB). Each collection is downloaded once, a few calls of each situation are kept and the download is deleted.

Get animal sounds (at the top of the window and in the Learning tab) fetches as many as you ask for, from the sources you tick, for any animal or for one you name. While Keep learning is ticked, each learning round also adds a few from iNaturalist (and Freesound, with your key); unticking it stops all background fetching. The library holds up to 400 recordings; Open its folder and Empty it are in the Learning tab.

### Run Polk Speech Dictionary

On Windows, open this repository's **Releases** page and download `Polk-Speech-Dictionary-windows.zip` from the release named Polk Speech Dictionary for Windows. Unzip it, open the `Polk Speech Dictionary` folder and double-click `PolkSpeechDictionary.exe`. It opens with no console window and needs no Python. The zip also holds `Birdsong dictionary`, every word's birdsong as WAV files with `dictionary.csv`.

From source:

```
pip install -r requirements-speech-dictionary.txt
python polk_speech_dictionary_gui.py
```

### Speech sources and credits

- [AudioMNIST](https://github.com/soerenab/AudioMNIST): 60 speakers saying the digits, MIT License. Becker, Vielhaben, Ackermann, Mueller, Lapuschkin and Samek.
- [CREMA-D](https://github.com/CheyneyComputerScience/CREMA-D): 91 actors saying 12 sentences in six emotions, Open Database License 1.0, contents under the Database Contents License 1.0. Cao, Cooper, Keutmann, Gur, Nenkova and Verma.
- [PocketSphinx](https://github.com/cmusphinx/pocketsphinx) and its US English model, BSD licence.
- [RAVDESS](https://zenodo.org/records/1188976): Livingstone and Russo, CC BY-NC-SA 4.0. Measurements of its 1,248 speech recordings (all but the surprised ones) are in `speech_dictionary/learned_measurements.json.gz`; the recordings are not included.
- Animal collections on Zenodo, CC BY 4.0: [Machine Learning Algorithms Can Predict Emotional Valence Across Ungulate Vocalizations](https://zenodo.org/records/14636641) (Lefèvre, Sypherd and Mandel-Briefer) and [The Soundwel Database](https://zenodo.org/records/8252482) (Briefer, Sypherd, Leliveld, Padilla de la Torre, Read, Guérin, Deiss, Monestier and others), whose measurements are in `learned_measurements.json.gz`, and [CatMeows](https://doi.org/10.5281/zenodo.4007940) (Ludovico, Ntalampiras, Presti, Cannas, Battini and Mattiello), used only for examples in the animal library on request. No recordings are included.
- [iNaturalist](https://www.inaturalist.org) and [Freesound](https://freesound.org): fetched on your computer; each clip in the animal library keeps its credit, licence and link.
- [VoxLingua107 language model](https://huggingface.co/speechbrain/lang-id-voxlingua107-ecapa) by SpeechBrain, Apache 2.0, trained on the VoxLingua107 dataset (Valk and Alumäe, "VoxLingua107: a Dataset for Spoken Language Recognition", IEEE SLT 2021); converted to ONNX and stored as `speech_dictionary/voxlingua107_int8.onnx`.
- [FLEURS](https://huggingface.co/datasets/google/fleurs) (Conneau, Ma, Khanuja, Zhang, Axelrod, Dalmia, Riesa, Rivera and Bapna, 2022), CC BY 4.0, and OpenSLR speech collections listed in `speech_dictionary/identify_sources.txt`: used to measure the language reading; no recordings are included.
- [xeno-canto](https://xeno-canto.org): measurements of 421 recordings by their recordists, listed in `speech_dictionary/animal_sources.txt`. The recordings are not included.
- Testing only, not included: [ShEMO](https://github.com/mansourehk/ShEMO), Persian emotional speech, free for academic use (Mohamad Nezami, Jamshid Lou and Karami, Language Resources and Evaluation, 2019), and the [URDU dataset](https://github.com/siddiquelatif/URDU-Dataset), Urdu emotional speech, for research use (Latif, Qayyum, Usman and Qadir, "Cross Lingual Speech Emotion Recognition: Urdu vs. Western Languages", 2018).

No human recordings are kept in this repository. `speech_dictionary/` holds what was learned from them; see `speech_dictionary/README.md` for its licences.

## Windows: run Polk.exe

1. Open this repository's **Releases** page and download `Polk-windows.zip` from the release named Polk for Windows.
2. Unzip it.
3. Open the `Polk` folder and double-click `Polk.exe`.

Polk.exe opens its window directly, with no console or Python window, and needs no Python installed. The first conversion takes a little longer while the program prepares its sound analysis.

## Run from source (any system)

Polk needs Python 3.9 or newer with Tkinter.

```
pip install -r requirements.txt
python speech_to_birdsong_gui.py
```

If any of the packages are missing when you start it, the program offers to install them for you.

## Recording credits

Recordings from [xeno-canto](https://xeno-canto.org). The two bundled clips are 3-second excerpts, converted to mono 22,050 Hz OGG:

- `animal_sounds/laughing_kookaburra_XC1200595.ogg`: Richard Fuller, XC1200595, [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).
- `animal_sounds/spring_peeper_XC935226.ogg`: Doug Hynes, XC935226, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). This clip is shared under the same licence.

The other recordings below are not included in this repository. Their spectrograms were measured to set the pitch, length and rhythm of the built calls.

| Recording | Species | Recordist | Licence |
|---|---|---|---|
| [XC1095084](https://xeno-canto.org/1095084) | Black-capped Chickadee (Poecile atricapillus) | Bill Pyle | CC BY-NC-SA 4.0 |
| [XC1185403](https://xeno-canto.org/1185403) | Black-capped Chickadee (Poecile atricapillus) | Ray Cooke | CC BY-NC-SA 4.0 |
| [XC1087463](https://xeno-canto.org/1087463) | Black-capped Chickadee (Poecile atricapillus) | Valerie Heemstra | CC BY-NC-SA 4.0 |
| [XC1161644](https://xeno-canto.org/1161644) | Black-capped Chickadee (Poecile atricapillus) | rostratu | CC BY-NC-ND 4.0 |
| [XC1047654](https://xeno-canto.org/1047654) | Black-capped Chickadee (Poecile atricapillus occidentalis) | Greg Irving | CC BY-NC-SA 4.0 |
| [XC1195960](https://xeno-canto.org/1195960) | Northern Cardinal (Cardinalis cardinalis) | Scott Crabtree | CC BY-NC-SA 4.0 |
| [XC1149457](https://xeno-canto.org/1149457) | Northern Cardinal (Cardinalis cardinalis) | Pat Goltz | CC BY-NC-SA 4.0 |
| [XC1090075](https://xeno-canto.org/1090075) | Japanese Tit (Parus minor minor) | Ray Tsu 诸仁 | CC BY-NC-SA 4.0 |
| [XC1020596](https://xeno-canto.org/1020596) | Blue Jay (Cyanocitta cristata) | Stanislas Wroza | CC BY-NC-SA 4.0 |
| [XC940517](https://xeno-canto.org/940517) | Mourning Dove (Zenaida macroura marginella) | Richard E. Webster | CC BY-NC-SA 4.0 |
| [XC995957](https://xeno-canto.org/995957) | Mourning Dove (Zenaida macroura) | FREDERIC Lionel | CC BY-NC-SA 4.0 |
| [XC1148215](https://xeno-canto.org/1148215) | Red-winged Blackbird (Agelaius phoeniceus) | Pat Goltz | CC BY-NC-SA 4.0 |
| [XC1136859](https://xeno-canto.org/1136859) | Red-winged Blackbird (Agelaius phoeniceus) | Ed Pandolfino | CC BY-NC-SA 4.0 |
| [XC1103909](https://xeno-canto.org/1103909) | Killdeer (Charadrius vociferus) | Tom Cooney | CC BY-NC-SA 4.0 |
| [XC1021947](https://xeno-canto.org/1021947) | Killdeer (Charadrius vociferus) | David Darrell-Lambert | CC BY-NC-SA 4.0 |
| [XC488028](https://xeno-canto.org/488028) | Common Loon (Gavia immer) | Stanislas Wroza | CC BY-NC-SA 4.0 |
| [XC1154922](https://xeno-canto.org/1154922) | Common Loon (Gavia immer) | Jeff Stewart | CC BY-NC-SA 4.0 |
| [XC1200595](https://xeno-canto.org/1200595) | Laughing Kookaburra (Dacelo novaeguineae) | Richard Fuller | CC0 1.0 |
| [XC935226](https://xeno-canto.org/935226) | Spring Peeper (Pseudacris crucifer) | Doug Hynes | CC BY-SA 4.0 |
| [XC909110](https://xeno-canto.org/909110) | Fall Field Cricket (Gryllus pennsylvanicus) | Daniel Parker | CC BY-NC-SA 4.0 |
| [XC907104](https://xeno-canto.org/907104) | Fall Field Cricket (Gryllus pennsylvanicus) | Daniel Parker | CC BY-NC-SA 4.0 |
| [XC1200267](https://xeno-canto.org/1200267) | Lar Gibbon (Hylobates lar) | Ding Li Yong | CC BY-NC-ND 4.0 |
| [XC1177102](https://xeno-canto.org/1177102) | Mantled Howler (Alouatta palliata) | Juan Freile | CC BY-NC-SA 4.0 |
| [XC1106414](https://xeno-canto.org/1106414) | Mantled Howler (Alouatta palliata) | Bill Pyle | CC BY-NC-SA 4.0 |
| [XC1091826](https://xeno-canto.org/1091826) | Gray Wolf (Canis lupus italicus) | Luca Baghino | CC BY-NC-SA 4.0 |
| [XC1178233](https://xeno-canto.org/1178233) | Western Red Deer (Cervus elaphus) | Adam Gruszczyński | CC BY-NC-SA 4.0 |
| [XC1107493](https://xeno-canto.org/1107493) | Koala (Phascolarctos cinereus) | Marc Anderson | CC BY-NC-ND 4.0 |
| [XC1098997](https://xeno-canto.org/1098997) | Rock Hyrax (Procavia capensis) | Marc Anderson | CC BY-NC-ND 4.0 |
| [XC1101346](https://xeno-canto.org/1101346) | Common Starling (Sturnus vulgaris) | Manuel Grosselet | CC BY-NC-SA 4.0 |
| [XC1101010](https://xeno-canto.org/1101010) | Common Starling (Sturnus vulgaris) | Ulf Elman | CC BY-NC-ND 4.0 |
| [XC893469](https://xeno-canto.org/893469) | Common Frog (Rana temporaria) | Joost van Bruggen | CC BY-NC-ND 4.0 |
| [XC893471](https://xeno-canto.org/893471) | Common Frog (Rana temporaria) | Joost van Bruggen | CC BY-NC-ND 4.0 |
| [XC1201393](https://xeno-canto.org/1201393) | Western Barn Owl (Tyto alba) | Sophie REVERDIAU | CC BY-NC-SA 4.0 |
| [XC1200813](https://xeno-canto.org/1200813) | Western Barn Owl (Tyto alba) | Sophie REVERDIAU | CC BY-NC-SA 4.0 |
| [XC1167044](https://xeno-canto.org/1167044) | Common Nightingale (Luscinia megarhynchos) | Meena Haribal | CC BY-NC-SA 4.0 |
| [XC1163854](https://xeno-canto.org/1163854) | Superb Lyrebird (Menura novaehollandiae) | Romuald Mikusek | CC BY-NC-SA 4.0 |
| [XC1084110](https://xeno-canto.org/1084110) | Northern Mockingbird (Mimus polyglottos) | Manuel Grosselet - Eva Lepiz | CC BY-NC-SA 4.0 |
| [XC1184331](https://xeno-canto.org/1184331) | Northern Mockingbird (Mimus polyglottos) | Manuel Grosselet | CC BY-NC-SA 4.0 |
| [XC1198493](https://xeno-canto.org/1198493) | Song Thrush (Turdus philomelos) | Lennart Jeppsson | CC BY-NC-SA 4.0 |

## Files

- `speech_to_birdsong_gui.py`: the program.
- `animal_sounds/`: the bundled recordings.
- `polk_speech_dictionary.py`, `polk_speech_dictionary_gui.py`, `polk_learning.py`, `polk_animal_sounds.py` (animal sounds from the internet) and `polk_identify.py` (Identify): Polk Speech Dictionary. `requirements-speech-dictionary.txt` lists what it needs.
- `speech_dictionary/`: its dictionary, catalog, emotion models and emotion sound dictionary; the scripts in `tools/` build them.
- `windows/dictionary_launcher.py`, `windows/PolkSpeechDictionary.spec` and `.github/workflows/speech-dictionary-exe.yml`: how PolkSpeechDictionary.exe is built and checked.
- `windows/launcher.py` and `windows/Polk.spec`: how Polk.exe is built.
- `.github/workflows/windows-exe.yml`: builds Polk.exe on Windows, checks that it converts a test sound, matches it and opens its window, and puts the zip on the Releases page.
