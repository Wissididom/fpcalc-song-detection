"""Fingerprint a folder of songs (replaces the old fpcalc-gen script)."""
import logging
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor

from .correlation import audio_extensions, covers_whole_song, get_fingerprints, parse_fingerprint, read_fingerprint_file

log = logging.getLogger(__name__)

# A fingerprint gets its song's modification time. If they differ by more
# than this many seconds, the song has changed (some file systems store
# modification times only to the second or two).
MTIME_TOLERANCE = 2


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
    # remember which version of the song this fingerprint is for
    song_mtime = os.stat(song).st_mtime
    os.utime(output, (song_mtime, song_mtime))


def outdated_reason(song, output, length=0):
    """
    Why the fingerprint `output` of `song` must be (re-)created, or None if it
    is up to date.
    """
    if not os.path.exists(output):
        return "new"
    if abs(os.stat(output).st_mtime - os.stat(song).st_mtime) > MTIME_TOLERANCE:
        # also catches a song replaced by an older file, and fingerprints
        # made by fpcalc-gen or versions before this check
        return "song changed"
    if length == 0:
        try:
            fingerprint, duration = read_fingerprint_file(output)
        except ValueError:
            return "unreadable"
        if not covers_whole_song(fingerprint, duration):
            return "only covers part of the song"
    return None


def generate(songs_dir, fingerprints_dir, jobs=None, force=False, length=0, prune=False):
    """
    Fingerprint every song in `songs_dir` that has no up-to-date fingerprint
    (see outdated_reason), or all of them with `force`.

    Fingerprints whose song no longer exists are reported, and deleted with
    `prune`. Returns (processed, skipped, failed) counts.
    """
    songs = find_songs(songs_dir)
    if not songs:
        log.warning("No audio files found in %s", songs_dir)
    todo, skipped = [], 0
    expected = set()
    for song in songs:
        output = fingerprint_path(song, songs_dir, fingerprints_dir)
        expected.add(os.path.normpath(output))
        reason = "forced" if force else outdated_reason(song, output, length)
        if reason is None:
            log.debug("Up to date: %s", output)
            skipped += 1
        else:
            todo.append((song, output, reason))

    def run(task):
        song, output, reason = task
        try:
            fingerprint_song(song, output, length)
        except (RuntimeError, ValueError, OSError) as e:
            log.error("%s", e)
            return False
        log.info("Processed (%s): %s -> %s", reason, song, output)
        return True

    # fpcalc does the work in separate processes, so threads are enough
    with ThreadPoolExecutor(max_workers=jobs or os.cpu_count()) as pool:
        results = list(pool.map(run, todo))
    processed = sum(results)
    failed = len(results) - processed

    orphans = [path for path in get_fingerprints(fingerprints_dir) if os.path.normpath(path) not in expected]
    for path in orphans:
        if prune:
            os.remove(path)
            log.info("Deleted (song no longer exists): %s", path)
        else:
            log.warning("Song no longer exists: %s", path)
    if orphans and not prune:
        log.warning("%d fingerprint(s) without a song are still searched; delete them with --prune", len(orphans))

    log.info("%d fingerprinted, %d up to date, %d failed%s", processed, skipped, failed,
             f", {len(orphans)} deleted" if prune and orphans else "")
    return processed, skipped, failed
