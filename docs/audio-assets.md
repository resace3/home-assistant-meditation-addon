# Audio assets, source, and licensing

## What is bundled

The App ships 11 compact mono PCM WAV files (about 10.5 MB total):

- five actual spoken British-English meditation introductions;
- five original seamless ambient loops;
- one original end chime.

There is no runtime cloud request, paid recording, commercial narrator, remote
audio URL, or bundled speech model. Browser playback is entirely local.

## Spoken guidance provenance and license

The text in `scripts/guidance/*.txt` was written specifically for this project
and is licensed under the repository MIT License. Speech was rendered offline
with Piper 1.4.2 and the `en_GB-cori-medium` British female voice.

The [Piper voices repository](https://huggingface.co/rhasspy/piper-voices) declares
the model MIT-licensed. Its own Cori model card says it was trained from scratch
on public-domain LibriVox recordings. The exact pinned source is:

`rhasspy/piper-voices@e21c7de8d4eab79b902f0d61e662b3f21664b8d2/en/en_GB/cori/medium`

Model SHA-256:
`1899f98e5fb8310154f3c2973f4b8a929ba7245e722b3d3a85680b833d95f10d`

The spoken WAVs are distributed under the MIT terms with
`meditation/app/static/audio/PIPER-CORI-NOTICE.md` retained. They are **not
CC0**. Redistribution is allowed with the notice. Piper is GPL-3.0 software used
only as a development tool; neither Piper nor the 63.5 MB model is shipped.

## Spoken inventory

| File | Words | Duration | Delivered pace | SHA-256 |
| --- | ---: | ---: | ---: | --- |
| `guidance/calm_relax.wav` | 99 | 39.277 s | 151.2 WPM | `a0787a8b5a781fb666d850a22d960314c5b53e7fca26314da74773f4047e1060` |
| `guidance/deep_sleep.wav` | 104 | 40.658 s | 153.5 WPM | `0028098fc6ba24479eafb6bf1cd2864310d087e49e264fefd072e3da51262a75` |
| `guidance/focus_clarity.wav` | 106 | 41.645 s | 152.7 WPM | `caea294998109e0a3a641baf919bb76413641c93ff5165c4365ba602e2cef1f7` |
| `guidance/stress_relief.wav` | 107 | 42.388 s | 151.5 WPM | `1863bd7bcfedaf89da3ce58958aa70aa631a7b6cebf1ce961c8458e3ebf15338` |
| `guidance/body_scan.wav` | 106 | 43.003 s | 147.9 WPM | `b6e0effffff47516d2fe19dde43a0aa5a5fc05a6f83cea1f869d08fde666a680` |

Piper settings are recorded in `scripts/generate_audio.py`: per-track length
scales `1.275`, `1.350`, `1.265`, `1.435`, and `1.250`; noise scale `0.5`;
phoneme-width noise `0.6`; normalization enabled; volume `0.82`. The natural
delivered pace stays inside 145–160 WPM without speeding speech up to fit a
fixed scene or adding long artificial pauses.

## Original ambience and chime

`ambient/*.wav` and `chime.wav` are generated only from mathematical waveforms
and fixed pseudorandom seeds by the Python standard library. No sample, model,
recording, or downloaded input is used. These six files are dedicated CC0 1.0:

- attribution required: no;
- redistribution allowed: yes, including modified/commercial copies.

The ambience uses Fourier components that complete integer cycles over each
eight-second file, giving a clean browser loop boundary.

| File | Duration | SHA-256 |
| --- | ---: | --- |
| `ambient/gentle_rain.wav` | 8.0 s | `6984f1f7d065eef806f8f71838fa833922ec1552d419203a7d4f0a39053eff81` |
| `ambient/ocean_waves.wav` | 8.0 s | `f68a93019739705b2a4945a8009232c5bf7b84744a287cb028443399b48e75fc` |
| `ambient/night_ambience.wav` | 8.0 s | `ef478229496f67dc5a1af89a0b47dfbc3f32e972414f8bb299aeb9203e7bc08d` |
| `ambient/forest.wav` | 8.0 s | `b9a8453118db9553ab43bc36139ecc9cf8a1c18ca0d497179ec0e9f1d91fbd47` |
| `ambient/soft_brown_noise.wav` | 8.0 s | `8662ec64eebe59b709424a83089dee0348c52707f96c5d240b86eee698582d51` |
| `chime.wav` | 3.5 s | `81b20ea23f1d21a4d3001c0131d884de09ef67c8c594d7906a5e1ff870ec09a7` |

## Reproduction

Speech rendering is a development operation, never a container/runtime step:

```bash
python -m venv .voice-venv
. .voice-venv/bin/activate
python -m pip install piper-tts==1.4.2
python scripts/generate_audio.py --download-voice
python scripts/validate.py --audio-only
```

On PowerShell, activate with `.voice-venv\Scripts\Activate.ps1`. The generator
downloads the model/config/model card into the user cache, verifies all three
SHA-256 hashes, renders the original scripts, and regenerates deterministic
ambience/chime. The model is not copied into the repository or image.

Piper's natural synthesis includes controlled model noise, so a fresh spoken
render can differ byte-for-byte while preserving the pinned script, voice,
settings, pace, and license chain. `manifest.json` records hashes for the exact
reviewed WAVs committed here; update it only after listening and validation.

## Replacing an asset

Only use media the repository owner can redistribute. Keep paths allowlisted;
do not add a generic filesystem or URL player. Update the media, catalog license
metadata, manifest, attribution notice, docs, tests, and image-size review in one
change. “Free download” is not a license.
