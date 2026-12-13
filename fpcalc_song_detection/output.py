"""Turn the found songs into text, JSON, CSV or YouTube chapters."""
import csv
import io
import json
import logging

from . import __version__

log = logging.getLogger(__name__)

SECONDS_PER_DAY = 24 * 60 * 60
FORMATS = ("text", "json", "csv", "chapters")
# YouTube only shows chapters if there are at least 3, each at least 10 s long
MIN_CHAPTERS = 3
MIN_CHAPTER_LENGTH = 10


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
    Build the song list from Match objects.
    Days are only shown when the searched file is longer than 24 hours.
    """
    show_days = duration > SECONDS_PER_DAY
    lines = []
    for match in found_songs:
        lines.append(f"{format_timestamp(round(match.start), show_days, show_seconds)} - {match.song}")
    return "\n".join(lines)


def make_json(found_songs, search_file, duration, threshold, min_duration):
    """All results with times in seconds, plus the settings used."""
    return json.dumps({
        "version": __version__,
        "search_file": search_file,
        "duration": duration,
        "threshold": threshold,
        "min_duration": min_duration,
        "songs": [
            {"song": m.song, "start": round(m.start, 1), "end": round(m.end, 1), "score": round(m.score, 1)}
            for m in found_songs
        ],
    }, indent=2, ensure_ascii=False)


def make_csv(found_songs, duration=0):
    """One row per play: start, end (as H:mm:ss and in seconds), score and song."""
    show_days = duration > SECONDS_PER_DAY
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["start", "end", "start_seconds", "end_seconds", "score", "song"])
    for m in found_songs:
        writer.writerow([
            format_timestamp(round(m.start), show_days, show_seconds=True),
            format_timestamp(round(m.end), show_days, show_seconds=True),
            round(m.start, 1), round(m.end, 1), round(m.score, 1), m.song,
        ])
    return buffer.getvalue().rstrip("\n")


def youtube_timestamp(total_seconds):
    """M:SS, or H:MM:SS from one hour on, as in YouTube video descriptions."""
    hours, rest = divmod(int(total_seconds), 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


def make_chapters(found_songs, duration=None, intro_title="Intro", gap_title=None):
    """
    YouTube chapters: "M:SS Title" lines starting at 0:00.

    Before the first song there's an `intro_title` chapter. With `gap_title`,
    a chapter with that title is added where a song ends and the next one
    starts at least MIN_CHAPTER_LENGTH seconds later.

    YouTube rejects chapters shorter than MIN_CHAPTER_LENGTH. If a chapter
    would start sooner than that after the previous one, the previous one
    takes its title instead (so no song is lost, it just starts a few seconds
    early). A last chapter that would be too short before the end of the
    video (`duration`) is left out.
    """
    chapters = []  # (start seconds, title)
    for i, m in enumerate(found_songs):
        chapters.append((round(m.start), m.song))
        following = found_songs[i + 1].start if i + 1 < len(found_songs) else duration
        if gap_title and following is not None and following - m.end >= MIN_CHAPTER_LENGTH:
            chapters.append((round(m.end), gap_title))
    chapters.insert(0, (0, intro_title))

    kept = []
    for start, title in chapters:
        if kept and start - kept[-1][0] < MIN_CHAPTER_LENGTH:
            if kept[-1][1] != intro_title or kept[-1][0] != 0:
                log.warning("Chapter %r at %s is shorter than %d s, %r starts there instead",
                            kept[-1][1], youtube_timestamp(kept[-1][0]), MIN_CHAPTER_LENGTH, title)
            kept[-1] = (kept[-1][0], title)
        else:
            kept.append((start, title))
    if duration is not None and len(kept) > 1 and duration - kept[-1][0] < MIN_CHAPTER_LENGTH:
        log.warning("Leaving out chapter %r at %s: less than %d s before the end",
                    kept[-1][1], youtube_timestamp(kept[-1][0]), MIN_CHAPTER_LENGTH)
        kept.pop()
    if len(kept) < MIN_CHAPTERS:
        log.warning("Only %d chapter(s); YouTube needs at least %d to show chapters", len(kept), MIN_CHAPTERS)
    return "\n".join(f"{youtube_timestamp(start)} {title}" for start, title in kept)
