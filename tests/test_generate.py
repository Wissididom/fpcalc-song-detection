import os

from fpcalc_song_detection.generate import find_songs, fingerprint_path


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
