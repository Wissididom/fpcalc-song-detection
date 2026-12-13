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

### Prebuilt (Linux x86_64)

Download `fpcalc-song-detection-linux-x86_64.tar.gz` from the
[nightly release](https://github.com/Wissididom/fpcalc-song-detection/releases/tag/nightly).
It's built automatically from the latest `main`. Then:

```sh
tar -xzf fpcalc-song-detection-linux-x86_64.tar.gz
cd fpcalc-song-detection
./fpcalc-song-detection --help
```

The archive also contains `fpcalc-gen`. You still need `fpcalc` and `ffmpeg`
installed.

### From source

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

Put the songs you want to detect, as `.mp3` files (subfolders are fine), in a `songs/`
directory and run:

```sh
./fpcalc-gen
```

This writes one fingerprint per song to `fingerprints/`, mirroring the folder
structure (`songs/Artist/Song.mp3` → `fingerprints/Artist/Song.mp3.fpcalc`).
It runs in parallel on all CPU cores and skips songs that already have a
fingerprint, so you can re-run it after adding songs.

### 2. Search a file

```sh
./fpcalc-song-detection -sf my-video.mp4
```

| Option | Default | Description |
|---|---|---|
| `-sf`, `--search-file` | *(required)* | Video or audio file to search (anything ffmpeg can read) |
| `-fp`, `--fingerprints` | `fingerprints` | Directory with the `.fpcalc` files from step 1 |
| `-s`, `--seconds` | off | Include seconds in timestamps (`H:mm:ss`) |
| `-t`, `--threshold` | `60` | Minimum similarity in percent for a song to count as found. Raise it if you get false positives. |

The program prints progress while it runs, then the song list at the end. Each
line is `timestamp - song`, where the song is its path inside `fingerprints/`
without the extension. When several matches in a row are the same song, only
the first one is listed.

Timestamps are `H:mm` (e.g. `1:02`), or `H:mm:ss` with `--seconds`. If the
searched file is longer than 24 hours, a day field is added in front:
`D:HH:mm` (e.g. `1:03:15`), or `D:HH:mm:ss` with `--seconds`.

## How it works

1. The input is scanned in overlapping windows: 500 s long, advancing 10 s at a
   time. For each window, ffmpeg decodes the audio and `fpcalc -raw` turns it
   into a fingerprint (about 8 integers per second of audio).
2. Each song fingerprint is compared with the window's fingerprint at
   shifts of ±150 points (about ±19 s). The similarity is the share of
   matching bits.
3. If the best similarity is at least 60 %, the song is reported at that
   window's start time.

That makes the timestamps approximate: they land on 10 s steps and can be off
by up to the shift range above.

## Tuning

Adjust these in `correlation.py`:

| Setting | Default | Meaning |
|---|---|---|
| `sample_time` | `500` | Window length in seconds. Keep it in step with `sample_size` in `fpcalc-gen`. |
| `span` | `150` | Maximum shift, in fingerprint points, tried when aligning a song with a window |
| `step` | `1` | Shift increment for that alignment |
| `min_overlap` | `20` | Minimum number of overlapping points for a comparison to count |
| `window_step` (in `correlate`) | `10` | Seconds between windows. Lower is more precise, but slower. |

## Limitations

- Every window is decoded and fingerprinted separately, so long inputs take a
  while.
- `fpcalc-gen` only picks up `.mp3` files.
- Songs that are very quiet, heavily talked over, pitched or sped up may not
  be detected.

## Credits

This project is based on [kdave/audio-compare](https://github.com/kdave/audio-compare),
which provided the original fingerprint cross-correlation approach.

## License

[MIT](LICENSE)
