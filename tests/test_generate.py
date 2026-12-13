import os

import pytest

from fpcalc_song_detection.generate import find_songs, fingerprint_path, outdated_reason


def test_find_songs_only_returns_audio_files(tmp_path):
    for name in ["A/one.mp3", "A/two.FLAC", "b.m4a", "cover.jpg", ".DS_Store", "A/notes.txt"]:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
    found = [os.path.relpath(p, tmp_path).replace(os.sep, "/") for p in find_songs(str(tmp_path))]
    assert found == ["A/one.mp3", "A/two.FLAC", "b.m4a"]


def test_find_songs_missing_folder(tmp_path):
    assert find_songs(str(tmp_path / "missing")) == []


def test_fingerprint_path():
    song = os.path.join("songs", "Artist", "Song.mp3")
    assert fingerprint_path(song, "songs", "fingerprints") == os.path.join("fingerprints", "Artist", "Song.mp3.fpcalc")


# 60 items (about 7 s) of a 10 s song: covers the whole song
WHOLE_SONG = "DURATION=10\nFINGERPRINT=" + ",".join(["1"] * 60) + "\n"


def write_files(tmp_path, fingerprint=WHOLE_SONG):
    song = tmp_path / "song.mp3"
    song.write_bytes(b"audio")
    output = tmp_path / "song.mp3.fpcalc"
    output.write_text(fingerprint)
    os.utime(output, (1_700_000_000, 1_700_000_000))
    os.utime(song, (1_700_000_000, 1_700_000_000))
    return str(song), str(output)


def test_outdated_reason_new(tmp_path):
    assert outdated_reason(str(tmp_path / "song.mp3"), str(tmp_path / "missing.fpcalc")) == "new"


def test_outdated_reason_up_to_date(tmp_path):
    assert outdated_reason(*write_files(tmp_path)) is None


@pytest.mark.parametrize("song_mtime", [1_800_000_000, 1_600_000_000])  # newer and older song
def test_outdated_reason_song_changed(tmp_path, song_mtime):
    song, output = write_files(tmp_path)
    os.utime(song, (song_mtime, song_mtime))
    assert outdated_reason(song, output) == "song changed"


def test_outdated_reason_tolerates_coarse_timestamps(tmp_path):
    song, output = write_files(tmp_path)
    os.utime(song, (1_700_000_001, 1_700_000_001))
    assert outdated_reason(song, output) is None


def test_outdated_reason_partial_fingerprint(tmp_path):
    # a 600 s song, but the fingerprint covers only ~60 items (7 s)
    song, output = write_files(tmp_path, "DURATION=600\nFINGERPRINT=" + ",".join(["1"] * 60) + "\n")
    assert outdated_reason(song, output) == "only covers part of the song"
    # fine if a length limit was asked for
    assert outdated_reason(song, output, length=7) is None


def test_outdated_reason_unreadable(tmp_path):
    song, output = write_files(tmp_path, "ERROR: something\n")
    assert outdated_reason(song, output) == "unreadable"
