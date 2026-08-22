#!/usr/bin/env python3
"""Pool resolved 3rd-and-short series across seasons and rank teams on the combined sample.

Single-season data can't support the 3rd-call x 4th-call splits: a team only reaches a
3rd->4th sequence when it fails on 3rd down and then elects to go for it, which is a
handful of series per year. Pooling several seasons makes those splits rankable.

Run third_and_short.py --dump-series for each season first, then:

    python3 pool_seasons.py --years 2021 2022 2023 2024 2025
"""

import argparse
import re
from pathlib import Path

import pandas as pd

from third_and_short import CATEGORIES, OUTPUT_DIR, rate_table
from tas_fetch import fbs_teams


def parse_arguments():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--years", type=int, nargs="+", required=True, help="Seasons to pool")
    parser.add_argument("--side", choices=["offense", "defense"], default="offense")
    parser.add_argument("--min-att", type=int, default=5,
                        help="Minimum pooled attempts before a team is ranked (default: 5)")
    parser.add_argument("--top", type=int, default=15)
    return parser.parse_args()


def load_series(years: list, side: str) -> pd.DataFrame:
    frames = []
    for year in years:
        path = OUTPUT_DIR / f"third_and_short_{year}_{side}_series.csv"
        if not path.exists():
            raise FileNotFoundError(
                f"{path} not found. Run: python3 third_and_short.py --year {year} "
                f"--side {side} --dump-series"
            )
        frame = pd.read_csv(path)
        frame["year"] = year
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def season_trend(series_df: pd.DataFrame) -> pd.DataFrame:
    """FBS-wide rates per season — the context every pooled number sits inside."""
    trend = series_df.groupby("year").agg(series=("success", "size"), overall=("success", "mean"))
    trend["run"] = series_df[series_df.third_call == "rush"].groupby("year").success.mean()
    trend["pass"] = series_df[series_df.third_call == "pass"].groupby("year").success.mean()
    trend["run_share"] = series_df.groupby("year").third_call.apply(lambda c: (c == "rush").mean())
    # Go-rate is only meaningful over series that actually reached a 4th down.
    trend["go_rate"] = series_df[series_df.fourth_call != "none"].groupby("year").went_for_it.mean()

    for col in ("overall", "run", "pass", "run_share", "go_rate"):
        trend[col] = (trend[col] * 100).round(2)
    return trend


def main():
    args = parse_arguments()
    series_df = load_series(args.years, args.side)
    team_col = "offense" if args.side == "offense" else "defense"
    best_is_low = args.side == "defense"

    # Team list is the union across seasons, so realignment and new FBS members are kept.
    teams = {}
    for year in args.years:
        teams.update(fbs_teams(year))
    series_df = series_df[series_df[team_col].isin(teams)]

    span = f"{min(args.years)}-{max(args.years)}"
    print(f"Pooled {args.side} series {span}: {len(series_df):,}")
    print(f"Pooled success rate: {series_df['success'].mean() * 100:.2f}%\n")

    trend = season_trend(series_df)
    print(trend.to_string())

    summary = pd.DataFrame(index=pd.Index(sorted(teams), name="team"))
    summary["conference"] = summary.index.map(teams)
    summary["seasons"] = series_df.groupby(team_col).year.nunique()

    for prefix, _label, subset_fn in CATEGORIES:
        summary = summary.join(rate_table(series_df, team_col, prefix, subset_fn, args.min_att, best_is_low))

    count_cols = [c for c in summary.columns if c.endswith(("_att", "_succ"))]
    summary[count_cols] = summary[count_cols].fillna(0).astype(int)
    summary = summary.sort_values("overall_pct", ascending=best_is_low)

    print(f"\nTeams rankable per category (min {args.min_att} pooled attempts):")
    for prefix, label, _fn in CATEGORIES:
        print(f"  {label:<32} {summary[f'{prefix}_rank'].notna().sum():>3}")

    stem = f"third_and_short_{span}_{args.side}_pooled"
    summary.to_csv(OUTPUT_DIR / f"{stem}.csv")
    trend.to_csv(OUTPUT_DIR / f"third_and_short_{span}_{args.side}_trend.csv")
    print(f"\nWrote {OUTPUT_DIR / f'{stem}.csv'}")
    print(f"Wrote {OUTPUT_DIR / f'third_and_short_{span}_{args.side}_trend.csv'}")

    top = summary[summary.overall_rank.notna()].sort_values("overall_rank").head(args.top)
    print(f"\nTop {args.top} overall, {span} pooled:")
    print(top[["conference", "overall_succ", "overall_att", "overall_pct"]].to_string())


if __name__ == "__main__":
    main()
