#!/usr/bin/python3
# main.py
import argparse

from correlation import correlate, get_audio_duration

SECONDS_PER_DAY = 24 * 60 * 60

def initialize():
    parser = argparse.ArgumentParser()
    parser.add_argument("-sf", "--search-file", help="file to search through for songs")
    parser.add_argument("-fp", "--fingerprints", default="fingerprints", help="fingerprints directory")
    parser.add_argument("-s", "--seconds", action="store_true", help="include seconds in timestamps (H:mm:ss instead of H:mm)")
    return parser.parse_args()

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
    last_song = None
    for song_name, _correlation, offset in found_songs:
        song_name = song_name.replace('.mp3', '')
        if song_name == last_song:
            continue
        lines.append(f"{format_timestamp(offset, show_days, show_seconds)} - {song_name}")
        last_song = song_name
    return "\n".join(lines)

if __name__ == "__main__":
    args = initialize()
    search_file = args.search_file or "input.mp4"
    found_songs = correlate(search_file, args.fingerprints)
    print(make_songlist(found_songs, get_audio_duration(search_file), args.seconds))
