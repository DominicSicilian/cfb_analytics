"""Build every dataset the analysis needs in a single pass over the play cache.

Three tables come out of it:

  situations   one row per "trailing by 14, scored a touchdown" moment, with the
               conversion decision and everything that happened afterwards
  conversions  one row per touchdown league-wide, for conversion base rates by
               season, quarter, time remaining, and home/road
  comebacks    one row per team per game, recording the largest deficit that team
               faced in the fourth quarter and how the game ended -- this is what
               makes it possible to check the "overtime is a coin flip" assumption
"""

import collections
import csv

import fetch
import logic
import situations

REGULATION_PERIODS = 4


def _conversion_rows(year, game, timeline, touchdowns):
    home_team = game["homeTeam"]
    neutral = bool(game.get("neutralSite"))
    rows = []
    for event in touchdowns:
        play = event["play"]
        scoring_is_home = event["team"] == home_team
        home_before = event["home"] - (event["points"] if scoring_is_home else 0)
        away_before = event["away"] - (event["points"] if not scoring_is_home else 0)
        if scoring_is_home:
            own_before, opp_before = home_before, away_before
        else:
            own_before, opp_before = away_before, home_before

        rows.append(
            {
                "season": year,
                "game_id": game["id"],
                "team": event["team"],
                "is_home": scoring_is_home,
                "neutral_site": neutral,
                "period": play.get("period"),
                "clock_seconds": logic.clock_seconds(play),
                "seconds_left": logic.seconds_left_in_regulation(play),
                "is_overtime": (play.get("period") or 1) > REGULATION_PERIODS,
                # Score margin before the touchdown, from the scoring team's view.
                "margin_before": own_before - opp_before,
                "attempt": event["attempt"],
                "made": event["made"],
            }
        )
    return rows


def _comeback_rows(year, game, timeline):
    """Largest fourth-quarter deficit for each team, plus how the game ended."""
    home_team, away_team = game["homeTeam"], game["awayTeam"]
    home_points, away_points = game["homePoints"], game["awayPoints"]

    worst_home_deficit = worst_away_deficit = 0
    saw_fourth_quarter = False
    for play, home_score, away_score in timeline:
        if (play.get("period") or 1) != REGULATION_PERIODS:
            continue
        saw_fourth_quarter = True
        worst_home_deficit = max(worst_home_deficit, away_score - home_score)
        worst_away_deficit = max(worst_away_deficit, home_score - away_score)
    if not saw_fourth_quarter:
        return []

    overtime = situations._went_to_overtime(game)
    rows = []
    for team, opponent, deficit, points, opp_points, is_home in (
        (home_team, away_team, worst_home_deficit, home_points, away_points, True),
        (away_team, home_team, worst_away_deficit, away_points, home_points, False),
    ):
        rows.append(
            {
                "season": year,
                "game_id": game["id"],
                "team": team,
                "opponent": opponent,
                "is_home": is_home,
                "neutral_site": bool(game.get("neutralSite")),
                "max_q4_deficit": deficit,
                "went_to_overtime": overtime,
                "overtime_periods": situations._overtime_periods(game),
                "won": points > opp_points,
                "team_elo": game.get("homePregameElo") if is_home else game.get("awayPregameElo"),
                "opponent_elo": game.get("awayPregameElo") if is_home else game.get("homePregameElo"),
            }
        )
    return rows


def build(seasons=None, verbose=True):
    seasons = seasons or fetch.SEASONS
    all_situations, all_conversions, all_comebacks = [], [], []
    quality = []

    for year in seasons:
        games_by_id = {g["id"]: g for g in fetch.season_games(year)}
        plays_by_game = collections.defaultdict(list)
        for play in fetch.season_plays(year):
            plays_by_game[play["gameId"]].append(play)

        season_situations = situations.build_season(year, games_by_id, plays_by_game)
        all_situations.extend(season_situations)

        touchdown_count = unknown_count = 0
        for game_id, plays in plays_by_game.items():
            game = games_by_id.get(game_id)
            if game is None or game.get("homePoints") is None:
                continue
            timeline = logic.score_timeline(plays)
            touchdowns = logic.touchdown_events(timeline)
            touchdown_count += len(touchdowns)
            unknown_count += sum(1 for t in touchdowns if t["attempt"] == "unknown")
            all_conversions.extend(_conversion_rows(year, game, timeline, touchdowns))
            all_comebacks.extend(_comeback_rows(year, game, timeline))

        quality.append(
            {
                "season": year,
                "games_with_plays": len(plays_by_game),
                "games_scheduled": sum(1 for g in games_by_id.values() if g.get("homePoints") is not None),
                "touchdowns": touchdown_count,
                "unclassified_conversions": unknown_count,
                "down14_situations": len(season_situations),
            }
        )
        if verbose:
            q = quality[-1]
            print(
                f"  {year}: games={q['games_with_plays']:>4}/{q['games_scheduled']:<4} "
                f"TDs={q['touchdowns']:>5} unclassified={q['unclassified_conversions']:>3} "
                f"({q['unclassified_conversions']/max(q['touchdowns'],1):.2%}) "
                f"down-14={q['down14_situations']:>3}",
                flush=True,
            )

    return all_situations, all_conversions, all_comebacks, quality


def write_csv(rows, path):
    if not rows:
        return
    with open(path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    sits, convs, comebacks, quality = build()
    write_csv(sits, "output/situations.csv")
    write_csv(convs, "output/conversions.csv")
    write_csv(comebacks, "output/comebacks.csv")
    write_csv(quality, "output/data_quality.csv")
    print(f"\nsituations={len(sits)} conversions={len(convs)} comebacks={len(comebacks)}")
    print(f"CFBD: {fetch.cache_report()}")
