# fpcalc-song-detection

Find out which songs play in a long video or audio file (a stream VOD, DJ set or
compilation, for example) and when, and get a timestamped song list:

```
0:00 - Artist - First Song
0:04 - Artist - Second Song
1:02 - Another Artist - Third Song
```

It uses [Chromaprint](https://acoustid.org/chromaprint)'s `fpcalc` to fingerprint
your songs and the input, then cross-correlates the fingerprints to find where
each song appears. It's based on [kdave/audio-compare](https://github.com/kdave/audio-compare).

## Requirements

These tools must be on your `PATH`:

| Tool | Package |
|---|---|
| `fpcalc` | Arch: `chromaprint` · Debian/Ubuntu: `libchromaprint-tools` · macOS: `brew install chromaprint` |
| `ffmpeg`, `ffprobe` | `ffmpeg` |

To run from source you also need Python ≥ 3.12.

## Installation

### Prebuilt

Download the archive for your platform from the
[latest release](https://github.com/Wissididom/fpcalc-song-detection/releases/latest),
or from the [nightly release](https://github.com/Wissididom/fpcalc-song-detection/releases/tag/nightly),
which is built automatically from the latest `main`:

| Platform | File |
|---|---|
| Linux x86_64 | `fpcalc-song-detection-linux-x86_64.tar.gz` |
| Linux ARM64 | `fpcalc-song-detection-linux-arm64.tar.gz` |
| macOS (Apple Silicon) | `fpcalc-song-detection-macos-arm64.tar.gz` |
| Windows x86_64 | `fpcalc-song-detection-windows-x86_64.zip` |

```sh
tar -xzf fpcalc-song-detection-linux-x86_64.tar.gz
cd fpcalc-song-detection
./fpcalc-song-detection --help
```

On Windows, unzip it and run `fpcalc-song-detection.exe` from a terminal. You
still need `fpcalc` and `ffmpeg` installed and on your `PATH`. For Windows,
`fpcalc` is in the [Chromaprint downloads](https://acoustid.org/chromaprint).

The macOS build isn't signed. If macOS refuses to open it, remove the
quarantine flag once: `xattr -dr com.apple.quarantine fpcalc-song-detection`.

Each release and nightly archive has a signed build provenance attestation. To check that
an archive was built by this repository's CI:

```sh
gh attestation verify fpcalc-song-detection-linux-x86_64.tar.gz --repo Wissididom/fpcalc-song-detection
```

### With pip

Install it as a command with [pipx](https://pipx.pypa.io) (or `uv tool install`,
or `pip install` inside a virtual environment):

```sh
pipx install git+https://github.com/Wissididom/fpcalc-song-detection.git
fpcalc-song-detection --help
```

In the commands below, use `fpcalc-song-detection` instead of
`./fpcalc-song-detection`.

### From a checkout

```sh
git clone https://github.com/Wissididom/fpcalc-song-detection.git
cd fpcalc-song-detection
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

In the commands below, use `python3 main.py` instead of `./fpcalc-song-detection`.

## Usage

### 1. Fingerprint your songs

Put the songs you want to detect in a `songs/` folder (subfolders are fine) and
run:

```sh
./fpcalc-song-detection generate
```

Supported files: `.mp3`, `.flac`, `.ogg`, `.opus`, `.m4a`, `.aac`, `.wav`,
`.wma`, `.aiff`/`.aif`, and the audio track of `.mp4`, `.webm` and `.mka`.
Other files are ignored.

This writes one fingerprint per song to `fingerprints/`, mirroring the folder
structure (`songs/Artist/Song.mp3` → `fingerprints/Artist/Song.mp3.fpcalc`).
It runs in parallel on all CPU cores. Re-run it whenever your songs change:

- new songs get a fingerprint;
- changed songs get a new one: each fingerprint gets its song's modification
  time, and if they differ, the song was changed or replaced (even by an older
  file);
- fingerprints that only cover part of a song (from `fpcalc-gen`, older
  versions or `--length`) are re-created;
- up-to-date fingerprints are skipped;
- fingerprints whose song is gone are reported, since they would still be
  found by searches; `--prune` deletes them.

Songs that can't be read are reported, no fingerprint is written for them, and
the command exits with status 1.

| Option | Default | Description |
|---|---|---|
| `-i`, `--songs` | `songs` | Folder with the songs |
| `-o`, `--fingerprints` | `fingerprints` | Where to write the fingerprints |
| `-j`, `--jobs` | number of CPUs | Songs to fingerprint in parallel |
<<<<<<< HEAD
| `-f`, `--force` | off | Re-create all fingerprints, even up-to-date ones |
| `--prune` | off | Delete fingerprints whose song no longer exists |
=======
| `-f`, `--force` | off | Also re-create fingerprints that already exist |
>>>>>>> origin/main
| `-l`, `--length` | `0` | Only fingerprint the first this many seconds of each song (`0`: the whole song) |

(This replaces the old `fpcalc-gen` script. That one only fingerprinted the
first 500 s of each song; `generate` fingerprints whole songs, so long songs
are also recognised by their later parts.)

### 2. Search a file

```sh
./fpcalc-song-detection search -sf my-video.mp4
```

`search` is the default command, so `./fpcalc-song-detection -sf my-video.mp4`
works too.

| Option | Default | Description |
|---|---|---|
| `-sf`, `--search-file` | *(required)* | Video or audio file to search (anything ffmpeg can read) |
| `-fp`, `--fingerprints` | `fingerprints` | Directory with the `.fpcalc` files from step 1 |
| `-s`, `--seconds` | off | Include seconds in timestamps (`H:mm:ss`) |
| `-v`, `--verbose` / `-q`, `--quiet` | | Log more (the best score of every song) or only warnings |
| `-t`, `--threshold` | `75` | Minimum similarity in percent for a part of a song to count as matching |
| `-d`, `--min-duration` | `40` | Minimum seconds of a song that must be heard for it to be listed |
| `--exhaustive` | off | Compare every song in full instead of only those the index finds (slower, see below) |
| `-F`, `--format` | `text` | `text`, `json`, `csv` or `chapters` (see below) |
| `--no-folders` | off | Show only song names, without their folders |
| `--intro-title` | `Intro` | `chapters`: title of the chapter before the first song |
| `--gap-title` | — | `chapters`: add a chapter with this title where there's no music for 10 s or more |

The song list is printed to stdout, and progress messages to stderr, so you can
save just the list with `> songs.txt`. Each line is `timestamp - song`, where the song is its path inside `fingerprints/`
without the extension. A song that plays more than once is listed every time.

Timestamps are `H:mm` (e.g. `1:02`), or `H:mm:ss` with `--seconds`. If the
searched file is longer than 24 hours, a day field is added in front:
`D:HH:mm` (e.g. `1:03:15`), or `D:HH:mm:ss` with `--seconds`.

#### Other formats

- **`--format json`**: every play with `start`, `end` (in seconds) and
  `score` (in percent), plus the settings used. Good for scripts.
- **`--format csv`**: the same as a table (`start`, `end` as `H:mm:ss` and in
  seconds, `score`, `song`), e.g. for a spreadsheet.
- **`--format chapters`**: [YouTube chapters](https://support.google.com/youtube/answer/9884579)
  to paste into a video description. They start with `0:00 Intro` (or the first
  song if it starts within 10 s), and each chapter is at least 10 s long, as
  YouTube requires. If two chapters would be closer, the earlier one takes the
  later one's title. Use `--gap-title` to mark parts without music, and
  `--no-folders` to leave folder names out of the titles:

  ```sh
  ./fpcalc-song-detection -sf vod.mp4 -q -F chapters --no-folders --gap-title "Talking"
  ```
  ```
  0:00 Intro
  8:21 Party In The USA by Miley Cyrus
  11:47 Talking
  16:41 The Boy Is Mine by Ariana Grande
  ```

## How it works

1. `fpcalc -raw` fingerprints the whole searched file once. A fingerprint is a
   list of 32-bit numbers, one for about every 0.124 s of audio.
2. A quick index lookup finds the songs that may be in the file: in a real
   play, many fingerprint items (13–33 % in tests) are exactly equal to the
   file's, all at the same alignment. Only songs with at least 10 such
   items are compared in full; the rest are skipped. This makes large
   libraries fast (about 0.2 ms per song that isn't played).
3. Each remaining song's fingerprint is split into 20 s
   segments. Every segment is compared with the searched file's fingerprint
   at **every** position. The score at a position is the share of matching
   bits. Unrelated audio scores around 50 %, and the right part of a song
   usually scores above 90 %.
4. Every position where a segment scores at least the threshold (75 % by
   default) says where the song would have started. Segments that agree on
   the same start are one play. That way a song is found even if it's cut in
   or out, partly talked over, or already playing when the file starts.
5. If the song's first (last) segment matched, the play starts (ends) where
   the song does. Otherwise the cut is found to about a second by following
   the match outwards.
6. A play must be heard for at least 40 s (`--min-duration`). This drops
   short previews, like a song selection menu playing part of a song shortly
   before it's played for real. Of plays of the same song that overlap in
   time (e.g. a repeated chorus matching at another alignment), only the one
   with the most matching segments counts. A song that plays twice is found
   twice, even if different parts of it are played.

Timestamps are where a song is first heard, accurate to about a second.

## Tuning

On the command line:

- `--threshold`: raise it if you get false positives, lower it if songs that
  are talked over are missed.
- `--min-duration`: raise it if previews or short excerpts are listed, lower
  it if songs that are only played briefly are missed.
- `--exhaustive`: if you suspect the index misses a song (for example one
  that's pitched or heavily distorted), compare every song in full. In all
  tests so far it found exactly the same songs, just more slowly.

These constants live in `correlation.py`:

| Setting | Default | Meaning |
|---|---|---|
| `segment_time` | `20` | Length of the segments songs are matched in |
| `default_threshold` | `0.75` | Default for `--threshold` |
| `default_min_duration` | `40` | Default for `--min-duration` |
| `min_index_votes` | `10` | Equal fingerprint items a song needs at one alignment to be compared in full |

## Limitations

<<<<<<< HEAD
- Fingerprints made by `fpcalc-gen` only cover the first 500 s of each song.
  They still work, but later parts of longer songs aren't recognised until
  `generate` re-creates them (it does so automatically).
- `generate` notices changed songs by their modification time. A song
  replaced by a different file with the same modification time isn't
  noticed; use `generate --force` then.
=======
- Fingerprints made before whole songs were fingerprinted (by `fpcalc-gen`
  or older versions) only cover the first 500 s of each song. They still
  work, but later parts of longer songs aren't recognised. Re-create them
  with `generate --force`.
>>>>>>> origin/main
- Songs that are very quiet, heavily talked over, pitched or sped up may not
  be detected.
- Very short songs (under `--min-duration`) must be heard almost completely
  (80 %).

## Development

```sh
pip install -r requirements-dev.txt -e .
ruff check .
zizmor .
python -m pytest
```

The end-to-end test (`tests/test_end_to_end.py`) generates songs and a mix,
then runs the `generate` and `search` commands on them. It's skipped if `fpcalc` or
`ffmpeg` is missing. CI runs lint (ruff for Python, [zizmor](https://docs.zizmor.sh) for the
GitHub Actions workflows) and tests on every push and pull request.
The nightly release is only published when they pass.

The code lives in the `fpcalc_song_detection` package (`cli.py` for the
command line, `generate.py` for fingerprinting songs, `correlation.py` for
matching, `output.py` for the output formats). The project
metadata and the ruff and pytest settings are in `pyproject.toml`. The
version is `__version__` in `fpcalc_song_detection/__init__.py`.
`requirements*.txt` pin exact versions for CI and the release build.

## Releasing

Changes are collected under `## [Unreleased]` in [CHANGELOG.md](CHANGELOG.md).
To release version `X.Y.Z`:

1. Rename `## [Unreleased]` to `## [X.Y.Z] - YYYY-MM-DD` and add a new, empty
   `## [Unreleased]` above it.
2. Set `__version__ = "X.Y.Z"` in `fpcalc_song_detection/__init__.py`.
3. Check both with `python3 scripts/release_notes.py vX.Y.Z` (it prints the
   release notes), and merge the change into `main`.
4. Tag that commit and push the tag:

   ```sh
   git tag vX.Y.Z
   git push origin vX.Y.Z
   ```

CI then runs lint, tests and all builds, and publishes the release with the
changelog section as notes and the archives for every platform, with signed
build provenance. A version with a suffix, such as `v1.0.0-rc.1`, becomes a
prerelease. If the tag doesn't match `__version__` or the changelog has no
section for it, CI fails before building.

## Credits

This project is based on [kdave/audio-compare](https://github.com/kdave/audio-compare),
which provided the original fingerprint cross-correlation approach.

## License

[MIT](LICENSE)
