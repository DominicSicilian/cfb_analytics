"""Game-timeline reconstruction and situation detection.

The whole analysis rests on being able to say, for any moment in a game, what the
score was and what happened next. CFBD play rows carry a running score, but a few
rows per game are stale (timeouts and the odd kickoff report a score from earlier
in the game). Football scores never decrease, so a running max per team repairs
those rows without dropping any real information.

Conversions are the other wrinkle. Through 2013 the extra point is its own play
row ("Extra Point Good"); from 2014 on it is folded into the touchdown row's text
("... for a TD (Jane Doe KICK)"). Both eras are handled by reading the *score
delta* of the touchdown sequence -- 6 means the conversion failed, 7 means a kick
was made, 8 means a two-point try was made -- and consulting the text only to tell
a missed kick apart from a failed two-point try.
"""

import re

# Rows that describe no football play. Their score fields are the unreliable ones.
NON_PLAY_TYPES = {
    "Timeout",
    "End Period",
    "End of Half",
    "End of Game",
    "End of Regulation",
    "Uncategorized",
}

REGULATION_PERIODS = 4
PERIOD_SECONDS = 900


def order_plays(plays):
    """Chronological order. The CFBD play id is gameId + a monotonic sequence."""
    return sorted(plays, key=lambda p: str(p["id"]))


def clock_seconds(play):
    clock = play.get("clock") or {}
    return (clock.get("minutes") or 0) * 60 + (clock.get("seconds") or 0)


def seconds_left_in_regulation(play):
    """Seconds remaining in the 4th quarter. Overtime returns 0."""
    period = play.get("period") or 1
    if period > REGULATION_PERIODS:
        return 0
    return (REGULATION_PERIODS - period) * PERIOD_SECONDS + clock_seconds(play)


def score_timeline(plays):
    """Ordered plays annotated with repaired post-play (home, away) scores.

    Returns a list of (play, home_score, away_score). Administrative rows are kept
    in sequence -- they can matter for context -- but never lower a score.
    """
    home_score = away_score = 0
    timeline = []
    for play in order_plays(plays):
        if play.get("playType") not in NON_PLAY_TYPES:
            if play["offense"] == play["home"]:
                candidate_home, candidate_away = play["offenseScore"], play["defenseScore"]
            else:
                candidate_home, candidate_away = play["defenseScore"], play["offenseScore"]
            home_score = max(home_score, candidate_home or 0)
            away_score = max(away_score, candidate_away or 0)
        timeline.append((play, home_score, away_score))
    return timeline


def scoring_events(timeline):
    """Score increases, as dicts with the team that scored and the points added."""
    events = []
    prev_home = prev_away = 0
    for index, (play, home_score, away_score) in enumerate(timeline):
        if home_score > prev_home:
            events.append(
                {"index": index, "play": play, "team": play["home"],
                 "points": home_score - prev_home, "home": home_score, "away": away_score}
            )
        if away_score > prev_away:
            events.append(
                {"index": index, "play": play, "team": play["away"],
                 "points": away_score - prev_away, "home": home_score, "away": away_score}
            )
        prev_home, prev_away = home_score, away_score
    return events


def _merge_conversions(events):
    """Fold a separate extra-point row into the touchdown that preceded it.

    Only a 6-point event followed immediately by a 1- or 2-point event from the
    same team is merged, so back-to-back touchdowns are never collapsed.
    """
    merged = []
    skip = False
    for i, event in enumerate(events):
        if skip:
            skip = False
            continue
        nxt = events[i + 1] if i + 1 < len(events) else None
        if (
            event["points"] == 6
            and nxt is not None
            and nxt["team"] == event["team"]
            and nxt["points"] in (1, 2)
        ):
            combined = dict(event)
            combined["points"] = event["points"] + nxt["points"]
            combined["conversion_play"] = nxt["play"]
            combined["home"], combined["away"] = nxt["home"], nxt["away"]
            # Where the scoring sequence actually ends -- the extra point is its
            # own row before 2014, so it can sit several rows after the touchdown.
            combined["end_index"] = nxt["index"]
            merged.append(combined)
            skip = True
        else:
            plain = dict(event)
            plain["end_index"] = event["index"]
            merged.append(plain)
    return merged


TWO_POINT_PATTERN = re.compile(r"two[\s-]?point|\b2\s?pt\b", re.I)
# Before 2014 a failed two-point try is often described only as the play it was:
# "Team rush attempt failed", "Landry Jones pass attempt failed". A kick is never
# a rush or a pass, so this wording is unambiguous.
TWO_POINT_PLAY_PATTERN = re.compile(r"\b(rush|run|pass)\b[^.]{0,30}\battempt\b[^.]{0,20}\bfailed", re.I)
KICK_TEXT_PATTERN = re.compile(r"extra\s?point|\bpat\b|\bkick\b", re.I)

CONVERSION_TYPE_PATTERN = re.compile(r"extra\s?point|2pt\s?conversion|two.?point", re.I)
# A conversion attempt is always resolved before the ensuing kickoff.
CONVERSION_STOP_TYPES = {"Kickoff", "Kickoff Return (Offense)", "Kickoff Return Touchdown"}


def find_conversion_row(timeline, start_index, lookahead=4):
    """The row describing the conversion attempt after a touchdown, if there is one.

    Before 2014 a failed conversion is its own row -- typed "Extra Point Missed"
    even when it was a two-point try -- and adds no points, so it never shows up
    as a scoring event. It always resolves before the ensuing kickoff.
    """
    for play, _, _ in timeline[start_index + 1: start_index + 1 + lookahead]:
        play_type = play.get("playType") or ""
        if play_type in CONVERSION_STOP_TYPES:
            return None
        if play_type in NON_PLAY_TYPES:
            continue
        text = f"{play_type} {play.get('playText') or ''}"
        if CONVERSION_TYPE_PATTERN.search(text):
            return play
    return None


def classify_touchdown(event):
    """Return (attempt, made) for a touchdown scoring event.

    attempt is "kick", "two_point", or "unknown"; made is True/False. A 7-point
    sequence is a made kick and an 8-point sequence a made two-point try, so only
    the 6-point (failed) case has to be read out of the play text.

    Only text is consulted, never playType: through 2013 every failed conversion
    is typed "Extra Point Missed" regardless of whether a kick or a two-point
    try was attempted.
    """
    points = event["points"]
    if points == 7:
        return "kick", True
    if points == 8:
        return "two_point", True

    conversion_play = event.get("conversion_play")
    if conversion_play is not None:
        text = conversion_play.get("playText") or ""
    else:
        text = event["play"].get("playText") or ""

    if TWO_POINT_PATTERN.search(text) or TWO_POINT_PLAY_PATTERN.search(text):
        return "two_point", False
    if KICK_TEXT_PATTERN.search(text):
        return "kick", False
    return "unknown", False


def touchdown_events(timeline):
    """Every touchdown in the game, with its conversion attempt and result."""
    touchdowns = []
    for event in _merge_conversions(scoring_events(timeline)):
        if event["points"] not in (6, 7, 8):
            continue
        if event["points"] == 6 and "conversion_play" not in event:
            row = find_conversion_row(timeline, event["end_index"])
            if row is not None:
                event["conversion_play"] = row
        attempt, made = classify_touchdown(event)
        event["attempt"] = attempt
        event["made"] = made
        touchdowns.append(event)
    return touchdowns
