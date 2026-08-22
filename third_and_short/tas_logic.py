"""Turn raw CFBD plays into resolved 3rd-and-short series outcomes.

A "series" starts at a 3rd-down snap with distance <= SHORT_YARDS and ends when the
offense either earns a new first down / scores a TD (SUCCESS) or gives the ball up
via punt, field goal, turnover, or turnover on downs (FAILURE). The 4th-down play,
if there is one, belongs to the same series.
"""

from collections import defaultdict

SHORT_YARDS = 3

# Play types that are not scrimmage snaps and should never start or interrupt a series.
NON_SNAP = {
    "Timeout",
    "End Period",
    "End of Half",
    "End of Game",
    "End of Regulation",
    "Kickoff",
    "Kickoff Return (Offense)",
    "Kickoff Return Touchdown",
    "Uncategorized",
}

# The offense lost the ball on this play.
TURNOVER_TYPES = {
    "Interception",
    "Pass Interception Return",
    "Interception Return Touchdown",
    "Fumble Recovery (Opponent)",
    "Fumble Return Touchdown",
    "Blocked Punt",
    "Blocked Punt Touchdown",
    "Punt Return Touchdown",
    "Safety",
}

# Touchdowns scored *by the defense* — never a success for the offense.
DEFENSIVE_TD = {
    "Interception Return Touchdown",
    "Fumble Return Touchdown",
    "Punt Return Touchdown",
    "Kickoff Return Touchdown",
    "Blocked Punt Touchdown",
}

PUNT_TYPES = {"Punt", "Blocked Punt", "Blocked Punt Touchdown", "Punt Return Touchdown"}
FG_TYPES = {"Field Goal Good", "Field Goal Missed", "Blocked Field Goal"}

PASS_TYPES = {
    "Pass Reception",
    "Pass Incompletion",
    "Passing Touchdown",
    "Sack",
    "Pass Interception Return",
    "Interception",
    "Interception Return Touchdown",
    "Pass Completion",
}
RUSH_TYPES = {"Rush", "Rushing Touchdown"}
AMBIGUOUS_TYPES = {"Fumble Recovery (Own)", "Fumble Recovery (Opponent)", "Fumble Return Touchdown", "Safety"}


def playcall(play: dict) -> str:
    """Classify a snap as 'rush', 'pass', 'punt', 'fg', or 'other'."""
    ptype = play.get("playType") or ""
    if ptype in PUNT_TYPES:
        return "punt"
    if ptype in FG_TYPES:
        return "fg"
    if ptype in PASS_TYPES:
        return "pass"
    if ptype in RUSH_TYPES:
        return "rush"
    if ptype in AMBIGUOUS_TYPES:
        # Fumbles/safeties don't say run-vs-pass in the type; the play text does.
        text = (play.get("playText") or "").lower()
        pass_at = min((text.find(t) for t in (" pass ", "pass complete", "pass incomplete", "sacked") if t in text), default=-1)
        rush_at = min((text.find(t) for t in (" run ", " rush", "rushed for") if t in text), default=-1)
        if pass_at >= 0 and (rush_at < 0 or pass_at < rush_at):
            return "pass"
        if rush_at >= 0:
            return "rush"
    return "other"


def _is_offensive_td(play: dict) -> bool:
    ptype = play.get("playType") or ""
    return "Touchdown" in ptype and ptype not in DEFENSIVE_TD


def _gained_first_down(play: dict) -> bool:
    """Fallback conversion test, used only when the drive gives us no following play."""
    if _is_offensive_td(play):
        return True
    ptype = play.get("playType") or ""
    if ptype in TURNOVER_TYPES or ptype in PUNT_TYPES or ptype in FG_TYPES:
        return False
    yards, distance = play.get("yardsGained"), play.get("distance")
    if yards is None or distance is None:
        return False
    return yards >= distance


def _resolve(drive_plays: list, start_idx: int):
    """Resolve one 3rd-and-short series.

    Returns (success: bool, fourth_down_play: dict|None, end_idx: int).

    Primary signal is the down number of the next snap by the same offense: a 1st down
    means the series converted, a 4th down means 3rd down failed. yardsGained is only
    consulted when the drive record runs out (turnover, end of half, end of game),
    because a following snap correctly reflects penalties and short spots that
    yardsGained alone does not.
    """
    third = drive_plays[start_idx]
    offense = third.get("offense")
    fourth = None

    if _is_offensive_td(third):
        return True, None, start_idx

    for idx in range(start_idx + 1, len(drive_plays)):
        nxt = drive_plays[idx]
        if (nxt.get("playType") or "") in NON_SNAP:
            continue
        if nxt.get("offense") != offense:
            # Possession flipped inside the drive record: the series is over.
            return False, fourth, idx

        down = nxt.get("down")
        if down == 1:
            return True, fourth, idx
        if down == 4 and fourth is None:
            fourth = nxt
            if _is_offensive_td(fourth):
                return True, fourth, idx
        # down 2/3/0 (penalty replays, bad data): the series is still live, keep scanning.

    # Drive record ended without a following snap; fall back to the yardage test.
    last = fourth if fourth is not None else third
    return _gained_first_down(last), fourth, len(drive_plays) - 1


def extract_series(plays: list, short_yards: int = SHORT_YARDS) -> list:
    """Return one record per 3rd-and-short series found in `plays`."""
    drives = defaultdict(list)
    for play in plays:
        drives[play.get("driveId")].append(play)

    series = []
    for drive_plays in drives.values():
        drive_plays.sort(key=lambda p: (p.get("playNumber") or 0, str(p.get("id"))))
        resolved_through = -1

        for idx, play in enumerate(drive_plays):
            if idx <= resolved_through:
                continue  # already part of a series we counted (penalty replay, etc.)
            if play.get("down") != 3:
                continue
            distance = play.get("distance")
            if distance is None or not (1 <= distance <= short_yards):
                continue

            third_call = playcall(play)
            if third_call not in ("rush", "pass"):
                # Penalties, timeouts and other non-snaps aren't a 3rd-down playcall.
                continue

            success, fourth, end_idx = _resolve(drive_plays, idx)
            resolved_through = max(resolved_through, end_idx)

            if fourth is None:
                fourth_call = "none"
            else:
                call = playcall(fourth)
                fourth_call = call if call in ("rush", "pass", "punt", "fg") else "other"

            series.append(
                {
                    "game_id": play.get("gameId"),
                    "offense": play.get("offense"),
                    "defense": play.get("defense"),
                    "offense_conference": play.get("offenseConference"),
                    "defense_conference": play.get("defenseConference"),
                    "period": play.get("period"),
                    "distance": distance,
                    "yards_to_goal": play.get("yardsToGoal"),
                    "third_call": third_call,
                    "fourth_call": fourth_call,
                    "went_for_it": fourth_call in ("rush", "pass"),
                    "success": bool(success),
                    "play_text": play.get("playText"),
                }
            )

    return series
