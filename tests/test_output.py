import csv
import io
import json
import logging

from fpcalc_song_detection.correlation import Match
from fpcalc_song_detection.output import make_chapters, make_csv, make_json, youtube_timestamp

SONGS = [
    Match("Artist/A", 60.4, 200.0, 95.04),
    Match("Artist/B", 3767.0, 3900.0, 93.0),
]


def test_make_json():
    data = json.loads(make_json(SONGS, "vod.mp4", 5000, 75.0, 40))
    assert data["search_file"] == "vod.mp4"
    assert data["duration"] == 5000
    assert data["songs"][0] == {"song": "Artist/A", "start": 60.4, "end": 200.0, "score": 95.0}
    assert len(data["songs"]) == 2


def test_make_json_keeps_unicode():
    assert "Beyoncé" in make_json([Match("Beyoncé", 0, 60, 90)], "x", 60, 75, 40)


def test_make_csv():
    rows = list(csv.reader(io.StringIO(make_csv(SONGS, duration=5000))))
    assert rows[0] == ["start", "end", "start_seconds", "end_seconds", "score", "song"]
    assert rows[1] == ["0:01:00", "0:03:20", "60.4", "200.0", "95.0", "Artist/A"]
    assert rows[2][0] == "1:02:47"


def test_make_csv_quotes_commas():
    rows = list(csv.reader(io.StringIO(make_csv([Match("Earth, Wind & Fire", 0, 60, 90)]))))
    assert rows[1][-1] == "Earth, Wind & Fire"


def test_youtube_timestamp():
    assert [youtube_timestamp(s) for s in (0, 5, 252, 3767)] == ["0:00", "0:05", "4:12", "1:02:47"]


def test_make_chapters_adds_intro():
    assert make_chapters(SONGS, duration=5000) == "0:00 Intro\n1:00 Artist/A\n1:02:47 Artist/B"


def test_make_chapters_song_at_the_start_replaces_intro():
    songs = [Match("A", 4.0, 100.0, 90), Match("B", 200.0, 300.0, 90), Match("C", 400.0, 500.0, 90)]
    assert make_chapters(songs, duration=600) == "0:00 A\n3:20 B\n6:40 C"


def test_make_chapters_gap_titles():
    songs = [Match("A", 30.0, 100.0, 90), Match("B", 105.0, 200.0, 90)]
    # gap after A is only 5 s, after B (until the end at 300) 100 s
    assert make_chapters(songs, duration=300, gap_title="Talk") == "0:00 Intro\n0:30 A\n1:45 B\n3:20 Talk"


def test_make_chapters_merges_too_short_chapters(caplog):
    songs = [Match("A", 30.0, 35.0, 90), Match("B", 36.0, 200.0, 90)]
    with caplog.at_level(logging.WARNING):
        assert make_chapters(songs, duration=300) == "0:00 Intro\n0:30 B"
    assert "shorter than 10 s" in caplog.text
    assert "YouTube needs at least 3" in caplog.text


def test_make_chapters_drops_last_chapter_too_close_to_the_end():
    songs = [Match("A", 30.0, 100.0, 90), Match("B", 200.0, 300.0, 90), Match("C", 295.0, 300.0, 90)]
    assert make_chapters(songs, duration=300) == "0:00 Intro\n0:30 A\n3:20 B"
