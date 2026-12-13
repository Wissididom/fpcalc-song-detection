"""
Runs fpcalc-gen and the CLI on generated audio. Needs fpcalc and ffmpeg.
"""
import os
import shutil
import subprocess
import sys
import wave

import numpy
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RATE = 11025

pytestmark = pytest.mark.skipif(
    not (shutil.which("fpcalc") and shutil.which("ffmpeg")), reason="needs fpcalc and ffmpeg"
)


def make_song(seed, seconds):
    """A random sequence of 3-note chords, 4 per second. Different seeds give different songs."""
    rng = numpy.random.default_rng(seed)
    t = numpy.arange(int(RATE * 0.25)) / RATE
    chords = []
    for _ in range(int(seconds * 4)):
        notes = 220 * 2 ** (rng.integers(0, 24, size=3) / 12)
        chords.append(sum(numpy.sin(2 * numpy.pi * f * t) for f in notes) / 3)
    return numpy.concatenate(chords)


def write_wav(path, samples):
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((numpy.clip(samples, -1, 1) * 20000).astype("<i2").tobytes())


def to_mp3(wav, mp3):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(wav), str(mp3)], check=True)


def parse_timestamp(timestamp):
    hours, minutes, seconds = map(int, timestamp.split(":"))
    return hours * 3600 + minutes * 60 + seconds


def test_finds_songs_at_their_positions(tmp_path):
    songs = {"Artist/Song A": 1, "Artist/Song B": 2, "Song C": 3, "Not Played": 4}
    audio = {name: make_song(seed, 60) for name, seed in songs.items()}
    for name, samples in audio.items():
        (tmp_path / "songs" / name).parent.mkdir(parents=True, exist_ok=True)
        write_wav(tmp_path / "tmp.wav", samples)
        to_mp3(tmp_path / "tmp.wav", tmp_path / "songs" / f"{name}.mp3")

    # 5 minutes of quiet noise; Song C starts 40 s before the end and is cut off
    mix = numpy.random.default_rng(9).normal(0, 0.05, RATE * 300)
    played = {"Artist/Song A": 20, "Artist/Song B": 110, "Song C": 260}
    for name, start in played.items():
        samples = audio[name][: len(mix) - start * RATE]
        mix[start * RATE : start * RATE + len(samples)] += samples
    write_wav(tmp_path / "vod.wav", mix)

    subprocess.run([os.path.join(ROOT, "fpcalc-gen")], cwd=tmp_path, check=True, capture_output=True)
    result = subprocess.run(
        [sys.executable, "-m", "fpcalc_song_detection", "-sf", "vod.wav", "--seconds"],
        cwd=tmp_path, check=True, capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": ROOT},
    )

    lines = result.stdout.splitlines()
    found = [line.split(" - ", 1) for line in lines]
    assert [name for _, name in found] == list(played)
    for (timestamp, name) in found:
        assert abs(parse_timestamp(timestamp) - played[name]) <= 1, lines
    # progress goes to stderr, not into the song list
    assert "Calculating fingerprint" in result.stderr
