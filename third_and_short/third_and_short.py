#!/usr/bin/env python3
"""3rd-and-short outcomes by team, for a full CFB season, from CFBD play-by-play.

A team faces a "3rd and short" whenever it snaps the ball on 3rd down with 3 or fewer
yards to go. That situation is scored as:

  SUCCESS  first down or touchdown, earned on either the 3rd-down or the 4th-down play
  FAILURE  punt, field goal attempt, turnover, or turnover on downs

Reported per team, each with a national rank:
  * overall success rate
  * success rate split by the 3rd-down playcall (run / pass)
  * success rate split by the 3rd-down AND 4th-down playcall (run/pass -> run/pass)

Usage:
    python3 third_and_short.py --year 2024
    python3 third_and_short.py --year 2024 --side defense --min-att 10
    python3 third_and_short.py --year 2024 --refresh --dump-series
"""

import argparse
from pathlib import Path

import pandas as pd

from tas_fetch import fbs_teams, season_plays
from tas_logic import SHORT_YARDS, extract_series

OUTPUT_DIR = Path(__file__).resolve().parent / "output"

# (column prefix, human label, row filter) for every ranked category.
CATEGORIES = [
    ("overall", "Overall 3rd-and-short", lambda df: df),
    ("rush", "3rd-down RUN", lambda df: df[df.third_call == "rush"]),
    ("pass", "3rd-down PASS", lambda df: df[df.third_call == "pass"]),
    ("rush_rush", "3rd RUN -> 4th RUN", lambda df: df[(df.third_call == "rush") & (df.fourth_call == "rush")]),
    ("rush_pass", "3rd RUN -> 4th PASS", lambda df: df[(df.third_call == "rush") & (df.fourth_call == "pass")]),
    ("pass_rush", "3rd PASS -> 4th RUN", lambda df: df[(df.third_call == "pass") & (df.fourth_call == "rush")]),
    ("pass_pass", "3rd PASS -> 4th PASS", lambda df: df[(df.third_call == "pass") & (df.fourth_call == "pass")]),
    ("rush_go", "3rd RUN -> went for it", lambda df: df[(df.third_call == "rush") & df.went_for_it]),
    ("pass_go", "3rd PASS -> went for it", lambda df: df[(df.third_call == "pass") & df.went_for_it]),
    ("go", "Any 3rd -> went for it on 4th", lambda df: df[df.went_for_it]),
]


def parse_arguments():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--year", type=int, required=True, help="Season to analyze")
    parser.add_argument("--side", choices=["offense", "defense"], default="offense",
                        help="Rank teams by their own 3rd-and-short offense, or by what "
                             "their defense allowed (default: offense)")
    parser.add_argument("--short-yards", type=int, default=SHORT_YARDS,
                        help=f"Max distance-to-go that counts as 'short' (default: {SHORT_YARDS})")
    parser.add_argument("--min-att", type=int, default=5,
                        help="Minimum attempts in a category before a team is ranked (default: 5)")
    parser.add_argument("--refresh", action="store_true", help="Ignore the play cache and re-pull from CFBD")
    parser.add_argument("--no-postseason", action="store_true", help="Regular season only")
    parser.add_argument("--dump-series", action="store_true", help="Also write the resolved play-by-play series")
    parser.add_argument("--top", type=int, default=15, help="Rows to print per category (default: 15)")
    return parser.parse_args()


def rate_table(series_df: pd.DataFrame, team_col: str, prefix: str, subset_fn,
               min_att: int, best_is_low: bool) -> pd.DataFrame:
    """Attempts / successes / rate / national rank for one category.

    `best_is_low` flips the ranking for the defensive side, where allowing a low
    3rd-and-short success rate is what earns rank 1.
    """
    subset = subset_fn(series_df)
    grouped = subset.groupby(team_col)["success"].agg(att="size", succ="sum")
    grouped["pct"] = (grouped["succ"] / grouped["att"] * 100).round(2)

    # Only teams clearing the attempt floor are ranked, but every team keeps its rate.
    eligible = grouped["pct"].where(grouped["att"] >= min_att)
    grouped["rank"] = eligible.rank(ascending=best_is_low, method="min").astype("Int64")

    return grouped.rename(columns={c: f"{prefix}_{c}" for c in grouped.columns})


def build_summary(series_df: pd.DataFrame, team_col: str, teams: dict, min_att: int,
                  best_is_low: bool) -> pd.DataFrame:
    summary = pd.DataFrame(index=pd.Index(sorted(teams), name="team"))
    summary["conference"] = summary.index.map(teams)

    for prefix, _label, subset_fn in CATEGORIES:
        summary = summary.join(
            rate_table(series_df, team_col, prefix, subset_fn, min_att, best_is_low)
        )

    # Behavioral context: how often a failed 3rd-and-short was followed by a 4th-down try,
    # and how often the 3rd-down snap itself moved the chains.
    failed_third = series_df[series_df.fourth_call != "none"]
    go_rate = failed_third.groupby(team_col)["went_for_it"].agg(["size", "sum"])
    summary["fourth_down_tries"] = go_rate["sum"]
    summary["fourth_down_go_rate"] = (go_rate["sum"] / go_rate["size"] * 100).round(2)

    converted_on_third = series_df.assign(
        on_third=series_df["success"] & (series_df["fourth_call"] == "none")
    ).groupby(team_col)["on_third"].mean()
    summary["converted_on_third_pct"] = (converted_on_third * 100).round(2)

    count_cols = [c for c in summary.columns if c.endswith(("_att", "_succ", "_tries"))]
    summary[count_cols] = summary[count_cols].fillna(0).astype(int)

    return summary.sort_values("overall_pct", ascending=best_is_low)


def print_category(summary: pd.DataFrame, prefix: str, label: str, top: int, min_att: int):
    cols = [f"{prefix}_rank", "conference", f"{prefix}_succ", f"{prefix}_att", f"{prefix}_pct"]
    table = summary[summary[f"{prefix}_rank"].notna()].sort_values(f"{prefix}_rank")[cols]

    print(f"\n{'=' * 78}\n{label}  (min {min_att} attempts; {len(table)} ranked teams)\n{'=' * 78}")
    if table.empty:
        print("  no team met the attempt minimum")
        return
    header = table.rename(columns={
        f"{prefix}_rank": "Rk", "conference": "Conf",
        f"{prefix}_succ": "Succ", f"{prefix}_att": "Att", f"{prefix}_pct": "Pct",
    })
    print(header.head(top).to_string())
    if len(table) > top:
        print("  ...")
        print(header.tail(min(5, len(table) - top)).to_string(header=False))


def main():
    args = parse_arguments()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Pulling {args.year} FBS play-by-play from CFBD...")
    plays = season_plays(
        args.year,
        use_cache=not args.refresh,
        include_postseason=not args.no_postseason,
    )
    print(f"  total plays: {len(plays):,}")

    teams = fbs_teams(args.year, use_cache=not args.refresh)
    series = extract_series(plays, short_yards=args.short_yards)
    series_df = pd.DataFrame(series)

    # Games vs. FCS opponents still show up; rank only the FBS side of the ball.
    team_col = "offense" if args.side == "offense" else "defense"
    series_df = series_df[series_df[team_col].isin(teams)]

    print(f"  3rd-and-{args.short_yards}-or-less series resolved: {len(series_df):,}")
    print(f"  overall FBS success rate: {series_df['success'].mean() * 100:.2f}%")

    best_is_low = args.side == "defense"
    summary = build_summary(series_df, team_col, teams, args.min_att, best_is_low)

    if best_is_low:
        print("  (defense view: rank 1 = lowest success rate allowed)")

    for prefix, label, _fn in CATEGORIES:
        print_category(summary, prefix, label, args.top, args.min_att)

    stem = f"third_and_short_{args.year}_{args.side}"
    summary_path = OUTPUT_DIR / f"{stem}_summary.csv"
    summary.to_csv(summary_path)
    print(f"\nWrote {summary_path}")

    if args.dump_series:
        series_path = OUTPUT_DIR / f"{stem}_series.csv"
        series_df.to_csv(series_path, index=False)
        print(f"Wrote {series_path}")


if __name__ == "__main__":
    main()
