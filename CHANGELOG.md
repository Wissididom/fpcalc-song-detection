# Changelog

All notable changes to this project are documented here. The format is based
on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
uses [Semantic Versioning](https://semver.org/).

To release, see [Releasing](README.md#releasing) in the README.

## [Unreleased]

## [0.1.0] - 2026-12-13

The first release. Compared with the initial version of the scripts:

### Added
- `generate` command that fingerprints a folder of songs (replaces the
  `fpcalc-gen` script), in parallel, for mp3, flac, ogg, opus, m4a, aac, wav,
  wma, aiff and the audio of mp4/webm/mka files.
- Songs are found even when they're cut in or out, partly talked over, or
  already playing when the file starts, and every play has an end time.
- Whole songs are fingerprinted instead of only their first 500 s, so later
  parts of long songs are recognised too (`generate --length` keeps a limit).
- ffmpeg/ffprobe are no longer needed: the file's duration comes from fpcalc.
- `generate` re-creates fingerprints of changed songs and of fingerprints
  that only cover part of a song, reports fingerprints whose song is gone,
  and deletes them with `--prune`.
- Output formats: `--format json`, `csv` and `chapters` (YouTube chapters
  with `--intro-title` and `--gap-title`), and `--no-folders`.
- `--seconds` for `H:mm:ss` timestamps; days are added for files longer than
  24 hours.
- `--threshold`, `--min-duration`, `--exhaustive`, `-v`/`--verbose`,
  `-q`/`--quiet` and `--version`.
- Installable with pip/pipx as the `fpcalc-song-detection` command
  (`pyproject.toml`), and runnable with `python -m fpcalc_song_detection`.
- Prebuilt binaries for Linux (x86_64, ARM64), macOS (Apple Silicon) and
  Windows, with signed build provenance.
- Tests, linting (ruff, zizmor) and CI on Linux, macOS and Windows.

### Changed
- The searched file is fingerprinted once instead of in overlapping
  windows: about 80 times faster (a 94-minute video takes about 7 s).
- An index lookup skips songs that can't be in the file, so large song
  libraries stay fast; `--exhaustive` compares every song.
- Timestamps are where a song is first heard, to about a second, instead of
  the start of a 10 s window that could be tens of seconds early.
- The default threshold is 75 % instead of 60 %, which let unrelated audio
  through; short excerpts such as previews are ignored (`--min-duration`).
- Search is the `search` command; calling without a command still searches.
- `--search-file` is required instead of defaulting to `input.mp4`.
- Progress messages go to stderr, so stdout holds only the results.
- A song that plays twice in a row is listed twice.

### Fixed
- Songs in the last 500 s of a file were never found.
- Only the first 120 s of each 500 s window were fingerprinted.
- The cross-correlation step was 10 instead of 1, and reported offsets were
  wrong.
- Short songs crashed the run.
- Unreadable fingerprint files crashed the run; songs fpcalc can't read no
  longer leave broken fingerprint files behind.
- Song names kept the fingerprints folder (e.g. with `-fp ./fingerprints/`)
  and lost `.mp3` anywhere in the name.
- The unrelated `correlation` package from PyPI was installed as a dependency.
