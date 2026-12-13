import os

import numpy
import pytest

from fpcalc_song_detection.correlation import (
    SourceIndex,
    covers_whole_song,
    find_matches,
    find_plays,
    get_fingerprint,
    get_fingerprints,
    item_duration,
    parse_fingerprint,
    read_fingerprint_file,
    similarity_curve,
    song_name,
    split_segments,
)


@pytest.mark.parametrize(
    ("path", "directory", "expected"),
    [
        ("fingerprints/A/Song.mp3.fpcalc", "fingerprints", "A/Song"),
        ("fingerprints/A/Song.mp3.fpcalc", "fingerprints/", "A/Song"),
        ("./fingerprints/A/Song.mp3.fpcalc", "./fingerprints/", "A/Song"),
        ("fp/Remix.mp3 Edit.mp3.fpcalc", "fp", "Remix.mp3 Edit"),
        ("fp/Song feat. X.fpcalc", "fp", "Song feat. X"),
        ("fp/Track.FLAC.fpcalc", "fp", "Track"),
    ],
)
def test_song_name(path, directory, expected):
    assert song_name(path.replace("/", os.sep), directory.replace("/", os.sep)) == expected


def test_parse_fingerprint():
    parsed = parse_fingerprint("DURATION=5\nFINGERPRINT=1,2,4294967295\n", "test")
    assert parsed.dtype == numpy.uint32
    assert parsed.tolist() == [1, 2, 4294967295]


@pytest.mark.parametrize("content", ["", "ERROR: Could not open the input file\n"])
def test_parse_fingerprint_without_marker(content):
    with pytest.raises(ValueError, match="Fingerprint not found in test"):
        parse_fingerprint(content, "test")


def test_parse_fingerprint_malformed():
    with pytest.raises(ValueError, match="Malformed fingerprint in test"):
        parse_fingerprint("FINGERPRINT=1,x,3", "test")


def test_get_fingerprint_names_the_file(tmp_path):
    path = tmp_path / "empty.fpcalc"
    path.write_text("")
    with pytest.raises(ValueError, match="empty.fpcalc"):
        get_fingerprint(str(path))


def random_fingerprint(length, seed):
    return numpy.random.default_rng(seed).integers(0, 2**32, size=length, dtype=numpy.uint32)


def test_similarity_curve_finds_exact_position():
    source = random_fingerprint(1000, seed=1)
    song = source[300:500].copy()
    scores = similarity_curve(source, song, min_overlap=50)
    assert scores[300] == 1.0
    assert numpy.nanargmax(scores) == 300
    # unrelated positions are around 50 % matching bits
    assert 0.45 < numpy.nanmedian(scores) < 0.55


def test_similarity_curve_compares_partial_song_at_the_end():
    source = random_fingerprint(1000, seed=2)
    song = numpy.concatenate([source[900:], random_fingerprint(100, seed=3)])
    scores = similarity_curve(source, song, min_overlap=50)
    # only the first 100 items overlap, and they match exactly
    assert scores[900] == 1.0
    # fewer than min_overlap items left
    assert numpy.isnan(scores[951:]).all()
    assert not numpy.isnan(scores[950])


def test_similarity_curve_song_shorter_than_min_overlap():
    source = random_fingerprint(100, seed=4)
    song = source[10:20].copy()
    scores = similarity_curve(source, song, min_overlap=50)
    assert scores[10] == 1.0
    # positions where the whole song no longer fits are not compared
    assert numpy.isnan(scores[91:]).all()


def test_find_matches_keeps_best_peak_per_song_length():
    scores = numpy.full(1000, 0.5)
    scores[100:110] = numpy.linspace(0.8, 0.9, 10)  # peak at 109
    scores[150] = 0.85  # within min_distance of 109: suppressed
    scores[400] = 0.95  # far enough: second play
    scores[990] = numpy.nan
    assert find_matches(scores, threshold=0.75, min_distance=100) == [109, 400]


def test_find_matches_nothing_above_threshold():
    assert find_matches(numpy.full(10, 0.5), threshold=0.75, min_distance=5) == []


def test_get_fingerprints_ignores_other_files(tmp_path):
    (tmp_path / "A").mkdir()
    for name in ["A/b.mp3.fpcalc", "a.mp3.fpcalc", ".DS_Store", "A/a.mp3.fpcalc.tmp"]:
        (tmp_path / name).write_text("")
    found = [os.path.relpath(p, tmp_path).replace(os.sep, "/") for p in get_fingerprints(str(tmp_path))]
    assert found == ["A/b.mp3.fpcalc", "a.mp3.fpcalc"]


# --- partial matching ------------------------------------------------------

SEGMENT = 50  # items per segment in these tests
WINDOW = 10


def plays_of(source, song, min_items=100, threshold=0.75):
    return [(first, end) for first, end, _ in find_plays(source, song, threshold, min_items, SEGMENT, WINDOW)]


def test_split_segments_keeps_long_enough_remainder():
    song = numpy.arange(130, dtype=numpy.uint32)
    assert [(offset, len(segment)) for offset, segment in split_segments(song, 50)] == [(0, 50), (50, 50), (100, 30)]
    assert [offset for offset, _ in split_segments(song[:120], 50)] == [0, 50]  # 20 < 25 dropped
    assert [offset for offset, _ in split_segments(song[:10], 50)] == [0]  # a short song is one segment


def test_find_plays_whole_song():
    source = random_fingerprint(2000, seed=10)
    song = source[500:800].copy()
    assert plays_of(source, song) == [(500, 800)]


def test_find_plays_song_cut_in_and_cut_out():
    song = random_fingerprint(300, seed=11)
    source = random_fingerprint(2000, seed=12)
    source[1000:1170] = song[80:250]  # starts 80 items into the song, stops 50 before its end
    [(first, end)] = plays_of(source, song)
    # edges are accurate to a couple of items
    assert abs(first - 1000) <= 2 and abs(end - 1170) <= 2


def test_find_plays_song_already_playing_when_the_file_starts():
    song = random_fingerprint(300, seed=13)
    source = random_fingerprint(1000, seed=14)
    source[:180] = song[120:]
    assert plays_of(source, song) == [(0, 180)]


def test_find_plays_song_still_playing_when_the_file_ends():
    song = random_fingerprint(300, seed=15)
    source = random_fingerprint(1000, seed=16)
    source[880:] = song[:120]
    assert plays_of(source, song) == [(880, 1000)]


def test_find_plays_ignores_excerpts_shorter_than_min_items():
    song = random_fingerprint(300, seed=17)
    source = random_fingerprint(1000, seed=18)
    source[400:480] = song[100:180]  # an 80 item "preview"
    assert plays_of(source, song, min_items=100) == []
    assert plays_of(source, song, min_items=60) == [(400, 480)]


def test_find_plays_survives_a_talked_over_middle():
    source = random_fingerprint(2000, seed=19)
    song = source[500:800].copy()
    source[600:700] = random_fingerprint(100, seed=20)  # 100 items of something else
    assert plays_of(source, song) == [(500, 800)]


def test_find_plays_repeated_song_and_chorus():
    chorus = random_fingerprint(60, seed=21)
    verses = [random_fingerprint(60, seed=seed) for seed in (22, 23, 24)]
    song = numpy.concatenate([verses[0], chorus, verses[1], chorus, verses[2]])
    source = random_fingerprint(3000, seed=25)
    source[200:500] = song
    source[1500:1800] = song
    # the repeated chorus doesn't create extra plays, but a second play is found
    assert plays_of(source, song) == [(200, 500), (1500, 1800)]


def test_find_plays_unrelated_song():
    source = random_fingerprint(2000, seed=26)
    assert plays_of(source, random_fingerprint(300, seed=27)) == []


# --- index -----------------------------------------------------------------


def test_index_votes_for_a_played_song():
    source = random_fingerprint(5000, seed=30)
    song = source[1000:1300].copy()
    song[::3] ^= 1  # a third of the items differ by a bit, as in real recordings
    assert SourceIndex(source).votes(song) == 200


def test_index_votes_for_a_partly_played_song():
    song = random_fingerprint(300, seed=31)
    source = random_fingerprint(5000, seed=32)
    source[4950:] = song[:50]  # only the start, at the very end of the file
    assert SourceIndex(source).votes(song) == 50


def test_index_tolerates_an_alignment_off_by_one():
    source = random_fingerprint(5000, seed=33)
    song = source[1000:1100].copy()
    song[50:] = source[1051:1101]  # the second half is one item later
    assert SourceIndex(source).votes(song) == 100


def test_index_no_votes_for_an_unrelated_song():
    assert SourceIndex(random_fingerprint(5000, seed=34)).votes(random_fingerprint(300, seed=35)) == 0


def test_index_ignores_values_that_are_common_in_the_source():
    source = numpy.zeros(5000, dtype=numpy.uint32)  # e.g. silence
    assert SourceIndex(source).votes(numpy.zeros(300, dtype=numpy.uint32)) == 0


def test_index_empty_inputs():
    assert SourceIndex(numpy.zeros(0, dtype=numpy.uint32)).votes(random_fingerprint(10, seed=36)) == 0
    assert SourceIndex(random_fingerprint(10, seed=37)).votes(numpy.zeros(0, dtype=numpy.uint32)) == 0


def test_find_plays_different_parts_of_a_long_song_at_different_times():
    song = random_fingerprint(1000, seed=40)
    source = random_fingerprint(3000, seed=41)
    source[200:400] = song[700:900]  # a late part first
    source[600:800] = song[300:500]  # an earlier part 200 items later
    plays = plays_of(source, song)
    # both are found (cut edges are accurate to a couple of items)
    assert len(plays) == 2
    for (first, end), (expected_first, expected_end) in zip(plays, [(200, 400), (600, 800)], strict=True):
        assert abs(first - expected_first) <= 2 and abs(end - expected_end) <= 2


# --- whole songs -------------------------------------------------------------


def test_read_fingerprint_file(tmp_path):
    path = tmp_path / "song.fpcalc"
    path.write_text("DURATION=599\nFINGERPRINT=1,2,3\n")
    fingerprint, duration = read_fingerprint_file(str(path))
    assert fingerprint.tolist() == [1, 2, 3]
    assert duration == 599


def test_read_fingerprint_file_without_duration(tmp_path):
    path = tmp_path / "song.fpcalc"
    path.write_text("FINGERPRINT=1,2,3\n")
    assert read_fingerprint_file(str(path))[1] is None


def test_covers_whole_song():
    items_per_100_s = round(100 / item_duration)
    whole = numpy.zeros(items_per_100_s - 20, dtype=numpy.uint32)  # fingerprints stop ~2.5 s early
    assert covers_whole_song(whole, 100)
    assert covers_whole_song(whole, None)
    # made with the old 500 s limit for a 599 s song
    assert not covers_whole_song(numpy.zeros(round(500 / item_duration), dtype=numpy.uint32), 599)
