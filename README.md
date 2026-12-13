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

The [nightly release](https://github.com/Wissididom/fpcalc-song-detection/releases/tag/nightly)
is built automatically from the latest `main` for:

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

Each nightly archive has a signed build provenance attestation. To check that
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
It runs in parallel on all CPU cores and skips songs that already have a
fingerprint, so you can re-run it after adding songs. Songs that can't be read
are reported, no fingerprint is written for them, and the command exits with
status 1.

| Option | Default | Description |
|---|---|---|
| `-i`, `--songs` | `songs` | Folder with the songs |
| `-o`, `--fingerprints` | `fingerprints` | Where to write the fingerprints |
| `-j`, `--jobs` | number of CPUs | Songs to fingerprint in parallel |
| `-f`, `--force` | off | Also re-create fingerprints that already exist |

(This replaces the old `fpcalc-gen` script and writes exactly the same files.)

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
| `-t`, `--threshold` | `75` | Minimum similarity in percent for a song to count as found. Raise it if you get false positives. |

The song list is printed to stdout, and progress messages to stderr, so you can
save just the list with `> songs.txt`. Each line is `timestamp - song`, where the song is its path inside `fingerprints/`
without the extension. A song that plays more than once is listed every time.

Timestamps are `H:mm` (e.g. `1:02`), or `H:mm:ss` with `--seconds`. If the
searched file is longer than 24 hours, a day field is added in front:
`D:HH:mm` (e.g. `1:03:15`), or `D:HH:mm:ss` with `--seconds`.

## How it works

1. `fpcalc -raw` fingerprints the whole searched file once. A fingerprint is a
   list of 32-bit numbers, one for about every 0.124 s of audio.
2. Each song's fingerprint (its first 500 s at most) is compared with the
   searched file's fingerprint at **every** position. The score at a
   position is the share of matching bits. Unrelated audio scores around
   50 %, and a song that really starts there usually scores above 90 %.
3. Every position that scores at least the threshold (75 % by default) is a
   candidate. Of candidates closer together than the song's length, only the
   best one counts, so a song that plays twice is found twice.
4. Near the end of the file a song is compared with what's left, as long as
   at least 30 s overlap, so songs that play at the very end are found too.

Timestamps are where the song's fingerprint lines up best, accurate to a
fraction of a second.

## Tuning

Use `--threshold` on the command line if you get false positives (raise it)
or miss songs that are talked over (lower it). These constants live in
`correlation.py`:

| Setting | Default | Meaning |
|---|---|---|
| `sample_time` | `500` | Seconds from the start of each song that are compared. Also the length `generate` fingerprints. |
| `min_overlap_time` | `30` | Minimum seconds of a song that must lie within the searched file |
| `default_threshold` | `0.75` | Default for `--threshold` |

## Limitations

- Songs are matched from their beginning. A song that's cut in or has a
  different intro scores lower and may be missed.
- Songs that are very quiet, heavily talked over, pitched or sped up may not
  be detected.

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
matching). The project
metadata and the ruff and pytest settings are in `pyproject.toml`. The
version is `__version__` in `fpcalc_song_detection/__init__.py`.
`requirements*.txt` pin exact versions for CI and the release build.

## Credits

This project is based on [kdave/audio-compare](https://github.com/kdave/audio-compare),
which provided the original fingerprint cross-correlation approach.

## License

[MIT](LICENSE)
