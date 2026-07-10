#!/usr/bin/env python3
"""Validate Home Assistant metadata, packaging, documentation, and audio."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import struct
import sys
import wave
from pathlib import Path, PurePosixPath
from typing import Any

import yaml


ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "meditation"
AUDIO = APP / "app" / "static" / "audio"


class Checks:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.passed = 0

    def require(self, condition: bool, message: str) -> None:
        if condition:
            self.passed += 1
        else:
            self.errors.append(message)


def load_yaml(path: Path, checks: Checks) -> Any:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as error:  # validation must report malformed files cleanly
        checks.errors.append(f"{path.relative_to(ROOT)} is not valid YAML: {error}")
        return {}


def validate_audio(checks: Checks) -> None:
    manifest_path = AUDIO / "manifest.json"
    checks.require(manifest_path.is_file(), "audio/manifest.json is missing")
    if not manifest_path.is_file():
        return
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        checks.errors.append(f"audio manifest is invalid: {error}")
        return

    assets = manifest.get("assets")
    checks.require(
        isinstance(assets, list) and len(assets) == 11,
        "audio manifest must list exactly 11 assets",
    )
    if not isinstance(assets, list):
        return

    expected = {
        "guidance/calm_relax.wav",
        "guidance/deep_sleep.wav",
        "guidance/focus_clarity.wav",
        "guidance/stress_relief.wav",
        "guidance/body_scan.wav",
        "ambient/gentle_rain.wav",
        "ambient/ocean_waves.wav",
        "ambient/night_ambience.wav",
        "ambient/forest.wav",
        "ambient/soft_brown_noise.wav",
        "chime.wav",
    }
    listed: set[str] = set()
    for entry in assets:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            checks.errors.append("audio manifest contains a malformed entry")
            continue
        relative = entry["path"]
        pure = PurePosixPath(relative)
        checks.require(
            not pure.is_absolute() and ".." not in pure.parts,
            f"unsafe audio path: {relative}",
        )
        listed.add(relative)
        path = AUDIO.joinpath(*pure.parts)
        checks.require(path.is_file(), f"missing audio asset: {relative}")
        if not path.is_file():
            continue
        actual_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        checks.require(
            actual_hash == entry.get("sha256"), f"SHA-256 mismatch for {relative}"
        )
        try:
            with wave.open(str(path), "rb") as handle:
                channels = handle.getnchannels()
                width = handle.getsampwidth()
                rate = handle.getframerate()
                count = handle.getnframes()
                compression = handle.getcomptype()
                raw = handle.readframes(count)
        except (wave.Error, OSError) as error:
            checks.errors.append(f"invalid WAV {relative}: {error}")
            continue
        checks.require(channels == 1, f"{relative} must be mono")
        checks.require(width == 2, f"{relative} must use 16-bit PCM")
        expected_rate = int(entry.get("sample_rate_hz", -1))
        checks.require(rate == expected_rate, f"sample-rate mismatch for {relative}")
        checks.require(compression == "NONE", f"{relative} must be uncompressed PCM")
        expected_duration = float(entry.get("duration_seconds", -1))
        checks.require(
            abs(count / rate - expected_duration) <= 1 / rate,
            f"duration mismatch for {relative}",
        )
        samples = struct.unpack(f"<{count}h", raw)
        rms = math.sqrt(sum(sample * sample for sample in samples) / max(1, count))
        peak = max((abs(sample) for sample in samples), default=0)
        checks.require(rms > 20, f"{relative} appears silent")
        checks.require(peak < 32767, f"{relative} contains clipped PCM samples")
        if relative.startswith("guidance/"):
            checks.require(
                entry.get("kind") == "spoken_guidance",
                f"{relative} must be marked spoken guidance",
            )
            checks.require(
                rate == 22_050, f"{relative} spoken guidance must be 22.05 kHz"
            )
            checks.require(
                "CC0" not in str(entry.get("license", "")),
                f"{relative} must not be mislabeled CC0",
            )
            script_value = entry.get("script")
            checks.require(
                isinstance(script_value, str),
                f"{relative} script provenance is missing",
            )
            if isinstance(script_value, str):
                script_path = ROOT / script_value
                checks.require(
                    script_path.is_file(), f"spoken script is missing for {relative}"
                )
                if script_path.is_file():
                    script_bytes = script_path.read_bytes()
                    script_text = script_bytes.decode("utf-8")
                    script_hash = hashlib.sha256(script_bytes).hexdigest()
                    words = re.findall(r"\b[\w’'-]+\b", script_text)
                    delivered_wpm = len(words) / (count / rate) * 60.0
                    checks.require(
                        script_hash == entry.get("script_sha256"),
                        f"script SHA-256 mismatch for {relative}",
                    )
                    checks.require(
                        len(words) == entry.get("word_count"),
                        f"script word count mismatch for {relative}",
                    )
                    checks.require(
                        145.0 <= delivered_wpm <= 160.0,
                        f"{relative} pace is {delivered_wpm:.1f} WPM, outside 145–160",
                    )
                    checks.require(
                        abs(delivered_wpm - float(entry.get("delivered_wpm", -1)))
                        <= 0.1,
                        f"manifest WPM mismatch for {relative}",
                    )
            checks.require(
                30.0 <= count / rate <= 90.0,
                f"{relative} spoken guidance duration is unreasonable",
            )
            checks.require(
                entry.get("voice_model") == "Piper en_GB-cori-medium",
                f"voice provenance mismatch for {relative}",
            )
        elif relative.startswith("ambient/") and count > 2:
            checks.require(
                entry.get("license") == "CC0-1.0",
                f"{relative} ambience must retain CC0 license",
            )
            deltas = sorted(
                abs(right - left) for left, right in zip(samples, samples[1:])
            )
            typical_high_delta = deltas[min(len(deltas) - 1, int(len(deltas) * 0.999))]
            seam_delta = abs(samples[-1] - samples[0])
            checks.require(
                seam_delta <= max(512, typical_high_delta * 1.1),
                f"{relative} loop boundary exceeds normal waveform delta",
            )

    checks.require(
        listed == expected,
        f"audio inventory differs: expected {sorted(expected)}, got {sorted(listed)}",
    )
    actual_wavs = {path.relative_to(AUDIO).as_posix() for path in AUDIO.rglob("*.wav")}
    checks.require(
        actual_wavs == expected, "unmanifested or missing WAV files detected"
    )
    checks.require((AUDIO / "LICENSE.md").is_file(), "audio license is missing")
    checks.require(
        (AUDIO / "PIPER-CORI-NOTICE.md").is_file(),
        "spoken guidance provenance notice is missing",
    )
    if (AUDIO / "LICENSE.md").is_file():
        license_text = (AUDIO / "LICENSE.md").read_text(encoding="utf-8")
        checks.require(
            "not" in license_text.lower() and "CC0" in license_text,
            "license must distinguish spoken guidance from CC0 assets",
        )


def validate_metadata(checks: Checks) -> None:
    required_files = (
        "README.md",
        "LICENSE",
        "repository.yaml",
        "meditation/config.yaml",
        "meditation/.dockerignore",
        "meditation/Dockerfile",
        "meditation/run.sh",
        "meditation/icon.png",
        "meditation/logo.png",
        "meditation/frontend/package-lock.json",
        "docs/architecture.md",
        "docs/installation.md",
        "docs/database.md",
        "docs/privacy.md",
        "docs/security.md",
        "docs/audio-assets.md",
        "docs/troubleshooting.md",
        "docs/ui-reference.md",
    )
    for relative in required_files:
        checks.require(
            (ROOT / relative).is_file(), f"required file missing: {relative}"
        )

    config = load_yaml(APP / "config.yaml", checks)
    if isinstance(config, dict):
        checks.require(
            config.get("name") == "Meditation", "config name must be Meditation"
        )
        checks.require(
            config.get("slug") == "meditation", "config slug must be meditation"
        )
        checks.require(
            bool(re.fullmatch(r"\d+\.\d+\.\d+", str(config.get("version", "")))),
            "config version must be semantic x.y.z",
        )
        checks.require(
            set(config.get("arch", [])) == {"aarch64", "amd64"},
            "config arch must be exactly aarch64 and amd64",
        )
        checks.require(config.get("ingress") is True, "Ingress must be enabled")
        checks.require(
            "ingress_port" not in config,
            "default Ingress port must be omitted for current App metadata",
        )
        checks.require(
            config.get("panel_icon") == "mdi:meditation",
            "panel icon must be mdi:meditation",
        )
        checks.require("watchdog" not in config, "obsolete watchdog metadata is forbidden")
        for default_key in ("boot", "startup", "options", "schema"):
            checks.require(
                default_key not in config,
                f"default metadata key {default_key} should be omitted",
            )
        checks.require(
            config.get("homeassistant_api") is True, "homeassistant_api must be true"
        )
        checks.require(
            not config.get("hassio_api", False),
            "hassio_api is unnecessary and must remain disabled",
        )
        checks.require(
            "hassio_role" not in config, "Supervisor API role is unnecessary"
        )
        checks.require("ports" not in config, "Ingress port must not be host-mapped")
        checks.require(
            not config.get("host_network", False), "host network must remain disabled"
        )
        checks.require(
            not config.get("full_access", False), "full access must remain disabled"
        )
        checks.require(
            "privileged" not in config, "privileged capabilities are not allowed"
        )
        checks.require("map" not in config, "host filesystem maps are not needed")
        checks.require(
            config.get("backup") == "cold",
            "SQLite-safe cold backup must remain enabled",
        )
        environment = config.get("environment", {})
        checks.require(
            environment.get("MEDITATION_ALLOW_DIRECT") == "false",
            "production direct access must be false",
        )

    repository = load_yaml(ROOT / "repository.yaml", checks)
    if isinstance(repository, dict):
        checks.require(
            repository.get("name") == "Home Assistant Meditation Apps",
            "repository name is incorrect",
        )
        checks.require(
            repository.get("url")
            == "https://github.com/resace3/home-assistant-meditation-addon",
            "repository URL is incorrect",
        )
        checks.require(
            bool(repository.get("maintainer")), "repository maintainer is required"
        )

    deprecated = [
        path for path in (APP / "build.yaml", APP / "build.yml") if path.exists()
    ]
    checks.require(
        not deprecated,
        "deprecated meditation/build.yaml or build.yml must not be present",
    )


def validate_build_files(checks: Checks) -> None:
    dockerfile = (APP / "Dockerfile").read_text(encoding="utf-8")
    checks.require(
        "ARG BUILD_FROM" not in dockerfile,
        "Dockerfile must not depend on removed BUILD_FROM injection",
    )
    checks.require(
        bool(
            re.search(
                r"^FROM ghcr\.io/home-assistant/base:3\.23@sha256:[0-9a-f]{64}$",
                dockerfile,
                re.MULTILINE,
            )
        ),
        "runtime base must be digest-pinned",
    )
    checks.require(
        bool(
            re.search(
                r"^FROM node:22\.17\.0-alpine3\.22@sha256:[0-9a-f]{64} AS frontend-build$",
                dockerfile,
                re.MULTILINE,
            )
        ),
        "frontend base must be digest-pinned",
    )
    checks.require(
        "ARG BUILD_VERSION" in dockerfile and "ARG BUILD_ARCH" in dockerfile,
        "Home Assistant build args are missing",
    )
    for label in ("io.hass.version", "io.hass.type", "io.hass.arch"):
        checks.require(label in dockerfile, f"Dockerfile label missing: {label}")
    checks.require("npm ci" in dockerfile, "Dockerfile must use npm ci")
    checks.require(
        "/frontend/dist/" in dockerfile, "Dockerfile must copy isolated frontend dist"
    )
    dockerignore = (APP / ".dockerignore").read_text(encoding="utf-8")
    checks.require(
        "frontend/node_modules/" in dockerignore,
        "Docker context must exclude host node_modules",
    )
    checks.require(
        "frontend/dist/" in dockerignore,
        "Docker context must exclude local frontend dist",
    )
    checks.require(
        "__pycache__" in dockerignore,
        "Docker context must exclude Python bytecode caches",
    )
    checks.require(
        "su-exec meditation:meditation" in (APP / "run.sh").read_text(encoding="utf-8"),
        "runtime must drop privileges",
    )
    run_bytes = (APP / "run.sh").read_bytes()
    checks.require(b"\r\n" not in run_bytes, "run.sh must use LF line endings")
    run_text = run_bytes.decode("utf-8")
    checks.require(
        run_text.startswith("#!/usr/bin/with-contenv bash"),
        "run.sh must load the s6 container environment",
    )
    checks.require(
        "--no-proxy-headers" in run_text,
        "Uvicorn proxy rewriting must remain disabled for raw-peer Ingress checks",
    )
    checks.require("--port 8099" in run_text, "Uvicorn must bind port 8099")

    requirements = (APP / "requirements.txt").read_text(encoding="utf-8").splitlines()
    requirement_pattern = re.compile(
        r"^[A-Za-z0-9_.-]+(?:\[[A-Za-z0-9_.,-]+\])?==\d[^\s]*$"
    )
    for line in requirements:
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            checks.require(
                bool(requirement_pattern.fullmatch(stripped)),
                f"unlocked Python requirement: {stripped}",
            )

    package_path = APP / "frontend" / "package.json"
    if package_path.is_file():
        package = json.loads(package_path.read_text(encoding="utf-8"))
        for group in ("dependencies", "devDependencies"):
            for name, version in package.get(group, {}).items():
                pinned = bool(
                    re.fullmatch(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?", str(version))
                )
                checks.require(
                    pinned,
                    f"frontend dependency must be exactly pinned: {name}={version}",
                )
    lock_path = APP / "frontend" / "package-lock.json"
    if lock_path.is_file():
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
        checks.require(
            lock.get("lockfileVersion") in {3}, "frontend lockfileVersion must be 3"
        )


def validate_docs_and_secrets(checks: Checks) -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for phrase in (
        "Space",
        "/data/meditation.db",
        "Recorder",
        "local-first",
        "Backup",
        "Uninstallation",
        "sensor.meditation_total_minutes_today",
        "meditation_session_started",
        "CC0",
    ):
        checks.require(
            phrase.lower() in readme.lower(), f"README topic missing: {phrase}"
        )

    markdown_link = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
    for path in [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]:
        text = path.read_text(encoding="utf-8")
        for target in markdown_link.findall(text):
            clean = target.strip().split("#", 1)[0]
            if not clean or clean.startswith(("http://", "https://", "mailto:")):
                continue
            checks.require(
                (path.parent / clean).resolve().exists(),
                f"broken local link in {path.relative_to(ROOT)}: {target}",
            )

    secret_patterns = (
        re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"),
        re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
        re.compile(r"(?i)authorization\s*:\s*bearer\s+[A-Za-z0-9._~-]{16,}"),
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
        re.compile(
            r"(?i)\b(?:api[_-]?key|password|secret)\s*[:=]\s*['\"][^'$<{][^'\"]{11,}['\"]"
        ),
    )
    ignored_parts = {".git", "node_modules", ".venv", "dist", "__pycache__"}
    text_suffixes = {
        ".py",
        ".ts",
        ".tsx",
        ".js",
        ".json",
        ".yaml",
        ".yml",
        ".md",
        ".sh",
        ".txt",
        ".css",
        ".html",
    }
    for current, directories, filenames in os.walk(ROOT):
        directories[:] = [name for name in directories if name not in ignored_parts]
        for filename in filenames:
            path = Path(current) / filename
            if path.suffix.lower() not in text_suffixes:
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            for pattern in secret_patterns:
                checks.require(
                    not pattern.search(text),
                    f"possible committed secret in {path.relative_to(ROOT)}",
                )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio-only", action="store_true")
    args = parser.parse_args()
    checks = Checks()
    validate_audio(checks)
    if not args.audio_only:
        validate_metadata(checks)
        validate_build_files(checks)
        validate_docs_and_secrets(checks)
    if checks.errors:
        print(
            f"Validation failed ({len(checks.errors)} errors, {checks.passed} checks passed):",
            file=sys.stderr,
        )
        for error in checks.errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(f"Validation passed: {checks.passed} checks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
