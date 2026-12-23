# Data for Polk Speech Dictionary

- `dictionary.json`: the birdsong dictionary that ships with the program. Each word keeps its most common birdsong form, up to two other forms and one form for each emotion, as pitch and loudness tracks that the program turns into sound.
- `bundled_catalog.json.gz`: what Polk learned from 11,042 recordings: the words, when each was said, the tone, the emotion and each word's birdsong track. It holds no human audio.
- `emotion_model.json`: the emotion model for voices, trained on CREMA-D with the emotion listeners heard from the voice alone.
- `birdsong_emotion_model.json`: the emotion model for birdsong, trained on Polk's birdsong of the same CREMA-D recordings.
- `emotion_sound_dictionary.json`: what each emotion sounds like in the voice and in the birdsong, and how well each is told apart.

- `learned_measurements.json.gz`: measurements of the CREMA-D and RAVDESS voices, of 421 xeno-canto animal recordings and 600 iNaturalist animal recordings (both listed in `animal_sources.txt`) and of 10,068 farm animal calls from two Zenodo collections, which the Learning tab builds on. No audio.
- `learned_models.json`: the trained readings (six emotions and calm or stirred for voices, calm or stirred for birdsong, calm or stirred, situation and positive or negative for animals) and their scores.
- `human_animal_dictionary.json`: the simplified dictionary that sets human emotions beside animal calls.
- `identify_models.json`: the Identify models (person or animal, kind of animal) and the scores of every Identify reading on recordings it never learned from. `identify_sources.txt` lists what they were trained and measured on.
- `voxlingua107_int8.onnx`, `voxlingua107_fbank.npy` and `voxlingua107_languages.json`: the VoxLingua107 language model (SpeechBrain, Apache 2.0), converted to ONNX with 8-bit weights, its sound-measurement filters and its 107 languages.

The speech files are made by the scripts in `tools/`.

## Licences

The parts that come from CREMA-D are a derived database shared under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/), and their contents under the [Database Contents License 1.0](https://opendatacommons.org/licenses/dbcl/1-0/), as CREMA-D itself is:
Cao H, Cooper DG, Keutmann MK, Gur RC, Nenkova A, Verma R. CREMA-D: Crowd-sourced Emotional Multimodal Actors Dataset. IEEE Transactions on Affective Computing, 2014;5(4):377-390.

The parts that come from AudioMNIST are used under its MIT License (Copyright (c) 2018 soerenab):
Becker S, Vielhaben J, Ackermann M, Mueller KR, Lapuschkin S, Samek W. AudioMNIST: Exploring Explainable Artificial Intelligence for audio analysis on a simple benchmark. Journal of the Franklin Institute, 2023. doi:10.1016/j.jfranklin.2023.11.038

The parts of `learned_measurements.json.gz` that come from RAVDESS are shared under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), as RAVDESS is:
Livingstone SR, Russo FA. The Ryerson Audio-Visual Database of Emotional Speech and Song (RAVDESS). PLoS ONE, 2018;13(5):e0196391. Zenodo record 1188976.

The parts that come from the two animal collections are used under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/):
Lefèvre RA, Sypherd CC-R, Mandel-Briefer ÉF. Machine Learning Algorithms Can Predict Emotional Valence Across Ungulate Vocalizations. Zenodo record 14636641.
Briefer EF, Sypherd CC-R, Leliveld LMC, Padilla de la Torre M, Read ER, Guérin C, Deiss V, Monestier C, et al. The Soundwel Database: a labeled pig vocalization repository. Zenodo record 8252482.

The language reading is SpeechBrain's VoxLingua107 model, shared under the [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0) (Copyright SpeechBrain contributors); it was converted to ONNX and its weights stored as 8-bit numbers, which changed none of its answers on 60 test recordings. FLEURS (CC BY 4.0) and the OpenSLR collections were used to measure it. The person-or-animal and kind-of-animal models were also trained on iNaturalist sounds under the licences listed in `identify_sources.txt`, some of them non-commercial (CC BY-NC); the models are shared for non-commercial use with those credits.
