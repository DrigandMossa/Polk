# Data for Polk Speech Dictionary

- `dictionary.json`: the birdsong dictionary that ships with the program. Each word keeps its most common birdsong form, up to two other forms and one form for each emotion, as pitch and loudness tracks that the program turns into sound.
- `bundled_catalog.json.gz`: what Polk learned from 11,042 recordings: the words, when each was said, the tone, the emotion and each word's birdsong track. It holds no human audio.
- `emotion_model.json`: the emotion model for voices, trained on CREMA-D with the emotion listeners heard from the voice alone.
- `birdsong_emotion_model.json`: the emotion model for birdsong, trained on Polk's birdsong of the same CREMA-D recordings.
- `emotion_sound_dictionary.json`: what each emotion sounds like in the voice and in the birdsong, and how well each is told apart.

These are made by the scripts in `tools/`.

## Licences

The parts that come from CREMA-D are a derived database shared under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/), and their contents under the [Database Contents License 1.0](https://opendatacommons.org/licenses/dbcl/1-0/), as CREMA-D itself is:
Cao H, Cooper DG, Keutmann MK, Gur RC, Nenkova A, Verma R. CREMA-D: Crowd-sourced Emotional Multimodal Actors Dataset. IEEE Transactions on Affective Computing, 2014;5(4):377-390.

The parts that come from AudioMNIST are used under its MIT License (Copyright (c) 2018 soerenab):
Becker S, Vielhaben J, Ackermann M, Mueller KR, Lapuschkin S, Samek W. AudioMNIST: Exploring Explainable Artificial Intelligence for audio analysis on a simple benchmark. Journal of the Franklin Institute, 2023. doi:10.1016/j.jfranklin.2023.11.038
