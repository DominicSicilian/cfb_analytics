"""Typed loading of the generated CSVs."""

import csv

BOOL_FIELDS = {
    "made", "trailing_is_home", "neutral_site", "defense_stopped",
    "went_to_overtime", "trailing_team_won", "is_home", "is_overtime", "won",
}
INT_FIELDS = {
    "season", "week", "game_id", "period", "clock_seconds", "seconds_left",
    "trail_score_before", "lead_score_before", "points_scored", "deficit_after",
    "trail_points_after_regulation", "lead_points_after_regulation",
    "trail_regulation_score", "lead_regulation_score", "overtime_periods",
    "trail_final_score", "lead_final_score", "trail_possessions_after",
    "lead_possessions_after", "margin_before", "max_q4_deficit",
    "trailing_elo", "leading_elo", "team_elo", "opponent_elo",
    "games_with_plays", "games_scheduled", "touchdowns",
    "unclassified_conversions", "down14_situations",
}


def _coerce(row):
    out = {}
    for key, value in row.items():
        if key in BOOL_FIELDS:
            out[key] = value == "True"
        elif key in INT_FIELDS:
            out[key] = int(value) if value not in ("", "None") else None
        else:
            out[key] = value
    return out


def read(path):
    with open(path) as handle:
        return [_coerce(row) for row in csv.DictReader(handle)]


def situations():
    return read("output/situations.csv")


def conversions():
    return read("output/conversions.csv")


def comebacks():
    return read("output/comebacks.csv")
