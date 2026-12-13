"""Fingerprint a folder of songs (replaces the old fpcalc-gen script)."""
import logging
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor

from .correlation import audio_extensions, parse_fingerprint

log = logging.getLogger(__name__)


def find_songs(songs_dir):
    """All audio files below `songs_dir`, sorted."""
    songs = []
    for root, _dirs, files in os.walk(songs_dir):
        for file in files:
            if os.path.splitext(file)[1].lower() in audio_extensions:
                songs.append(os.path.join(root, file))
    return sorted(songs)


def fingerprint_path(song, songs_dir, fingerprints_dir):
    """songs/Artist/Song.mp3 -> fingerprints/Artist/Song.mp3.fpcalc"""
    return os.path.join(fingerprints_dir, os.path.relpath(song, songs_dir) + '.fpcalc')


def fingerprint_song(song, output, length=0):
    """
    Fingerprint `song` into `output`: all of it, or only the first `length`
    seconds if `length` isn't 0.
    The file is only written if fpcalc succeeded and produced a fingerprint.
    """
    proc = subprocess.run(['fpcalc', '-raw', '-length', str(length), song], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"fpcalc failed for {song}: {proc.stderr.strip()}")
    parse_fingerprint(proc.stdout, f"fpcalc output for {song}")
    os.makedirs(os.path.dirname(output), exist_ok=True)
    # write to a temporary file first, so an interrupted run leaves no
    # truncated fingerprint that later runs would skip
    temporary = output + '.tmp'
    with open(temporary, 'w') as f:
        f.write(proc.stdout)
    os.replace(temporary, output)


def generate(songs_dir, fingerprints_dir, jobs=None, force=False, length=0):
    """
    Fingerprint every song in `songs_dir` that has no fingerprint yet (or all
    of them with `force`). Returns (processed, skipped, failed) counts.
    """
    songs = find_songs(songs_dir)
    if not songs:
        log.warning("No audio files found in %s", songs_dir)
    todo, skipped = [], 0
    for song in songs:
        output = fingerprint_path(song, songs_dir, fingerprints_dir)
        if os.path.exists(output) and not force:
            log.debug("Skipped (already exists): %s", output)
            skipped += 1
        else:
            todo.append((song, output))

    def run(task):
        song, output = task
        try:
            fingerprint_song(song, output, length)
        except (RuntimeError, ValueError, OSError) as e:
            log.error("%s", e)
            return False
        log.info("Processed: %s -> %s", song, output)
        return True

    # fpcalc does the work in separate processes, so threads are enough
    with ThreadPoolExecutor(max_workers=jobs or os.cpu_count()) as pool:
        results = list(pool.map(run, todo))
    processed = sum(results)
    failed = len(results) - processed
    log.info("%d fingerprinted, %d already existed, %d failed", processed, skipped, failed)
    return processed, skipped, failed
