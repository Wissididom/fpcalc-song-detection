"""Command line interface."""
import argparse
import logging

from . import __version__
from .correlation import correlate, default_threshold, get_audio_duration

SECONDS_PER_DAY = 24 * 60 * 60

def parse_args(argv=None):
    parser = argparse.ArgumentParser(prog="fpcalc-song-detection", description="List the songs that play in a long video or audio file.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("-sf", "--search-file", required=True, help="file to search through for songs")
    parser.add_argument("-fp", "--fingerprints", default="fingerprints", help="fingerprints directory (default: %(default)s)")
    parser.add_argument("-s", "--seconds", action="store_true", help="include seconds in timestamps (H:mm:ss instead of H:mm)")
    parser.add_argument("-t", "--threshold", type=percentage, default=default_threshold * 100,
                        help="minimum correlation in percent for a song to count as found (default: %(default).0f)")
    verbosity = parser.add_mutually_exclusive_group()
    verbosity.add_argument("-v", "--verbose", action="store_true", help="also log the best score of every song")
    verbosity.add_argument("-q", "--quiet", action="store_true", help="only log warnings and errors")
    return parser.parse_args(argv)

def percentage(value):
    value = float(value)
    if not 0 <= value <= 100:
        raise argparse.ArgumentTypeError(f"must be between 0 and 100, got {value:g}")
    return value


def format_timestamp(total_seconds, show_days=False, show_seconds=False):
    """
    Format an offset in seconds as H:mm (or D:HH:mm when show_days is set),
    optionally followed by :ss.
    """
    total_seconds = int(total_seconds)
    days, rest = divmod(total_seconds, SECONDS_PER_DAY)
    hours, rest = divmod(rest, 3600)
    minutes, seconds = divmod(rest, 60)
    if show_days:
        timestamp = f"{days}:{hours:02}:{minutes:02}"
    else:
        timestamp = f"{days * 24 + hours}:{minutes:02}"
    if show_seconds:
        timestamp += f":{seconds:02}"
    return timestamp

def make_songlist(found_songs, duration=0, show_seconds=False):
    """
    Build the song list from (song_name, correlation, offset) tuples.
    Days are only shown when the searched file is longer than 24 hours.
    """
    show_days = duration > SECONDS_PER_DAY
    lines = []
    for song_name, _correlation, offset in found_songs:
        lines.append(f"{format_timestamp(offset, show_days, show_seconds)} - {song_name}")
    return "\n".join(lines)

def main(argv=None):
    args = parse_args(argv)
    # progress goes to stderr, so stdout holds only the song list
    logging.basicConfig(format="%(message)s", level=logging.DEBUG if args.verbose else logging.WARNING if args.quiet else logging.INFO)
    found_songs = correlate(args.search_file, args.fingerprints, threshold=args.threshold / 100)
    print(make_songlist(found_songs, get_audio_duration(args.search_file), args.seconds))
