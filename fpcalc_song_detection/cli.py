"""Command line interface."""
import argparse
import dataclasses
import logging
import os
import sys

from . import __version__
from .correlation import correlate, default_min_duration, default_threshold, get_audio_duration
from .generate import generate
from .output import FORMATS, make_chapters, make_csv, make_json, make_songlist

COMMANDS = ("search", "generate")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="fpcalc-song-detection",
        description="List the songs that play in a long video or audio file.",
        epilog="Without a command, the arguments are passed to 'search'.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)

    # shared logging options, also accepted after the command
    logging_options = argparse.ArgumentParser(add_help=False)
    verbosity = logging_options.add_mutually_exclusive_group()
    verbosity.add_argument("-v", "--verbose", action="store_true", help="log more details")
    verbosity.add_argument("-q", "--quiet", action="store_true", help="only log warnings and errors")

    search = commands.add_parser("search", parents=[logging_options], help="find songs in a video or audio file",
                                 description="Find where the fingerprinted songs play in a video or audio file.")
    search.add_argument("-sf", "--search-file", required=True, help="file to search through for songs")
    search.add_argument("-fp", "--fingerprints", default="fingerprints", help="fingerprints directory (default: %(default)s)")
    search.add_argument("-s", "--seconds", action="store_true", help="include seconds in timestamps (H:mm:ss instead of H:mm)")
    search.add_argument("--exhaustive", action="store_true",
                        help="compare every song in full instead of only those a quick index lookup finds (slower)")
    search.add_argument("-F", "--format", choices=FORMATS, default="text",
                        help="text: a song list (default), json/csv: all details including end times and scores, "
                             "chapters: YouTube chapters for a video description")
    search.add_argument("--no-folders", action="store_true",
                        help="show only song names, without the folders they're in below the fingerprints folder")
    search.add_argument("--intro-title", default="Intro", metavar="TITLE",
                        help="chapters: title of the chapter before the first song (default: %(default)s)")
    search.add_argument("--gap-title", metavar="TITLE",
                        help="chapters: add a chapter with this title where there's no music for 10 s or more")
    search.add_argument("-t", "--threshold", type=percentage, default=default_threshold * 100,
                        help="minimum correlation in percent for a part of a song to count as matching (default: %(default).0f)")
    search.add_argument("-d", "--min-duration", type=positive_int, default=default_min_duration, metavar="SECONDS",
                        help="minimum seconds of a song that must match for it to be listed (default: %(default)s)")

    generate = commands.add_parser("generate", parents=[logging_options], help="fingerprint a folder of songs",
                                   description="Fingerprint every audio file in a folder (and its subfolders).")
    generate.add_argument("-i", "--songs", default="songs", help="folder with the songs (default: %(default)s)")
    generate.add_argument("-o", "--fingerprints", default="fingerprints", help="where to write the fingerprints (default: %(default)s)")
    generate.add_argument("-j", "--jobs", type=positive_int, default=os.cpu_count(),
                          help="songs to fingerprint in parallel (default: number of CPUs, %(default)s)")
    generate.add_argument("-f", "--force", action="store_true", help="re-create all fingerprints, even up-to-date ones")
    generate.add_argument("--prune", action="store_true", help="delete fingerprints whose song no longer exists")
    generate.add_argument("-l", "--length", type=int, default=0, metavar="SECONDS",
                          help="only fingerprint the first SECONDS of each song (default: 0, the whole song)")

    argv = sys.argv[1:] if argv is None else list(argv)
    # before subcommands existed, "fpcalc-song-detection -sf FILE" searched
    if argv and argv[0] not in COMMANDS and argv[0] not in ("-h", "--help", "--version"):
        argv.insert(0, "search")
    return parser.parse_args(argv)

def percentage(value):
    value = float(value)
    if not 0 <= value <= 100:
        raise argparse.ArgumentTypeError(f"must be between 0 and 100, got {value:g}")
    return value

def positive_int(value):
    value = int(value)
    if value < 1:
        raise argparse.ArgumentTypeError(f"must be at least 1, got {value}")
    return value


def main(argv=None):
    args = parse_args(argv)
    # progress goes to stderr, so stdout holds only the song list
    logging.basicConfig(format="%(message)s", level=logging.DEBUG if args.verbose else logging.WARNING if args.quiet else logging.INFO)
    if args.command == "generate":
        _processed, _skipped, failed = generate(
            args.songs, args.fingerprints, jobs=args.jobs, force=args.force, length=args.length, prune=args.prune,
        )
        sys.exit(1 if failed else 0)
    found_songs = correlate(
        args.search_file, args.fingerprints,
        threshold=args.threshold / 100, min_duration=args.min_duration, exhaustive=args.exhaustive,
    )
    duration = get_audio_duration(args.search_file)
    if args.no_folders:
        found_songs = [dataclasses.replace(m, song=m.song.rsplit("/", 1)[-1]) for m in found_songs]
    if args.format == "json":
        print(make_json(found_songs, args.search_file, duration, args.threshold, args.min_duration))
    elif args.format == "csv":
        print(make_csv(found_songs, duration))
    elif args.format == "chapters":
        print(make_chapters(found_songs, duration, intro_title=args.intro_title, gap_title=args.gap_title))
    else:
        print(make_songlist(found_songs, duration, args.seconds))
