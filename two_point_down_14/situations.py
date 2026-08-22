"""Find every "trailing by 14, score a touchdown" moment and record what followed.

One row per situation. The decision under study is what the trailing team does
with the conversion: kick to cut the lead to 7, or go for two to try to cut it
to 6. Everything needed to judge that decision -- the game state at the moment,
the conversion result, who scored afterwards, and how the game ended -- is
resolved here so the analysis scripts only have to count.
"""

import collections

import fetch
import logic

REGULATION_PERIODS = 4


def _regulation_scores(game):
    """(home, away) points through four quarters, or None if line scores are absent."""
    home_lines, away_lines = game.get("homeLineScores"), game.get("awayLineScores")
    if not home_lines or not away_lines:
        return None
    return sum(home_lines[:REGULATION_PERIODS]), sum(away_lines[:REGULATION_PERIODS])


def _went_to_overtime(game):
    home_lines = game.get("homeLineScores") or []
    away_lines = game.get("awayLineScores") or []
    return max(len(home_lines), len(away_lines)) > REGULATION_PERIODS


def _overtime_periods(game):
    home_lines = game.get("homeLineScores") or []
    return max(0, max(len(home_lines), len(game.get("awayLineScores") or [])) - REGULATION_PERIODS)


def build_season(year, games_by_id, plays_by_game):
    """Every down-14 touchdown situation in one season."""
    rows = []
    for game_id, plays in plays_by_game.items():
        game = games_by_id.get(game_id)
        if game is None or game.get("homePoints") is None:
            continue

        timeline = logic.score_timeline(plays)
        touchdowns = logic.touchdown_events(timeline)
        if not touchdowns:
            continue

        home_team, away_team = game["homeTeam"], game["awayTeam"]
        home_points, away_points = game["homePoints"], game["awayPoints"]
        regulation = _regulation_scores(game)

        for event in touchdowns:
            scoring_team = event["team"]
            # Scores the instant before the touchdown was scored.
            home_before = event["home"] - (event["points"] if scoring_team == home_team else 0)
            away_before = event["away"] - (event["points"] if scoring_team == away_team else 0)

            if scoring_team == home_team:
                trail_before, lead_before = home_before, away_before
            else:
                trail_before, lead_before = away_before, home_before

            if lead_before - trail_before != 14:
                continue

            play = event["play"]
            trailing_is_home = scoring_team == home_team
            opponent = away_team if trailing_is_home else home_team

            # Everything the two teams scored after this sequence, split by
            # whether it happened in regulation or in overtime.
            after = _points_after(timeline, event["end_index"], event["home"], event["away"])
            possessions = _possessions_after(timeline, event["end_index"])

            if trailing_is_home:
                trail_final, lead_final = home_points, away_points
                trail_reg_after, lead_reg_after = after["home_regulation"], after["away_regulation"]
            else:
                trail_final, lead_final = away_points, home_points
                trail_reg_after, lead_reg_after = after["away_regulation"], after["home_regulation"]

            if regulation is None:
                trail_regulation = lead_regulation = None
            elif trailing_is_home:
                trail_regulation, lead_regulation = regulation
            else:
                lead_regulation, trail_regulation = regulation

            rows.append(
                {
                    "season": year,
                    "week": game.get("week"),
                    "season_type": game.get("seasonType"),
                    "game_id": game_id,
                    "trailing_team": scoring_team,
                    "leading_team": opponent,
                    "trailing_is_home": trailing_is_home,
                    "neutral_site": bool(game.get("neutralSite")),
                    "trailing_elo": game.get("homePregameElo") if trailing_is_home else game.get("awayPregameElo"),
                    "leading_elo": game.get("awayPregameElo") if trailing_is_home else game.get("homePregameElo"),
                    "period": play.get("period"),
                    "clock_seconds": logic.clock_seconds(play),
                    "seconds_left": logic.seconds_left_in_regulation(play),
                    "trail_score_before": trail_before,
                    "lead_score_before": lead_before,
                    "attempt": event["attempt"],
                    "made": event["made"],
                    "points_scored": event["points"],
                    # Deficit once the conversion is settled: 8 (failed), 7 (kick), 6 (two-point).
                    "deficit_after": 14 - event["points"],
                    "trail_points_after_regulation": trail_reg_after,
                    "lead_points_after_regulation": lead_reg_after,
                    "defense_stopped": lead_reg_after == 0,
                    "trail_possessions_after": possessions.get(scoring_team, 0),
                    "lead_possessions_after": possessions.get(opponent, 0),
                    "trail_regulation_score": trail_regulation,
                    "lead_regulation_score": lead_regulation,
                    "went_to_overtime": _went_to_overtime(game),
                    "overtime_periods": _overtime_periods(game),
                    "trail_final_score": trail_final,
                    "lead_final_score": lead_final,
                    "trailing_team_won": trail_final > lead_final,
                }
            )
    return rows


KICKOFF_TYPES = {"Kickoff", "Kickoff Return (Offense)", "Kickoff Return Touchdown"}


def _possessions_after(timeline, end_index):
    """Distinct offensive possessions each team had after `end_index`, in regulation.

    This is what decides whether the go-for-two argument even applies: it assumes
    the trailing team gets exactly one more possession.
    """
    seen = set()
    counts = {}
    for play, _, _ in timeline[end_index + 1:]:
        if (play.get("period") or 1) > REGULATION_PERIODS:
            break
        play_type = play.get("playType") or ""
        if play_type in logic.NON_PLAY_TYPES or play_type in KICKOFF_TYPES:
            continue
        key = (play["offense"], play.get("driveNumber"))
        if key in seen:
            continue
        seen.add(key)
        counts[play["offense"]] = counts.get(play["offense"], 0) + 1
    return counts


def _points_after(timeline, end_index, home_at, away_at):
    """Points each team added after the scoring sequence ending at `end_index`,
    split at the end of regulation."""
    home_reg = away_reg = None
    home_end = home_at
    away_end = away_at

    for play, home_score, away_score in timeline[end_index + 1:]:
        if (play.get("period") or 1) > REGULATION_PERIODS and home_reg is None:
            home_reg, away_reg = home_end, away_end
        home_end, away_end = home_score, away_score

    if home_reg is None:
        home_reg, away_reg = home_end, away_end

    return {
        "home_regulation": home_reg - home_at,
        "away_regulation": away_reg - away_at,
    }


def build_all(seasons=None, verbose=True):
    seasons = seasons or fetch.SEASONS
    all_rows = []
    for year in seasons:
        games_by_id = {g["id"]: g for g in fetch.season_games(year)}
        plays_by_game = collections.defaultdict(list)
        for play in fetch.season_plays(year):
            plays_by_game[play["gameId"]].append(play)
        rows = build_season(year, games_by_id, plays_by_game)
        if verbose:
            print(f"  {year}: {len(plays_by_game):>4} games with plays -> {len(rows):>3} down-14 touchdowns", flush=True)
        all_rows.extend(rows)
    return all_rows
