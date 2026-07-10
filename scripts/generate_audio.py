#!/usr/bin/env python3
"""Generate the bundled meditation audio with documented provenance.

Ambient tracks and the chime use deterministic standard-library synthesis.
Spoken guidance uses a development-only Piper install and a pinned British
voice model; neither Piper nor the model is shipped in the Home Assistant App.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import random
import struct
import urllib.request
import wave
from pathlib import Path
from typing import Callable


SAMPLE_RATE = 16_000
TAU = math.tau
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "meditation" / "app" / "static" / "audio"
GUIDANCE_SOURCE = ROOT / "scripts" / "guidance"
PIPER_VERSION = "1.4.2"
PIPER_VOICE_REVISION = "e21c7de8d4eab79b902f0d61e662b3f21664b8d2"
PIPER_VOICE_ROOT = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/"
    + PIPER_VOICE_REVISION
    + "/en/en_GB/cori/medium"
)
PIPER_VOICE_FILES = {
    "en_GB-cori-medium.onnx": "1899f98e5fb8310154f3c2973f4b8a929ba7245e722b3d3a85680b833d95f10d",
    "en_GB-cori-medium.onnx.json": "e262c16d7f192f69d4edd6b4ef8a5915379e67495fcc402f1ab15eeb33da3d36",
    "MODEL_CARD": "38d76dfde845837b184668f8bab1c6426ad740b1af0fcebc349037822739e536",
}
GUIDANCE_SPECS = {
    "calm_relax.wav": ("calm_relax.txt", 1.275),
    "deep_sleep.wav": ("deep_sleep.txt", 1.350),
    "focus_clarity.wav": ("focus_clarity.txt", 1.265),
    "stress_relief.wav": ("stress_relief.txt", 1.435),
    "body_scan.wav": ("body_scan.txt", 1.250),
}


def clamp(value: float) -> float:
    return max(-1.0, min(1.0, value))


def smoothstep(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return value * value * (3.0 - 2.0 * value)


def bell(t: float, start: float, frequency: float, amplitude: float = 0.28) -> float:
    """A soft, original three-part bell with a click-free attack."""
    local = t - start
    if local < 0.0 or local > 3.2:
        return 0.0
    attack = smoothstep(min(local / 0.025, 1.0))
    decay = math.exp(-1.7 * local)
    shimmer = (
        math.sin(TAU * frequency * local)
        + 0.33 * math.sin(TAU * frequency * 2.01 * local + 0.2)
        + 0.16 * math.sin(TAU * frequency * 3.87 * local + 0.6)
    )
    return amplitude * attack * decay * shimmer / 1.49


def write_wav(path: Path, duration: float, sample: Callable[[float], float]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = bytearray()
    count = round(duration * SAMPLE_RATE)
    for index in range(count):
        value = int(round(clamp(sample(index / SAMPLE_RATE)) * 32767.0))
        frames.extend(struct.pack("<h", value))
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(frames)


def periodic_texture(
    *,
    duration: float,
    seed: int,
    partials: int,
    minimum_hz: float,
    maximum_hz: float,
    slope: float,
    amplitude: float,
) -> Callable[[float], float]:
    """Create deterministic periodic colored noise using a Fourier series."""
    rng = random.Random(seed)
    minimum_cycle = max(1, math.ceil(minimum_hz * duration))
    maximum_cycle = max(minimum_cycle, math.floor(maximum_hz * duration))
    components: list[tuple[float, float, float]] = []
    normalizer = 0.0
    for _ in range(partials):
        cycle = rng.randint(minimum_cycle, maximum_cycle)
        frequency = cycle / duration
        weight = (max(frequency, 1.0) / max(minimum_hz, 1.0)) ** (-slope)
        phase = rng.random() * TAU
        components.append((frequency, phase, weight))
        normalizer += weight
    scale = amplitude * math.sqrt(len(components)) / max(normalizer, 1e-9)

    def sample(t: float) -> float:
        return scale * sum(
            weight * math.sin(TAU * frequency * t + phase)
            for frequency, phase, weight in components
        )

    return sample


def ambient_tracks() -> dict[str, tuple[float, Callable[[float], float]]]:
    duration = 8.0
    rain = periodic_texture(
        duration=duration,
        seed=1101,
        partials=180,
        minimum_hz=180.0,
        maximum_hz=6_200.0,
        slope=0.12,
        amplitude=0.16,
    )
    surf = periodic_texture(
        duration=duration,
        seed=2202,
        partials=90,
        minimum_hz=35.0,
        maximum_hz=900.0,
        slope=0.65,
        amplitude=0.14,
    )
    night = periodic_texture(
        duration=duration,
        seed=3303,
        partials=55,
        minimum_hz=120.0,
        maximum_hz=4_800.0,
        slope=0.35,
        amplitude=0.055,
    )
    breeze = periodic_texture(
        duration=duration,
        seed=4404,
        partials=70,
        minimum_hz=45.0,
        maximum_hz=1_400.0,
        slope=0.72,
        amplitude=0.075,
    )
    brown = periodic_texture(
        duration=duration,
        seed=5505,
        partials=150,
        minimum_hz=24.0,
        maximum_hz=1_300.0,
        slope=1.05,
        amplitude=0.18,
    )

    def gentle_rain(t: float) -> float:
        pulse = (
            0.72
            + 0.18 * math.sin(TAU * t / duration)
            + 0.10 * math.sin(TAU * 3 * t / duration + 0.8)
        )
        return rain(t) * pulse

    def ocean_waves(t: float) -> float:
        swell = 0.38 + 0.62 * smoothstep(
            (1.0 + math.sin(TAU * 2 * t / duration - math.pi / 2)) / 2
        )
        undertone = 0.04 * math.sin(TAU * 7 * t / duration) + 0.025 * math.sin(
            TAU * 13 * t / duration + 0.7
        )
        return surf(t) * swell + undertone

    def night_ambience(t: float) -> float:
        crickets = (
            0.018
            * math.sin(TAU * 2_430.0 * t)
            * (0.5 + 0.5 * math.sin(TAU * 9 * t / duration))
        )
        owl = bell(t, 2.0, 295.0, 0.045) + bell(t, 5.9, 246.0, 0.04)
        return night(t) + crickets + owl

    def forest(t: float) -> float:
        leaves = breeze(t) * (
            0.58
            + 0.25 * math.sin(TAU * t / duration)
            + 0.17 * math.sin(TAU * 4 * t / duration + 1.1)
        )
        birds = (
            0.025
            * math.sin(TAU * 1_760.0 * t)
            * max(0.0, math.sin(TAU * 5 * t / duration)) ** 8
            + 0.018
            * math.sin(TAU * 2_180.0 * t + 0.3)
            * max(0.0, math.sin(TAU * 7 * t / duration + 1.0)) ** 10
        )
        return leaves + birds

    def soft_brown_noise(t: float) -> float:
        return brown(t) + 0.025 * math.sin(TAU * 11 * t / duration)

    return {
        "gentle_rain.wav": (duration, gentle_rain),
        "ocean_waves.wav": (duration, ocean_waves),
        "night_ambience.wav": (duration, night_ambience),
        "forest.wav": (duration, forest),
        "soft_brown_noise.wav": (duration, soft_brown_noise),
    }


def download_piper_voice(cache: Path) -> tuple[Path, Path]:
    """Download the pinned development-only voice files after hash checks."""
    cache.mkdir(parents=True, exist_ok=True)
    for filename, expected_hash in PIPER_VOICE_FILES.items():
        destination = cache / filename
        if destination.is_file() and digest(destination) == expected_hash:
            continue
        temporary = destination.with_suffix(destination.suffix + ".part")
        urllib.request.urlretrieve(f"{PIPER_VOICE_ROOT}/{filename}", temporary)
        if digest(temporary) != expected_hash:
            temporary.unlink(missing_ok=True)
            raise RuntimeError(
                f"Downloaded Piper voice file failed SHA-256: {filename}"
            )
        temporary.replace(destination)
    return cache / "en_GB-cori-medium.onnx", cache / "en_GB-cori-medium.onnx.json"


def synthesize_spoken_guidance(
    output: Path,
    model_path: Path,
    config_path: Path,
) -> list[Path]:
    """Synthesize the five original scripts with the pinned Cori voice."""
    try:
        from importlib.metadata import version

        from piper import PiperVoice, SynthesisConfig
    except ImportError as error:
        raise RuntimeError(
            f"Install development dependency piper-tts=={PIPER_VERSION} to render speech"
        ) from error
    installed_version = version("piper-tts")
    if installed_version != PIPER_VERSION:
        raise RuntimeError(
            f"Expected piper-tts=={PIPER_VERSION}, found {installed_version}"
        )
    if digest(model_path) != PIPER_VOICE_FILES[model_path.name]:
        raise RuntimeError("Piper voice model SHA-256 does not match pinned provenance")
    if digest(config_path) != PIPER_VOICE_FILES[config_path.name]:
        raise RuntimeError(
            "Piper voice config SHA-256 does not match pinned provenance"
        )

    voice = PiperVoice.load(model_path, config_path)
    written: list[Path] = []
    for filename, (script_filename, length_scale) in GUIDANCE_SPECS.items():
        text = (GUIDANCE_SOURCE / script_filename).read_text(encoding="utf-8").strip()
        path = output / "guidance" / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        synthesis = SynthesisConfig(
            length_scale=length_scale,
            noise_scale=0.5,
            noise_w_scale=0.6,
            normalize_audio=True,
            volume=0.82,
        )
        with wave.open(str(path), "wb") as wav_file:
            voice.synthesize_wav(text, wav_file, syn_config=synthesis)
        written.append(path)
    return written


def generate(
    output: Path,
    piper_model: Path | None = None,
    piper_config: Path | None = None,
) -> list[Path]:
    written: list[Path] = []
    if piper_model is not None and piper_config is not None:
        written.extend(synthesize_spoken_guidance(output, piper_model, piper_config))
    else:
        for filename in GUIDANCE_SPECS:
            path = output / "guidance" / filename
            if not path.is_file():
                raise RuntimeError(
                    "Spoken guidance is missing. Re-run with --download-voice or "
                    "--piper-model/--piper-config."
                )
            written.append(path)
    for filename, (duration, sample) in ambient_tracks().items():
        path = output / "ambient" / filename
        write_wav(path, duration, sample)
        written.append(path)
    chime_path = output / "chime.wav"
    write_wav(
        chime_path,
        3.5,
        lambda t: (
            bell(t, 0.08, 523.25, 0.28)
            + bell(t, 0.45, 659.25, 0.20)
            + bell(t, 0.82, 783.99, 0.16)
        ),
    )
    written.append(chime_path)
    return written


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--download-voice",
        action="store_true",
        help="download the pinned development voice to the cache and render speech",
    )
    parser.add_argument(
        "--voice-cache",
        type=Path,
        default=Path.home() / ".cache" / "meditation-piper-cori",
    )
    parser.add_argument("--piper-model", type=Path)
    parser.add_argument("--piper-config", type=Path)
    args = parser.parse_args()
    piper_model = args.piper_model
    piper_config = args.piper_config
    if args.download_voice:
        piper_model, piper_config = download_piper_voice(args.voice_cache.resolve())
    if (piper_model is None) != (piper_config is None):
        parser.error("--piper-model and --piper-config must be supplied together")
    paths = generate(
        args.output.resolve(),
        piper_model.resolve() if piper_model else None,
        piper_config.resolve() if piper_config else None,
    )
    for path in paths:
        print(f"{path.relative_to(args.output.resolve()).as_posix()}  {digest(path)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
