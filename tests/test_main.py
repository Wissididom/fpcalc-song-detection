import pytest

from fpcalc_song_detection.cli import parse_args
from fpcalc_song_detection.correlation import Match
from fpcalc_song_detection.output import format_timestamp, make_songlist


@pytest.mark.parametrize(
    ("seconds", "show_days", "show_seconds", "expected"),
    [
        (0, False, False, "0:00"),
        (5, False, False, "0:00"),
        (252, False, False, "0:04"),
        (252, False, True, "0:04:12"),
        (3767, False, False, "1:02"),
        (3767, False, True, "1:02:47"),
        (86399, False, True, "23:59:59"),
        (252.9, False, True, "0:04:12"),
        (0, True, False, "0:00:00"),
        (3767, True, False, "0:01:02"),
        (90061, True, False, "1:01:01"),
        (90061, True, True, "1:01:01:01"),
        (200000, True, True, "2:07:33:20"),
    ],
)
def test_format_timestamp(seconds, show_days, show_seconds, expected):
    assert format_timestamp(seconds, show_days, show_seconds) == expected


SONGS = [Match("Artist/A", 60.4, 200.0, 95.0), Match("Artist/B", 3767.0, 3900.0, 93.0), Match("Artist/B", 4000.0, 4100.0, 90.0)]


def test_make_songlist_short_input():
    assert make_songlist(SONGS, duration=5000) == "0:01 - Artist/A\n1:02 - Artist/B\n1:06 - Artist/B"


def test_make_songlist_with_seconds():
    assert make_songlist(SONGS[:1], duration=5000, show_seconds=True) == "0:01:00 - Artist/A"


def test_make_songlist_adds_days_only_for_inputs_over_24_hours():
    assert make_songlist(SONGS[:1], duration=24 * 3600) == "0:01 - Artist/A"
    assert make_songlist(SONGS[:1], duration=24 * 3600 + 1) == "0:00:01 - Artist/A"


def test_make_songlist_empty():
    assert make_songlist([], duration=100) == ""


@pytest.mark.parametrize(
    ("argv", "command"),
    [
        (["-sf", "vod.mp4"], "search"),
        (["search", "-sf", "vod.mp4"], "search"),
        (["generate"], "generate"),
        (["generate", "-i", "music", "-o", "fp", "-j", "2", "-f"], "generate"),
    ],
)
def test_parse_args_commands(argv, command):
    assert parse_args(argv).command == command


def test_parse_args_search_without_command_keeps_old_syntax():
    args = parse_args(["-sf", "vod.mp4", "-fp", "fp", "-s", "-t", "80", "-q"])
    assert (args.search_file, args.fingerprints, args.seconds, args.threshold, args.quiet) == ("vod.mp4", "fp", True, 80, True)


def test_parse_args_generate_defaults():
    args = parse_args(["generate"])
    assert (args.songs, args.fingerprints, args.force) == ("songs", "fingerprints", False)
    assert args.jobs >= 1


def test_make_songlist_rounds_to_the_nearest_second():
    assert make_songlist([Match("A", 119.6, 200.0, 90.0)], duration=300, show_seconds=True) == "0:02:00 - A"


def test_parse_args_min_duration():
    assert parse_args(["-sf", "x"]).min_duration == 40
    assert parse_args(["-sf", "x", "-d", "25"]).min_duration == 25


def test_parse_args_output_options():
    args = parse_args(["-sf", "x", "-F", "chapters", "--no-folders", "--intro-title", "Start", "--gap-title", "Talk"])
    assert (args.format, args.no_folders, args.intro_title, args.gap_title) == ("chapters", True, "Start", "Talk")
    assert parse_args(["-sf", "x"]).format == "text"


def test_parse_args_exhaustive():
    assert parse_args(["-sf", "x"]).exhaustive is False
    assert parse_args(["-sf", "x", "--exhaustive"]).exhaustive is True
