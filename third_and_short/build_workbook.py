#!/usr/bin/env python3
"""Write team-level 3rd-and-short results to an Excel workbook, one sheet per season.

Attempts and successes are written as values; every rate and rank is a live formula, so
changing a sheet's minimum-attempts cell re-ranks that season on the spot.

    python3 build_workbook.py --years 2021 2022 2023 2024 2025
"""

import argparse
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from third_and_short import OUTPUT_DIR

PROJECT_DIR = Path(__file__).resolve().parent

FONT = "Arial"

# (column-prefix, group label) in sheet order. Each contributes Att / Succ / Rate / Rank.
GROUPS = [
    ("overall", "Overall 3rd-and-short"),
    ("rush", "3rd-down RUN"),
    ("pass", "3rd-down PASS"),
    ("rush_rush", "3rd RUN → 4th RUN"),
    ("rush_pass", "3rd RUN → 4th PASS"),
    ("pass_rush", "3rd PASS → 4th RUN"),
    ("pass_pass", "3rd PASS → 4th PASS"),
    ("rush_go", "3rd RUN → went for it"),
    ("pass_go", "3rd PASS → went for it"),
    ("go", "Any 3rd → went for it"),
]

INK = "1F2A24"
ACCENT_FILL = "1F2A24"
GROUP_FILL_A = "E8EBE5"
GROUP_FILL_B = "F4F6F2"
INPUT_FILL = "FFF2C4"
THIN = Side(style="thin", color="C9CFC8")


def parse_arguments():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--years", type=int, nargs="+", required=True)
    parser.add_argument("--side", choices=["offense", "defense"], default="offense")
    parser.add_argument("--min-att", type=int, default=5, help="Default attempt floor written into each sheet")
    parser.add_argument("--oldest-first", action="store_true",
                        help="Order sheets oldest season first (default is newest first)")
    parser.add_argument("--out", default=None)
    return parser.parse_args()


def season_frame(year: int, side: str) -> pd.DataFrame:
    """Summary counts for one season, plus the two denominators the sheet needs."""
    summary = pd.read_csv(OUTPUT_DIR / f"third_and_short_{year}_{side}_summary.csv")
    series = pd.read_csv(OUTPUT_DIR / f"third_and_short_{year}_{side}_series.csv")
    team_col = "offense" if side == "offense" else "defense"

    # Denominators for the two context rates, so those can be formulas too.
    reached = series[series.fourth_call != "none"].groupby(team_col).size()
    converted = series.assign(on_third=series.success & (series.fourth_call == "none")) \
                      .groupby(team_col).on_third.sum()

    summary["reached_fourth"] = summary["team"].map(reached).fillna(0).astype(int)
    summary["converted_on_third"] = summary["team"].map(converted).fillna(0).astype(int)
    return summary.sort_values("team").reset_index(drop=True)


def write_sheet(wb: Workbook, year: int, frame: pd.DataFrame, side: str, min_att: int):
    ws = wb.create_sheet(str(year))
    n = len(frame)
    first, last = 6, 5 + n  # data rows

    ws["A1"] = f"{year} 3rd-and-Short by Team — {side.title()}"
    ws["A1"].font = Font(name=FONT, size=14, bold=True, color=INK)
    ws["A2"] = "Minimum attempts to be ranked:"
    ws["A2"].font = Font(name=FONT, size=10, bold=True)
    ws["B2"] = min_att
    ws["B2"].font = Font(name=FONT, size=10, bold=True, color="0000FF")
    ws["B2"].fill = PatternFill("solid", fgColor=INPUT_FILL)
    ws["B2"].alignment = Alignment(horizontal="center")
    ws["C2"] = ("← editable. Rates and ranks are formulas; change this cell and every "
                "rank on this sheet recalculates. Must be 1 or higher.")
    ws["C2"].font = Font(name=FONT, size=9, italic=True, color="5A6862")
    ws["A3"] = ("Success = first down or TD on the 3rd- or 4th-down play. Failure = punt, field goal, "
                "turnover, or turnover on downs.  Source: CollegeFootballData.com play-by-play.")
    ws["A3"].font = Font(name=FONT, size=9, italic=True, color="5A6862")

    # ---- header rows: group band (row 4) over per-column labels (row 5) ----
    ws["A5"], ws["B5"] = "Team", "Conference"
    col = 3
    for idx, (prefix, label) in enumerate(GROUPS):
        left, right = col, col + 3
        ws.cell(row=4, column=left, value=label)
        ws.merge_cells(start_row=4, start_column=left, end_row=4, end_column=right)
        band = ws.cell(row=4, column=left)
        band.font = Font(name=FONT, size=9, bold=True, color=INK)
        band.alignment = Alignment(horizontal="center")
        band.fill = PatternFill("solid", fgColor=GROUP_FILL_A if idx % 2 == 0 else GROUP_FILL_B)
        for offset, head in enumerate(("Att", "Succ", "Rate", "Rank")):
            ws.cell(row=5, column=left + offset, value=head)
        col = right + 1

    ws.cell(row=4, column=col, value="Context")
    ws.merge_cells(start_row=4, start_column=col, end_row=4, end_column=col + 4)
    band = ws.cell(row=4, column=col)
    band.font = Font(name=FONT, size=9, bold=True, color=INK)
    band.alignment = Alignment(horizontal="center")
    band.fill = PatternFill("solid", fgColor=GROUP_FILL_A)
    for offset, head in enumerate(("Reached 4th", "Went for it", "Go rate",
                                   "Conv. on 3rd", "Conv. on 3rd %")):
        ws.cell(row=5, column=col + offset, value=head)
    ctx = col
    last_col = col + 4

    for c in range(1, last_col + 1):
        cell = ws.cell(row=5, column=c)
        cell.font = Font(name=FONT, size=9, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=ACCENT_FILL)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(bottom=THIN)

    # ---- data ----
    for i, row in frame.iterrows():
        r = first + i
        ws.cell(row=r, column=1, value=row["team"])
        ws.cell(row=r, column=2, value=row["conference"])
        c = 3
        for prefix, _label in GROUPS:
            att_l, pct_l = get_column_letter(c), get_column_letter(c + 2)
            ws.cell(row=r, column=c, value=int(row[f"{prefix}_att"]))
            ws.cell(row=r, column=c + 1, value=int(row[f"{prefix}_succ"]))
            # Rate stored as a fraction so the percent format renders correctly.
            ws.cell(row=r, column=c + 2, value=f"=IFERROR({get_column_letter(c+1)}{r}/{att_l}{r},\"\")")
            # Min-method rank over teams clearing the floor. Teams below it stay blank;
            # their blank Rate can't skew the count because the attempt test zeroes them.
            ws.cell(row=r, column=c + 3, value=(
                f"=IF({att_l}{r}<MAX($B$2,1),\"\","
                f"SUMPRODUCT((${att_l}${first}:${att_l}${last}>=MAX($B$2,1))"
                f"*(${pct_l}${first}:${pct_l}${last}>{pct_l}{r}))+1)"
            ))
            c += 4
        ws.cell(row=r, column=ctx, value=int(row["reached_fourth"]))
        ws.cell(row=r, column=ctx + 1, value=int(row["fourth_down_tries"]))
        ws.cell(row=r, column=ctx + 2, value=(
            f"=IFERROR({get_column_letter(ctx+1)}{r}/{get_column_letter(ctx)}{r},\"\")"))
        ws.cell(row=r, column=ctx + 3, value=int(row["converted_on_third"]))
        ws.cell(row=r, column=ctx + 4, value=(
            f"=IFERROR({get_column_letter(ctx+3)}{r}/C{r},\"\")"))

    # ---- formatting ----
    for r in range(first, last + 1):
        ws.cell(row=r, column=1).font = Font(name=FONT, size=10, bold=True, color=INK)
        ws.cell(row=r, column=2).font = Font(name=FONT, size=9, color="5A6862")
        for c in range(3, last_col + 1):
            cell = ws.cell(row=r, column=c)
            cell.font = Font(name=FONT, size=10)
            cell.alignment = Alignment(horizontal="right")
            header = ws.cell(row=5, column=c).value
            if header in ("Rate", "Go rate", "Conv. on 3rd %"):
                cell.number_format = "0.0%"
            else:
                cell.number_format = "0"

    ws.freeze_panes = "C6"
    ws.auto_filter.ref = f"A5:{get_column_letter(last_col)}{last}"
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 19
    for c in range(3, last_col + 1):
        ws.column_dimensions[get_column_letter(c)].width = 7.5 if ws.cell(row=5, column=c).value in ("Att", "Succ", "Rank") else 8.5
    ws.column_dimensions[get_column_letter(ctx)].width = 11
    ws.column_dimensions[get_column_letter(ctx + 1)].width = 11
    ws.column_dimensions[get_column_letter(ctx + 3)].width = 12
    ws.column_dimensions[get_column_letter(ctx + 4)].width = 13
    ws.row_dimensions[5].height = 28


def main():
    args = parse_arguments()
    wb = Workbook()
    wb.remove(wb.active)

    # Newest season first, so the current year is the tab you land on.
    ordered = sorted(args.years, reverse=not args.oldest_first)

    for year in ordered:
        frame = season_frame(year, args.side)
        write_sheet(wb, year, frame, args.side, args.min_att)
        print(f"  {year}: {len(frame)} teams")

    # Default lives in the project root, beside the scripts, not in output/.
    out = Path(args.out) if args.out else PROJECT_DIR / (
        f"third_and_short_{min(args.years)}{max(args.years)}_{args.side}_by_team.xlsx")
    wb.save(out)
    print(f"\nWrote {out}")


if __name__ == "__main__":
    main()
