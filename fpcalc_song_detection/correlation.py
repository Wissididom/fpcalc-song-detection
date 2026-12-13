"""Fingerprinting and matching of songs against a long recording."""
import logging
import os
import re
import subprocess
from dataclasses import dataclass

import numpy

log = logging.getLogger(__name__)

# duration of one Chromaprint fingerprint item in seconds
# (11025 Hz sample rate, 4096-sample frames with 2/3 overlap)
item_duration = 4096 / 3 / 11025
# songs are matched in segments of this many seconds, so a song that is
# cut in, cut short or partly talked over is still found
segment_time = 20
# default minimum correlation (0..1) for a segment to count as matching
default_threshold = 0.75
# default minimum number of seconds of a song that must match for it to
# count as played (filters out short previews and chance matches)
default_min_duration = 40
# segments of one play must agree on the song's start to within this many
# fingerprint items
alignment_tolerance = 2
# the start and end of a play are refined with a rolling average over this
# many seconds
edge_window_time = 3
# each fingerprint item describes about 2 s of audio, so a song's audio
# starts or stops about this many seconds after the edge seen in the items
edge_correction_time = 1.0
# fingerprints end about this many seconds before the audio does (the last
# items need audio after them)
fingerprint_tail_time = 2.5
# Index: only songs with at least this many fingerprint items exactly equal
# to the searched file's at one alignment are compared in full. Real plays
# have hundreds; a song that gets through by chance is only compared and
# then rejected, so this can be low.
min_index_votes = 10
# values that occur more often than this in the searched file (silence and
# the like) are ignored by the index
max_index_key_occurrences = 20
# audio files the generate command fingerprints; their extension is
# dropped from song names
audio_extensions = ('.mp3', '.flac', '.ogg', '.opus', '.m4a', '.aac', '.wav', '.wma', '.mp4', '.webm', '.mka', '.aiff', '.aif')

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

    Returns the fingerprint and the file's duration in seconds: the one
    fpcalc reports, or estimated from the fingerprint's length.
    """
    log.info("Calculating fingerprint of %s", filename)
    proc = subprocess.run(['fpcalc', '-raw', '-length', '0', filename], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"fpcalc failed: {proc.stderr.strip()}")
    fingerprint = parse_fingerprint(proc.stdout, f"fpcalc output for {filename}")
    duration = parse_duration(proc.stdout)
    if duration is None:
        duration = len(fingerprint) * item_duration + fingerprint_tail_time
    return fingerprint, duration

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

def parse_duration(fpcalc_output):
    """The DURATION fpcalc reports: the whole file's, in whole seconds (or None)."""
    match = re.search(r'^DURATION=(\d+)', fpcalc_output, re.MULTILINE)
    return int(match.group(1)) if match else None


def read_fingerprint_file(filename):
    """The fingerprint in a .fpcalc file and the audio duration it reports."""
    with open(filename) as f:
        content = f.read()
    return parse_fingerprint(content, filename), parse_duration(content)


def get_fingerprint(filename):
    return read_fingerprint_file(filename)[0]


def covers_whole_song(fingerprint, duration):
    """
    Whether a fingerprint covers its whole song, judged by the DURATION fpcalc
    reported. Fingerprints made by older versions (or with generate --length)
    stop after the first part of long songs.
    """
    if duration is None:
        return True
    covered = len(fingerprint) * item_duration + fingerprint_tail_time
    # DURATION is rounded down to whole seconds
    return covered >= duration - 1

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

@dataclass
class Match:
    """A song heard in the searched file, with times in seconds."""
    song: str
    start: float
    end: float
    # mean correlation of the matching segments, in percent
    score: float


def split_segments(song, segment_items):
    """
    Split a song fingerprint into (offset, segment) pairs of `segment_items`
    items. A shorter remainder at the end is kept if it is at least half a
    segment long.
    """
    segments = []
    for offset in range(0, len(song), segment_items):
        segment = song[offset:offset + segment_items]
        if len(segment) >= segment_items / 2 or offset == 0:
            segments.append((offset, segment))
    return segments


def refine_edges(source, song, song_start, first_segment, last_segment, threshold, window, correction=0):
    """
    Find where a play is heard: its first and one-past-last source position.

    `first_segment` and `last_segment` are the (start, end) source positions
    of the first and last matching segment, with the song aligned to start
    at `song_start`. From the best-matching window inside each of them, the
    play is followed outwards as long as the mean similarity over `window`
    items stays >= `threshold`. The edge lies in the middle of the last such
    window, plus `correction` items, unless the searched file (or the song)
    ends before.

    This finds where a song is cut in or out, or where the searched file
    starts or ends, more precisely than whole segments, and it also shrinks
    segments that only partly contain the song.
    """
    low = max(0, song_start)  # first source position the song can cover
    high = min(len(source), song_start + len(song))  # one past the last
    if high - low < window:
        return first_segment[0], last_segment[1]
    matching = 32 - numpy.bitwise_count(source[low:high] ^ song[low - song_start:high - song_start])
    # mean similarity of the window that starts at each position
    means = numpy.convolve(matching, numpy.ones(window), mode='valid') / (32.0 * window)
    good = means >= threshold
    last = len(good) - 1

    def best_in(segment):
        a = min(max(segment[0] - low, 0), last)
        b = min(max(segment[1] - low - window + 1, a + 1), last + 1)
        return a + int(numpy.argmax(means[a:b]))

    i = best_in(first_segment)
    while i > 0 and good[i - 1]:
        i -= 1
    j = best_in(last_segment)
    while j < last and good[j + 1]:
        j += 1
    heard_from = low if i == 0 and good[0] else min(low + i + window // 2 + correction, high)
    heard_to = high if j == last and good[last] else min(low + j + window // 2 + correction, high)
    return heard_from, max(heard_to, heard_from)


def find_plays(source, song, threshold, min_items, segment_items, window, correction=0, tail=0, song_complete=True):
    """
    Find where `song` plays in `source`, also partially.

    Every segment of the song is matched on its own. A hit of the segment at
    song offset o at source position p means the song would have started at
    p - o. Hits that agree on that start (within `alignment_tolerance`)
    belong to the same play. If the play includes the song's first (last)
    segment, it starts (ends) where the aligned song does, even if a quiet
    intro (outro) matches poorly. Otherwise the song is cut in (out), and
    refine_edges() finds where. A play that ends with the song (if
    `song_complete`, i.e. the fingerprint covers the whole song) or with the
    searched file gets `tail` items added, for the audio after the last
    fingerprint item. A play must be heard for at least `min_items` (with
    `correction` items of slack, as the edges are only that accurate). Of plays
    less than a song length apart, only the one with the
    most (then best) matching segments is kept, because the same song can't
    start again while it is still playing; this also drops song previews
    shortly before the real play.

    Returns (first_position, end_position, mean_score) tuples sorted by
    position, in fingerprint items.
    """
    segments = split_segments(song, segment_items)
    hits = []  # (implied song start, segment offset, segment length, score)
    for offset, segment in segments:
        scores = similarity_curve(source, segment, min_overlap=len(segment))
        # peaks at least half a segment apart, so repeated parts such as a
        # chorus can match at more than one place
        for position in find_matches(scores, threshold, min_distance=max(len(segment) // 2, 1)):
            hits.append((position - offset, offset, len(segment), scores[position]))

    # group hits that imply the same song start
    hits.sort()
    groups, group = [], []
    for hit in hits:
        if group and hit[0] - group[-1][0] > alignment_tolerance:
            groups.append(group)
            group = []
        group.append(hit)
    if group:
        groups.append(group)

    candidates = []
    for group in groups:
        best = {}  # best score per segment
        for start, offset, length, score in group:
            if offset not in best or score > best[offset][2]:
                best[offset] = (start, length, score)
        first, last = min(best), max(best)
        song_start = group[0][0]
        first_at = best[first][0] + first  # where the first matching segment is heard
        last_at = best[last][0] + last
        heard_from, heard_to = refine_edges(
            source, song, song_start,
            (first_at, first_at + best[first][1]), (last_at, last_at + best[last][1]),
            threshold, window, correction,
        )
        if first == 0 and song_start >= 0:
            heard_from = song_start
        if last == segments[-1][0] and song_start + len(song) <= len(source):
            heard_to = song_start + len(song)
        if (heard_to == song_start + len(song) and song_complete) or heard_to == len(source):
            heard_to += tail
        if heard_to - heard_from < min_items - correction:
            continue
        candidates.append((
            len(best),
            float(numpy.mean([score for _, _, score in best.values()])),
            heard_from,
            heard_to,
            song_start,
        ))

    plays = []
    for count, score, first, end, start in sorted(candidates, key=lambda c: (-c[0], -c[1])):
        # a song can't be heard twice at the same time: of overlapping plays
        # (e.g. a repeated chorus matching at another alignment) keep the best
        if all(end <= other_first or first >= other_end for _, _, other_first, other_end, _ in plays):
            plays.append((count, score, first, end, start))
    return sorted((first, end, score) for _, score, first, end, _ in plays)


class SourceIndex:
    """
    Finds songs that may play in a source fingerprint, much faster than
    comparing them at every position.

    In a real play, a good part of the song's fingerprint items (13-33 % in
    tests) are exactly equal to the source's, all at the same alignment.
    votes() counts, for the best alignment, how many items are equal.
    """

    def __init__(self, source):
        self.order = numpy.argsort(source, kind='stable')
        self.keys, self.starts, self.counts = numpy.unique(source[self.order], return_index=True, return_counts=True)

    def votes(self, song):
        """Equal items at the best alignment of `song` (±1 item)."""
        if len(self.keys) == 0 or len(song) == 0:
            return 0
        found = numpy.minimum(numpy.searchsorted(self.keys, song), len(self.keys) - 1)
        hit = (self.keys[found] == song) & (self.counts[found] <= max_index_key_occurrences)
        song_positions = numpy.flatnonzero(hit)
        if len(song_positions) == 0:
            return 0
        keys = found[song_positions]
        counts = self.counts[keys]
        # every source position holding each equal value
        within = numpy.arange(counts.sum()) - numpy.repeat(numpy.cumsum(counts) - counts, counts)
        source_positions = self.order[numpy.repeat(self.starts[keys], counts) + within]
        # implied song start, shifted so it isn't negative
        alignments = source_positions - numpy.repeat(song_positions, counts) + len(song)
        votes = numpy.bincount(alignments)
        votes[1:] += votes[:-1].copy()  # tolerate an alignment off by one item
        return int(votes.max())


def correlate(source_file, fingerprints_dir, threshold=default_threshold, min_duration=default_min_duration, exhaustive=False):
    """
    Find where the songs in `fingerprints_dir` play in `source_file`.

    Unless `exhaustive` is set, only songs the SourceIndex finds are compared
    in full.

    Returns a list of Match objects sorted by start time, and the duration
    of `source_file` in seconds.
    """
    source_fingerprint, source_duration = calculate_fingerprint(source_file)
    index = None if exhaustive else SourceIndex(source_fingerprint)
    compared = 0
    segment_items = int(segment_time / item_duration)
    window = int(edge_window_time / item_duration)
    correction = round(edge_correction_time / item_duration)
    tail = round(fingerprint_tail_time / item_duration)
    found_songs = []
    for fingerprint_file in get_fingerprints(fingerprints_dir):
        try:
            song, song_duration = read_fingerprint_file(fingerprint_file)
        except ValueError as e:
            log.warning("Skipping fingerprint: %s", e)
            continue
        if len(song) == 0:
            continue
        name = song_name(fingerprint_file, fingerprints_dir)
        if index is not None:
            votes = index.votes(song)
            if votes < min_index_votes:
                log.debug("%s: skipped by the index (%d votes)", name, votes)
                continue
        compared += 1
        # songs shorter than min_duration must be heard almost completely
        min_items = min(int(min_duration / item_duration), int(len(song) * 0.8))
        plays = find_plays(source_fingerprint, song, threshold, min_items, segment_items, window, correction,
                           tail=tail, song_complete=covers_whole_song(song, song_duration))
        log.debug("%s: %d play(s)", name, len(plays))
        for first, end, score in plays:
            match = Match(name, first * item_duration, end * item_duration, score * 100.0)
            log.info("Match found: %s from %.1fs to %.1fs (%.2f%%)", name, match.start, match.end, match.score)
            found_songs.append(match)
    log.info("Compared %d song(s) in full%s", compared, "" if index is None else " (the others were ruled out by the index)")
    found_songs.sort(key=lambda match: (match.start, match.song))
    return found_songs, source_duration
