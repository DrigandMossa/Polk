# Polk: Speech to Birdsong

Polk turns speech into birdsong. You record your voice or pick an audio file, and the program follows the pitch and rhythm of your speech, moves it up into a bird's range and sings it back as a synthesized birdsong. It then compares the birdsong with a set of known animal calls and tells you which call it sounds most like and what that call means to the animal.

## What it does

- **Record or load speech:** record from your microphone, or open a WAV, MP3, FLAC, OGG or M4A file.
- **Make birdsong:** sliders set the octave shift, how smoothly notes glide and how much chirp vibrato there is. Notes can snap to a pentatonic scale. The result is saved as a WAV file.
- **Compare side by side:** three columns show the waveform and spectrogram of the original speech, the birdsong, and the closest animal call. Each column has its own Play button and a volume slider you can move while it plays.
- **Find the closest animal call:** the birdsong is scored on pitch, bandwidth and length against nine calls from six animals: Zebra Finch, Black-capped Chickadee, Northern Cardinal, Bottlenose Dolphin, Gunnison's Prairie Dog and Domestic Cat. The program shows the best match, how well it fits and what the call means.
- **Find the closest call with no known meaning:** the birdsong is also scored against five calls whose meaning is not documented: a European Starling's mimicry, a Humpback Whale's song unit, a Common Frog's croak, a Cicada's buzz and a Barn Owl's screech. The program shows the closest one and how well it fits, and its own Play button and volume slider play a synthesized call shaped to that call's pitch and timing.
- **Hear a real recording:** when you are online, the program pulls a public Zebra Finch recording from [xeno-canto](https://xeno-canto.org) to play in the third column. Offline, it plays a synthesized reference call instead.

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

## Files

- `speech_to_birdsong_gui.py`: the program.
- `windows/launcher.py` and `windows/Polk.spec`: how Polk.exe is built.
- `.github/workflows/windows-exe.yml`: builds Polk.exe on Windows, checks that it converts a test sound and opens its window, and puts the zip on the Releases page.
