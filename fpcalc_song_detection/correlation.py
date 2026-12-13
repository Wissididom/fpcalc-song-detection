"""Fingerprinting and matching of songs against a long recording."""
import logging
import os
import subprocess

import numpy

log = logging.getLogger(__name__)

# duration of one Chromaprint fingerprint item in seconds
# (11025 Hz sample rate, 4096-sample frames with 2/3 overlap)
item_duration = 4096 / 3 / 11025
# at most this many seconds from the start of each song are compared
# (fpcalc-gen stores the first 500 seconds of every song)
sample_time = 500
# a song that runs past the end of the searched file must still overlap
# it by at least this many seconds to be considered
min_overlap_time = 30
# default minimum correlation (0..1) for a song to count as found
default_threshold = 0.75
# audio files the generate command fingerprints; their extension is
# dropped from song names
audio_extensions = ('.mp3', '.flac', '.ogg', '.opus', '.m4a', '.aac', '.wav', '.wma', '.mp4', '.webm', '.mka', '.aiff', '.aif')

def get_audio_duration(filename):
    out = subprocess.check_output(
        ['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=noprint_wrappers=1:nokey=1', filename]
    )
    return int(float(out))

def parse_fingerprint(fpcalc_output, source):
    """
    Parse the raw fingerprint out of `fpcalc -raw` output.
    `source` names where the output came from, for error messages.
    """
    fingerprint_index = fpcalc_output.find('FINGERPRINT=')
    if fingerprint_index == -1:
        raise ValueError(f"Fingerprint not found in {source}")
    fingerprint_str = fpcalc_output[fingerprint_index + len('FINGERPRINT='):].strip()
    try:
        return numpy.array([int(value) for value in fingerprint_str.split(',')], dtype=numpy.uint32)
    except ValueError as e:
        raise ValueError(f"Malformed fingerprint in {source}: {e}") from e

def calculate_fingerprint(filename):
    """
    Calculate the fingerprint of the whole of 'filename' with fpcalc.
    """
    log.info("Calculating fingerprint of %s", filename)
    proc = subprocess.run(['fpcalc', '-raw', '-length', '0', filename], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"fpcalc failed: {proc.stderr.strip()}")
    return parse_fingerprint(proc.stdout, f"fpcalc output for {filename}")

def get_fingerprints(dirname):
    result = []
    for root, _dirs, files in os.walk(dirname):
        for file in files:
            # ignore other files, e.g. .DS_Store on macOS
            if file.endswith('.fpcalc'):
                result.append(os.path.join(root, file))
    return sorted(result)

def song_name(fingerprint_path, fingerprints_dir):
    """
    Turn fingerprints/Artist/Song.mp3.fpcalc into Artist/Song
    (with / as separator on every platform).
    """
    name = os.path.relpath(fingerprint_path, fingerprints_dir).replace(os.sep, '/')
    name = name.removesuffix('.fpcalc')
    root, extension = os.path.splitext(name)
    # strip the audio extension the generate command keeps (Song.mp3.fpcalc),
    # but not arbitrary dotted text such as "Song feat. X"
    if extension.lower() in audio_extensions:
        name = root
    return name

def get_fingerprint(filename):
    with open(filename) as f:
        return parse_fingerprint(f.read(), filename)

def similarity_curve(source, song, min_overlap):
    """
    Compare `song` with `source` at every position of `source`.

    Returns an array with one value per position in `source`: the share of
    matching bits (0..1) between the song and the part of the source that
    starts there. Near the end of the source the song is compared only with
    what is left. Positions where fewer than `min_overlap` items are left
    are NaN.
    """
    source_len, song_len = len(source), len(song)
    matching_bits = numpy.zeros(source_len, dtype=numpy.int64)
    # Add up, for every song item k, how many bits it shares with the
    # source item k positions further on, for all source positions at once.
    for k in range(min(song_len, source_len)):
        matching_bits[:source_len - k] += 32 - numpy.bitwise_count(source[k:] ^ song[k])
    overlap = numpy.minimum(song_len, source_len - numpy.arange(source_len))
    scores = matching_bits / (32.0 * overlap)
    scores[overlap < min(min_overlap, song_len)] = numpy.nan
    return scores

def find_matches(scores, threshold, min_distance):
    """
    Return the positions of the best-scoring peaks with a score of at least
    `threshold`, at least `min_distance` positions apart.
    """
    candidates = numpy.flatnonzero(scores >= threshold)
    candidates = candidates[numpy.argsort(-scores[candidates], kind='stable')]
    peaks = []
    for position in candidates:
        if all(abs(position - peak) >= min_distance for peak in peaks):
            peaks.append(position)
    return sorted(peaks)

def correlate(source_file, fingerprints_dir, threshold=default_threshold):
    """
    Find where the songs in `fingerprints_dir` start in `source_file`.

    Returns a list of (song_name, correlation_percent, offset_seconds)
    tuples sorted by offset.
    """
    source_fingerprint = calculate_fingerprint(source_file)
    sample_items = int(sample_time / item_duration)
    min_overlap = int(min_overlap_time / item_duration)
    found_songs = []
    for short_clip_fp_path in get_fingerprints(fingerprints_dir):
        try:
            short_fingerprint = get_fingerprint(short_clip_fp_path)[:sample_items]
        except ValueError as e:
            log.warning("Skipping fingerprint: %s", e)
            continue
        if len(short_fingerprint) == 0:
            continue
        scores = similarity_curve(source_fingerprint, short_fingerprint, min_overlap)
        best = numpy.nanmax(scores) if not numpy.all(numpy.isnan(scores)) else 0
        log.debug("Best correlation for %s: %.2f%%", short_clip_fp_path, best * 100.0)
        # the same song cannot start again while it is still playing
        for position in find_matches(scores, threshold, min_distance=len(short_fingerprint)):
            offset = position * item_duration
            log.info("Match found: %s at %.1fs (%.2f%%)", short_clip_fp_path, offset, scores[position] * 100.0)
            found_songs.append((song_name(short_clip_fp_path, fingerprints_dir), scores[position] * 100.0, offset))
    found_songs.sort(key=lambda song: song[2])
    return found_songs
