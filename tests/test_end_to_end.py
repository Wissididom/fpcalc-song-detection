"""
Runs the generate and search commands on generated audio. Needs fpcalc; with
ffmpeg, the songs are also converted to MP3 to test a compressed format.
"""
import json
import os
import shutil
import subprocess
import sys
import wave

import numpy
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RATE = 11025

pytestmark = pytest.mark.skipif(not shutil.which("fpcalc"), reason="needs fpcalc")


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


def save_song(path, samples):
    """Save as path + ".mp3" if ffmpeg is available, else as path + ".wav"."""
    if not shutil.which("ffmpeg"):
        write_wav(f"{path}.wav", samples)
        return
    wav = f"{path}.tmp.wav"
    write_wav(wav, samples)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", wav, f"{path}.mp3"], check=True)
    os.remove(wav)


def run_cli(cwd, *args):
    return subprocess.run(
        [sys.executable, "-m", "fpcalc_song_detection", *args],
        cwd=cwd, check=True, capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": ROOT},
    )


def parse_timestamp(timestamp):
    hours, minutes, seconds = map(int, timestamp.split(":"))
    return hours * 3600 + minutes * 60 + seconds


def test_finds_songs_at_their_positions(tmp_path):
    songs = {"Artist/Song A": 1, "Artist/Song B": 2, "Song C": 3, "Not Played": 4}
    audio = {name: make_song(seed, 60) for name, seed in songs.items()}
    for name, samples in audio.items():
        (tmp_path / "songs" / name).parent.mkdir(parents=True, exist_ok=True)
        save_song(tmp_path / "songs" / name, samples)

    # 5 minutes of quiet noise; Song C starts 40 s before the end and is cut off
    mix = numpy.random.default_rng(9).normal(0, 0.05, RATE * 300)
    played = {"Artist/Song A": 20, "Artist/Song B": 110, "Song C": 260}
    for name, start in played.items():
        samples = audio[name][: len(mix) - start * RATE]
        mix[start * RATE : start * RATE + len(samples)] += samples
    write_wav(tmp_path / "vod.wav", mix)

    run_cli(tmp_path, "generate")
    result = run_cli(tmp_path, "search", "-sf", "vod.wav", "--seconds")

    lines = result.stdout.splitlines()
    found = [line.split(" - ", 1) for line in lines]
    assert [name for _, name in found] == list(played)
    for (timestamp, name) in found:
        assert abs(parse_timestamp(timestamp) - played[name]) <= 1, lines
    # progress goes to stderr, not into the song list
    assert "Calculating fingerprint" in result.stderr

    # the index lookup must not change the result
    assert run_cli(tmp_path, "search", "-sf", "vod.wav", "--seconds", "--exhaustive").stdout == result.stdout
    # "Not Played" is ruled out by the index instead of being compared in full
    assert "Compared 3 song(s) in full" in result.stderr

    # JSON has end times too: A and B play completely (60 s), C until the file ends
    data = json.loads(run_cli(tmp_path, "search", "-sf", "vod.wav", "-F", "json").stdout)
    ends = {song["song"]: song["end"] for song in data["songs"]}
    assert abs(ends["Artist/Song A"] - 80) <= 1.5
    assert abs(ends["Artist/Song B"] - 170) <= 1.5
    assert abs(ends["Song C"] - 300) <= 1.5


def test_generate_skips_broken_files_and_reports_failure(tmp_path):
    (tmp_path / "songs").mkdir()
    write_wav(tmp_path / "songs" / "good.wav", make_song(1, 30))
    (tmp_path / "songs" / "broken.mp3").write_bytes(b"not audio")
    (tmp_path / "songs" / "notes.txt").write_text("not a song")

    result = subprocess.run(
        [sys.executable, "-m", "fpcalc_song_detection", "generate"],
        cwd=tmp_path, capture_output=True, text=True, env={**os.environ, "PYTHONPATH": ROOT},
    )

    assert result.returncode == 1
    assert sorted(p.name for p in (tmp_path / "fingerprints").iterdir()) == ["good.wav.fpcalc"]
    assert "broken.mp3" in result.stderr
    # a second run skips what already exists and retries the failure
    again = subprocess.run(
        [sys.executable, "-m", "fpcalc_song_detection", "generate"],
        cwd=tmp_path, capture_output=True, text=True, env={**os.environ, "PYTHONPATH": ROOT},
    )
    assert "0 fingerprinted, 1 up to date, 1 failed" in again.stderr


def test_generate_updates_changed_and_removed_songs(tmp_path):
    songs = tmp_path / "songs"
    songs.mkdir()
    write_wav(songs / "a.wav", make_song(1, 20))
    write_wav(songs / "b.wav", make_song(2, 20))
    fingerprints = tmp_path / "fingerprints"
    run_cli(tmp_path, "generate")
    old_a = (fingerprints / "a.wav.fpcalc").read_text()

    # replace a.wav with a different song that has an older modification time
    write_wav(songs / "a.wav", make_song(3, 20))
    os.utime(songs / "a.wav", (1_600_000_000, 1_600_000_000))
    (songs / "b.wav").unlink()
    result = run_cli(tmp_path, "generate")
    assert "Processed (song changed)" in result.stderr
    assert (fingerprints / "a.wav.fpcalc").read_text() != old_a
    assert "Song no longer exists" in result.stderr
    assert (fingerprints / "b.wav.fpcalc").exists()

    result = run_cli(tmp_path, "generate", "--prune")
    assert "0 fingerprinted, 1 up to date, 0 failed, 1 deleted" in result.stderr
    assert sorted(p.name for p in fingerprints.iterdir()) == ["a.wav.fpcalc"]
