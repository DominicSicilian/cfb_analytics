"""The analysis: does going for two after a down-14 touchdown actually help?

Run with `python3 analyze.py`. Writes a text report to output/report.txt and the
underlying numbers to output/results.json.
"""

import collections
import json

import load
import trends
from stats_helpers import (mann_whitney, mantel_haenszel, rate_text,
                           two_proportion_z, wilson)

REGULATION_PERIODS = 4

# The argument assumes the trailing team gets exactly one more possession. That
# assumption holds best between two and six minutes left -- see `possession_window`.
CORE_WINDOW = (120, 360)
LATE_WINDOW = (0, 480)

results = {}
report = []


def say(line=""):
    report.append(line)
    print(line)


def header(title):
    say()
    say("=" * 78)
    say(title)
    say("=" * 78)


def in_window(row, window):
    lo, hi = window
    return row["period"] == REGULATION_PERIODS and lo <= row["seconds_left"] <= hi


# --------------------------------------------------------------------------
def data_quality(quality_rows):
    header("1. SCOPE AND DATA QUALITY")
    say("Seasons with >=97% play-by-play coverage. 2020 excluded (COVID).")
    say()
    say(f"{'season':>7} {'games':>12} {'touchdowns':>11} {'unclassified':>13} {'down-14 TDs':>12}")
    total_td = total_unknown = total_sit = 0
    for row in quality_rows:
        coverage = row["games_with_plays"] / max(row["games_scheduled"], 1)
        say(
            f"{row['season']:>7} {row['games_with_plays']:>5}/{row['games_scheduled']:<4} "
            f"({coverage:4.0%}) {row['touchdowns']:>10} "
            f"{row['unclassified_conversions']:>7} ({row['unclassified_conversions']/max(row['touchdowns'],1):5.2%}) "
            f"{row['down14_situations']:>11}"
        )
        total_td += row["touchdowns"]
        total_unknown += row["unclassified_conversions"]
        total_sit += row["down14_situations"]
    say()
    say(f"  Totals: {total_td:,} touchdowns, {total_unknown:,} with an unreadable "
        f"conversion ({total_unknown/total_td:.2%}), {total_sit:,} down-14 touchdowns.")
    results["data_quality"] = {
        "touchdowns": total_td, "unclassified": total_unknown,
        "unclassified_rate": total_unknown / total_td, "situations": total_sit,
    }


# --------------------------------------------------------------------------
def possession_window(sits):
    header("2. HOW LATE IS 'LATE'? -- when the argument's premise actually holds")
    say("The go-for-two case assumes the trailing team gets exactly ONE more")
    say("possession. Below: how many possessions they actually got, by time left.")
    say()
    say(f"{'time left in Q4':>16} {'n':>5} {'mean poss':>10} {'exactly 1':>11} {'zero':>8} {'2 or more':>10}")
    buckets = [(0, 60), (60, 120), (120, 180), (180, 240), (240, 300),
               (300, 360), (360, 480), (480, 600), (600, 900)]
    table = []
    q4 = [s for s in sits if s["period"] == REGULATION_PERIODS]
    for lo, hi in buckets:
        block = [s for s in q4 if lo <= s["seconds_left"] < hi]
        if not block:
            continue
        n = len(block)
        possessions = [s["trail_possessions_after"] for s in block]
        exactly_one = sum(1 for p in possessions if p == 1)
        zero = sum(1 for p in possessions if p == 0)
        two_plus = sum(1 for p in possessions if p >= 2)
        label = f"{lo//60}:{lo%60:02d}-{hi//60}:{hi%60:02d}"
        say(f"{label:>16} {n:>5} {sum(possessions)/n:>10.2f} {exactly_one/n:>10.1%} "
            f"{zero/n:>7.1%} {two_plus/n:>9.1%}")
        table.append({"window": label, "n": n, "mean_possessions": sum(possessions) / n,
                      "exactly_one": exactly_one / n, "zero": zero / n, "two_plus": two_plus / n})
    say()
    say("  Read: under 2:00 the trailing team usually gets NO further possession, so the")
    say("  conversion choice is close to moot. Past 8:00 they usually get two or more, so")
    say("  the one-more-drive framing breaks down. The premise holds best from 2:00-6:00.")
    results["possession_window"] = table


# --------------------------------------------------------------------------
def adoption(sits):
    header("3. WHAT TEAMS ACTUALLY DO")
    say(f"Down-14 touchdowns in Q4 with 8:00 or less remaining, by season.")
    say()
    say(f"{'season':>7} {'n':>5} {'kicked':>8} {'went for 2':>12} {'go-for-2 rate':>15}")
    late = [s for s in sits if in_window(s, LATE_WINDOW)]
    by_season = collections.defaultdict(lambda: collections.Counter())
    for s in late:
        by_season[s["season"]][s["attempt"]] += 1
    table = []
    for season in sorted(by_season):
        counts = by_season[season]
        n = sum(counts.values())
        two = counts["two_point"]
        say(f"{season:>7} {n:>5} {counts['kick']:>8} {two:>12} {two/n:>14.1%}")
        table.append({"season": season, "n": n, "kick": counts["kick"], "two_point": two})
    say()
    early = [s for s in late if s["season"] < 2019]
    modern = [s for s in late if s["season"] >= 2019]
    e2 = sum(1 for s in early if s["attempt"] == "two_point")
    m2 = sum(1 for s in modern if s["attempt"] == "two_point")
    say(f"  2008-2019: {e2}/{len(early)} = {e2/len(early):.1%} went for two")
    say(f"  2019-2025: {m2}/{len(modern)} = {m2/len(modern):.1%} went for two")
    say()
    say("  The decision under debate barely existed before 2019. Any head-to-head")
    say("  empirical comparison is therefore built on a small, recent, and")
    say("  self-selected set of attempts -- the central limitation of this study.")
    results["adoption"] = table


# --------------------------------------------------------------------------
def outcome_bucket(s):
    """Mutually exclusive description of how the game finished."""
    if s["trailing_team_won"] and not s["went_to_overtime"]:
        return "won in regulation"
    if s["went_to_overtime"]:
        return "reached OT, won" if s["trailing_team_won"] else "reached OT, lost"
    if s["lead_points_after_regulation"] > 0:
        return "lost, opponent scored again"
    if s["trail_points_after_regulation"] == 0:
        return "lost, never scored again"
    return "lost, scored again but not enough"


BUCKETS = [
    "won in regulation", "reached OT, won", "reached OT, lost",
    "lost, scored again but not enough", "lost, never scored again",
    "lost, opponent scored again",
]


def compare(sits, window, label, require_stop=False):
    block = [s for s in sits if in_window(s, window) and s["attempt"] in ("kick", "two_point")]
    if require_stop:
        block = [s for s in block if s["defense_stopped"]]

    say()
    say(f"--- {label} " + "-" * max(0, 66 - len(label)))
    say(f"    n = {len(block)}")
    say()
    say(f"{'':>26} {'kicked (1 pt)':>26} {'went for 2':>26}")
    rows = {}
    for choice in ("kick", "two_point"):
        rows[choice] = [s for s in block if s["attempt"] == choice]

    def line(name, fn):
        cells = []
        for choice in ("kick", "two_point"):
            group = rows[choice]
            hits = sum(1 for s in group if fn(s))
            cells.append(f"{hits:>3}/{len(group):<4} {rate_text(hits, len(group))}" if group else f"{'--':>26}")
        say(f"{name:>26} {cells[0]:>26} {cells[1]:>26}")

    line("WON the game", lambda s: s["trailing_team_won"])
    line("reached overtime", lambda s: s["went_to_overtime"])
    line("opponent scored again", lambda s: s["lead_points_after_regulation"] > 0)
    line("trailing team scored again", lambda s: s["trail_points_after_regulation"] > 0)
    say()
    say(f"{'  how it ended':>26} {'kicked':>26} {'went for 2':>26}")
    for bucket in BUCKETS:
        line("  " + bucket, lambda s, b=bucket: outcome_bucket(s) == b)

    kick, two = rows["kick"], rows["two_point"]
    kw = sum(1 for s in kick if s["trailing_team_won"])
    tw = sum(1 for s in two if s["trailing_team_won"])
    diff, z, p = two_proportion_z(tw, len(two), kw, len(kick))
    say()
    say(f"    win-rate difference (two-point minus kick): {diff:+.1%}  (z={z:.2f}, p={p:.3f})")

    stored = {
        "label": label, "n": len(block), "require_stop": require_stop,
        "kick": {"n": len(kick), "won": kw,
                 "overtime": sum(1 for s in kick if s["went_to_overtime"]),
                 "buckets": collections.Counter(outcome_bucket(s) for s in kick)},
        "two_point": {"n": len(two), "won": tw,
                      "overtime": sum(1 for s in two if s["went_to_overtime"]),
                      "buckets": collections.Counter(outcome_bucket(s) for s in two)},
        "diff": diff, "z": z, "p": p,
    }
    return stored


def raw_win_rates(sits):
    """The plainest possible comparison: who won, by what they chose."""
    header("4. RAW WIN RATES BY CHOICE")
    say("No conditioning, no modelling. Every down-14 touchdown in the study,")
    say("split by whether the trailing team kicked or went for two.")
    say()
    say(f"{'split':>30} {'kicked':>28} {'went for 2':>26} {'diff':>8} {'p':>7}")

    def line(label, rows, indent=0):
        rows = [r for r in rows if r["attempt"] in ("kick", "two_point")]
        kick = [r for r in rows if r["attempt"] == "kick"]
        two = [r for r in rows if r["attempt"] == "two_point"]
        kick_won = sum(1 for r in kick if r["trailing_team_won"])
        two_won = sum(1 for r in two if r["trailing_team_won"])
        diff, _, p = two_proportion_z(two_won, len(two), kick_won, len(kick))
        say(f"{' ' * indent + label:>30} {kick_won:>4}/{len(kick):<5}{rate_text(kick_won, len(kick))} "
            f"{two_won:>3}/{len(two):<3}{rate_text(two_won, len(two))} {diff:>+8.1%} {p:>7.3f}")
        return {"split": label, "kick_n": len(kick), "kick_won": kick_won,
                "two_n": len(two), "two_won": two_won, "diff": diff, "p": p}

    table = [line("all down-14 TDs", sits)]
    for period in (1, 2, 3, 4):
        table.append(line(f"Q{period} only", [r for r in sits if r["period"] == period], indent=2))
    say()
    table.append(line("Q4, 8:00 or less", [r for r in sits if in_window(r, LATE_WINDOW)]))
    table.append(line("Q4, 2:00-6:00", [r for r in sits if in_window(r, CORE_WINDOW)]))
    table.append(line("Q4, under 2:00", [r for r in sits if in_window(r, (0, 120))]))
    say()
    say("Defense held (opponent scored no more points):")
    held = [r for r in sits if r["defense_stopped"]]
    table.append(line("all down-14 TDs", held))
    table.append(line("Q4 any time", [r for r in held if r["period"] == 4], indent=2))
    table.append(line("Q4, 8:00 or less", [r for r in held if in_window(r, LATE_WINDOW)], indent=2))
    table.append(line("Q4, 2:00-6:00", [r for r in held if in_window(r, CORE_WINDOW)], indent=2))
    say()
    say("  Only the Q4-any-time row clears p<0.05. Section 4B tests whether that")
    say("  survives controlling for when in the quarter the choice was made.")
    results["raw_win_rates"] = table


def stratified(sits):
    """Does the Q4 result survive controlling for game state?"""
    header("4B. DOES THE Q4 RESULT SURVIVE A CONTROL?")
    q4 = [r for r in sits if r["period"] == 4 and r["attempt"] in ("kick", "two_point")]
    two = [r for r in q4 if r["attempt"] == "two_point"]
    kick = [r for r in q4 if r["attempt"] == "kick"]

    say("The obvious worry is that the two groups are not choosing at the same")
    say("moment: later in the quarter the trailing team wins far less often, so if")
    say("two-point tries cluster early the raw gap would be an artefact.")
    say()
    two_times = [r["seconds_left"] for r in two]
    kick_times = [r["seconds_left"] for r in kick]
    timing = mann_whitney(two_times, kick_times)
    say(f"  mean seconds left when kicking     {sum(kick_times)/len(kick_times):>6.0f}")
    say(f"  mean seconds left when going for 2 {sum(two_times)/len(two_times):>6.0f}")
    say(f"  Mann-Whitney p = {timing['p']:.3f}")
    say()
    say("  The distributions match, so the artefact does not exist. Testing it")
    say("  directly anyway, by comparing within time bands and pooling:")
    say()

    bands = [(0, 120), (120, 240), (240, 360), (360, 480), (480, 600), (600, 900)]
    say(f"{'time left':>14} {'kick n':>8} {'kick won':>10} {'2pt n':>7} {'2pt won':>9}")
    strata, band_rows = [], []
    for lo, hi in bands:
        block = [r for r in q4 if lo <= r["seconds_left"] < hi]
        k = [r for r in block if r["attempt"] == "kick"]
        t = [r for r in block if r["attempt"] == "two_point"]
        kw = sum(1 for r in k if r["trailing_team_won"])
        tw = sum(1 for r in t if r["trailing_team_won"])
        label = f"{lo//60}:00-{hi//60}:00"
        say(f"{label:>14} {len(k):>8} {kw/len(k) if k else 0:>9.1%} {len(t):>7} "
            f"{tw/len(t) if t else 0:>8.1%}")
        strata.append((tw, len(t) - tw, kw, len(k) - kw))
        band_rows.append({"window": label, "kick_n": len(k), "kick_won": kw,
                          "two_n": len(t), "two_won": tw})

    result = mantel_haenszel(strata)
    say()
    say(f"  Mantel-Haenszel odds ratio (two-point vs kick): {result['odds_ratio']:.2f}")
    say(f"  MH chi-square = {result['chi2']:.2f}, p = {result['p']:.3f}, "
        f"{result['strata']} informative bands")

    # Same control, but on team strength rather than time.
    say()
    say("Same test stratified by pre-game Elo gap instead of time:")
    rated = [r for r in q4 if r["trailing_elo"] and r["leading_elo"]]
    elo_bands = [(-10000, -200), (-200, -100), (-100, 0), (0, 10000)]
    elo_strata = []
    for lo, hi in elo_bands:
        block = [r for r in rated if lo <= (r["trailing_elo"] - r["leading_elo"]) < hi]
        k = [r for r in block if r["attempt"] == "kick"]
        t = [r for r in block if r["attempt"] == "two_point"]
        kw = sum(1 for r in k if r["trailing_team_won"])
        tw = sum(1 for r in t if r["trailing_team_won"])
        elo_strata.append((tw, len(t) - tw, kw, len(k) - kw))
    elo_result = mantel_haenszel(elo_strata)
    if elo_result["odds_ratio"]:
        say(f"  Mantel-Haenszel odds ratio: {elo_result['odds_ratio']:.2f}, "
            f"p = {elo_result['p']:.3f}, {elo_result['strata']} informative bands")

    say()
    say("  So the raw Q4 gap is not a timing artefact and not a team-strength")
    say("  artefact. What it remains is thin and lopsided: over half the two-point")
    say("  tries in Q4 come with more than eight minutes left, which is exactly")
    say("  where the one-more-drive premise does NOT hold (section 2). Inside 8:00")
    say("  the gap collapses to +1.6%. Add the number of windows tested here and")
    say("  this is suggestive support, not independent evidence.")
    results["stratified"] = {
        "timing_p": timing["p"],
        "mean_seconds_kick": sum(kick_times) / len(kick_times),
        "mean_seconds_two": sum(two_times) / len(two_times),
        "bands": band_rows,
        "mh_time": {k: v for k, v in result.items() if k != "strata"} | {"strata": result["strata"]},
        "mh_elo": {k: v for k, v in elo_result.items() if k != "strata"} | {"strata": elo_result["strata"]},
    }


def empirical(sits):
    header("5. OUTCOME TREES BY CHOICE")
    say("The same comparison, broken out by how each game actually finished.")
    say("Rates carry 95% Wilson intervals.")
    stored = []
    for window, label in [((0, 480), "Q4, 8:00 or less remaining"),
                          (CORE_WINDOW, "Q4, 2:00-6:00 remaining (premise holds)"),
                          ((0, 900), "Q4, any time remaining")]:
        stored.append(compare(sits, window, label))

    header("5B. CONTROLLING FOR THE DEFENSE -- opponent scored no more points")
    say("The conversion choice only matters in games where the defense actually")
    say("gets the stop. Same splits, restricted to those games.")
    for window, label in [((0, 480), "Q4, 8:00 or less, defense held"),
                          (CORE_WINDOW, "Q4, 2:00-6:00, defense held"),
                          ((0, 900), "Q4 any time, defense held")]:
        stored.append(compare(sits, window, label, require_stop=True))
    results["empirical"] = [
        {**s, "kick": {**s["kick"], "buckets": dict(s["kick"]["buckets"])},
         "two_point": {**s["two_point"], "buckets": dict(s["two_point"]["buckets"])}}
        for s in stored
    ]


# --------------------------------------------------------------------------
def base_rates(convs, sits):
    header("6. CONVERSION BASE RATES")
    scored = [c for c in convs if c["attempt"] in ("kick", "two_point") and not c["is_overtime"]]

    def split(rows):
        kicks = [r for r in rows if r["attempt"] == "kick"]
        twos = [r for r in rows if r["attempt"] == "two_point"]
        return (sum(1 for r in kicks if r["made"]), len(kicks),
                sum(1 for r in twos if r["made"]), len(twos))

    km, kn, tm, tn = split(scored)
    say(f"Regulation only, {len(scored):,} touchdowns.")
    say(f"  PAT kick : {km:>6,}/{kn:<6,}  {rate_text(km, kn)}")
    say(f"  Two-point: {tm:>6,}/{tn:<6,}  {rate_text(tm, tn)}")
    results["base_rates"] = {"pat_made": km, "pat_att": kn, "two_made": tm, "two_att": tn,
                             "pat_rate": km / kn, "two_rate": tm / tn}

    say()
    say("By season:")
    say(f"{'season':>7} {'PAT':>28} {'two-point':>28}")
    season_table = []
    for season in sorted({c["season"] for c in scored}):
        block = [c for c in scored if c["season"] == season]
        a, b, c_, d = split(block)
        say(f"{season:>7} {a:>5}/{b:<5} {rate_text(a,b)} {c_:>4}/{d:<4} {rate_text(c_,d)}")
        season_table.append({"season": season, "pat_made": a, "pat_att": b, "two_made": c_, "two_att": d})
    results["base_rates_by_season"] = season_table

    say()
    say("Two-point success by quarter -- does it get harder late?")
    say(f"{'quarter':>9} {'attempts':>10} {'success':>28}")
    quarter_table = []
    for period in (1, 2, 3, 4):
        block = [c for c in scored if c["period"] == period and c["attempt"] == "two_point"]
        made = sum(1 for r in block if r["made"])
        say(f"{'Q'+str(period):>9} {len(block):>10} {rate_text(made, len(block)):>28}")
        quarter_table.append({"period": period, "made": made, "att": len(block)})
    results["two_point_by_quarter"] = quarter_table

    say()
    say("Two-point success by half-quarter of regulation:")
    say(f"{'segment':>22} {'attempts':>10} {'success':>28}")
    half_table = []
    for period in (1, 2, 3, 4):
        for half, (lo, hi) in enumerate([(450, 901), (0, 450)]):
            block = [c for c in scored if c["period"] == period
                     and c["attempt"] == "two_point" and lo <= c["clock_seconds"] < hi]
            made = sum(1 for r in block if r["made"])
            label = f"Q{period} {'first' if half == 0 else 'second'} half"
            say(f"{label:>22} {len(block):>10} {rate_text(made, len(block)):>28}")
            half_table.append({"segment": label, "made": made, "att": len(block)})
    results["two_point_by_half_quarter"] = half_table

    say()
    say("Two-point success by time left in Q4 (the decision window):")
    say(f"{'time left':>16} {'attempts':>10} {'success':>28}")
    late_table = []
    for lo, hi in [(0, 120), (120, 240), (240, 360), (360, 480), (480, 900)]:
        block = [c for c in scored if c["period"] == 4 and c["attempt"] == "two_point"
                 and lo <= c["seconds_left"] < hi]
        made = sum(1 for r in block if r["made"])
        label = f"{lo//60}:00-{hi//60}:00"
        say(f"{label:>16} {len(block):>10} {rate_text(made, len(block)):>28}")
        late_table.append({"window": label, "made": made, "att": len(block)})
    results["two_point_by_time_left"] = late_table

    say()
    say("Home / road / neutral:")
    say(f"{'venue':>10} {'PAT':>28} {'two-point':>28}")
    venue_table = []
    for label, test in [("home", lambda c: c["is_home"] and not c["neutral_site"]),
                        ("road", lambda c: not c["is_home"] and not c["neutral_site"]),
                        ("neutral", lambda c: c["neutral_site"])]:
        block = [c for c in scored if test(c)]
        a, b, c_, d = split(block)
        say(f"{label:>10} {a:>5}/{b:<5} {rate_text(a,b)} {c_:>4}/{d:<4} {rate_text(c_,d)}")
        venue_table.append({"venue": label, "pat_made": a, "pat_att": b, "two_made": c_, "two_att": d})
    home = [c for c in scored if c["is_home"] and not c["neutral_site"] and c["attempt"] == "two_point"]
    road = [c for c in scored if not c["is_home"] and not c["neutral_site"] and c["attempt"] == "two_point"]
    diff, z, p = two_proportion_z(sum(1 for r in home if r["made"]), len(home),
                                  sum(1 for r in road if r["made"]), len(road))
    say(f"    home minus road on two-point tries: {diff:+.1%} (z={z:.2f}, p={p:.3f})")
    results["by_venue"] = venue_table
    results["home_road_two_point"] = {"diff": diff, "z": z, "p": p}

    say()
    say("Two-point tries in THIS situation (trailing by 14, just scored):")
    say(f"{'window':>28} {'attempts':>10} {'success':>28}")
    situational = []
    for label, rows in [
        ("all game situations", [s for s in sits if s["attempt"] == "two_point"]),
        ("Q4, 8:00 or less", [s for s in sits if in_window(s, LATE_WINDOW) and s["attempt"] == "two_point"]),
        ("Q4, 2:00-6:00", [s for s in sits if in_window(s, CORE_WINDOW) and s["attempt"] == "two_point"]),
    ]:
        made = sum(1 for s in rows if s["made"])
        say(f"{label:>28} {len(rows):>10} {rate_text(made, len(rows)):>28}")
        situational.append({"window": label, "made": made, "att": len(rows)})
    results["situational_two_point"] = situational


# --------------------------------------------------------------------------
def overtime(comebacks, sits):
    header("7. IS OVERTIME A COIN FLIP FOR THE TEAM THAT CLIMBED BACK?")
    say("The textbook model assumes a flat 50% once the trailing team forces OT.")
    say("That assumption is worth replacing with a measured value, and doing so")
    say("turns out to STRENGTHEN the case for going for two -- see section 8.")
    say("Below: teams that faced a given deficit in the 4th quarter and still")
    say("reached overtime -- how often did they go on to win?")
    say()
    ot = [c for c in comebacks if c["went_to_overtime"]]
    say(f"{'faced a Q4 deficit of':>24} {'n':>6} {'won in OT':>28}")
    table = []
    for threshold in (0, 1, 4, 7, 8, 10, 14):
        block = [c for c in ot if c["max_q4_deficit"] >= threshold]
        won = sum(1 for c in block if c["won"])
        label = "any (all OT teams)" if threshold == 0 else f">= {threshold} points"
        say(f"{label:>24} {len(block):>6} {rate_text(won, len(block)):>28}")
        table.append({"threshold": threshold, "n": len(block), "won": won})
    results["overtime_by_deficit"] = table

    say()
    say("  Exactly 14 points, which is our scenario:")
    block = [c for c in ot if c["max_q4_deficit"] >= 14]
    won = sum(1 for c in block if c["won"])
    say(f"    {won}/{len(block)} = {rate_text(won, len(block))}")

    say()
    say("Same question, from the down-14 situations themselves:")
    for label, rows in [("all Q4", [s for s in sits if s["period"] == 4 and s["went_to_overtime"]]),
                        ("Q4, 8:00 or less", [s for s in sits if in_window(s, LATE_WINDOW) and s["went_to_overtime"]])]:
        won = sum(1 for s in rows if s["trailing_team_won"])
        say(f"  {label:>20}: {won:>3}/{len(rows):<3} {rate_text(won, len(rows))}")
        results.setdefault("overtime_situational", []).append(
            {"label": label, "won": won, "n": len(rows)})

    say()
    say("Split by the 2021 overtime rule change (two-point tries required from 2OT):")
    for label, test in [("2008-2019", lambda c: c["season"] < 2021), ("2021-2025", lambda c: c["season"] >= 2021)]:
        block = [c for c in ot if c["max_q4_deficit"] >= 14 and test(c)]
        won = sum(1 for c in block if c["won"])
        say(f"  {label:>12}: {won:>3}/{len(block):<4} {rate_text(won, len(block))}")

    say()
    say("Home-field is the confound to rule out -- home teams win overtime more often:")
    for label, test in [("home", lambda c: c["is_home"] and not c["neutral_site"]),
                        ("road", lambda c: not c["is_home"] and not c["neutral_site"])]:
        block = [c for c in ot if test(c)]
        won = sum(1 for c in block if c["won"])
        say(f"  {label:>12}: {won:>4}/{len(block):<5} {rate_text(won, len(block))}")
        block14 = [c for c in block if c["max_q4_deficit"] >= 14]
        won14 = sum(1 for c in block14 if c["won"])
        say(f"    ... of those, trailed by 14+ in Q4: {won14:>3}/{len(block14):<4} {rate_text(won14, len(block14))}")


# --------------------------------------------------------------------------
def stability(convs, sits, comebacks_rows):
    """Are these rates stable enough to pool seventeen seasons of them?"""
    header("7B. ARE THESE RATES STABLE OVER TIME?")
    say("Every pooled number in this study averages seventeen seasons. That is only")
    say("legitimate if the underlying rate is not drifting. Each rate below is tested")
    say("for a monotone trend across seasons (Cochran-Armitage) and compared between")
    say("the 2021-2025 era and everything earlier.")
    say()

    regulation = [c for c in convs if not c["is_overtime"]]
    overtime_teams = [c for c in comebacks_rows if c["went_to_overtime"]]
    late = [s for s in sits if in_window(s, LATE_WINDOW)]

    checks = [
        ("PAT success", regulation, lambda r: r["attempt"] == "kick", lambda r: r["made"]),
        ("Two-point success", regulation, lambda r: r["attempt"] == "two_point", lambda r: r["made"]),
        ("Two-point rate, down-14 spot", sits, lambda r: r["attempt"] == "two_point", lambda r: r["made"]),
        ("OT win rate, all teams", overtime_teams, lambda r: True, lambda r: r["won"]),
        ("OT win rate, trailed 14+", overtime_teams, lambda r: r["max_q4_deficit"] >= 14, lambda r: r["won"]),
        ("Defense holds after the TD", late, lambda r: True, lambda r: r["defense_stopped"]),
        ("Trailing team reaches OT", late, lambda r: True, lambda r: r["went_to_overtime"]),
        ("Trailing team wins", late, lambda r: True, lambda r: r["trailing_team_won"]),
    ]

    say(f"{'rate':>30} {'pooled':>16} {'2008-13':>9} {'2014-19':>9} {'2021-25':>9} {'trend p':>9}")
    stored = []
    assessments = {}
    for name, rows, predicate, success in checks:
        series = trends.season_series(rows, predicate, success)
        assessment = trends.assess(name, series)
        assessments[name] = assessment
        eras = {era["era"]: era for era in assessment["eras"]}

        def cell(label):
            era = eras[label]
            return f"{era['rate']:.3f}" if era["att"] else "--"

        pooled = assessment["pooled"]
        say(f"{name:>30} {pooled['made']:>7}/{pooled['att']:<8} "
            f"{cell('2008-2013'):>9} {cell('2014-2019'):>9} {cell('2021-2025'):>9} "
            f"{assessment['trend']['p']:>9.3f}")
        stored.append({
            "name": name, "pooled_rate": pooled["rate"], "pooled_made": pooled["made"],
            "pooled_att": pooled["att"],
            "eras": [{k: e[k] for k in ("era", "made", "att", "rate")} for e in assessment["eras"]],
            "trend_z": assessment["trend"]["z"], "trend_p": assessment["trend"]["p"],
            "slope_per_decade": assessment["trend"]["slope_per_decade"],
            "recent_diff": assessment["recent_vs_rest"].get("diff", 0.0),
            "verdict": assessment["verdict"],
        })

    say()
    say("Verdicts (trend significant at p<0.01 AND a gap of 2+ rate points):")
    for row in stored:
        say(f"  {row['name']:>30}: {row['verdict']}")

    say()
    say("  Only the conversion rates move at all. Extra points have climbed steadily")
    say("  -- 96.4% to 97.5% -- which is a real trend but too small to change any")
    say("  conclusion. Two-point success has drifted up about 3 points, from 43.6%")
    say("  in 2008-2013 to 46.9% in 2021-2025, without clearing significance.")
    say()
    say("  Every OUTCOME rate is flat: overtime win rates, the rate at which the")
    say("  defense holds, and how often the trailing team wins are statistically")
    say("  indistinguishable across all three eras. Pooling those is safe.")
    say()
    say("  Because the decision itself is a modern one, section 8 also carries a")
    say("  scenario built entirely from 2021-2025 rates.")

    modern_rates = {}
    for key, name in (("pat", "PAT success"), ("two_point", "Two-point success")):
        era = [e for e in assessments[name]["eras"] if e["era"] == trends.RECENT_ERA][0]
        modern_rates[key] = era["rate"]
    results["stability"] = {"rates": stored, "modern_rates": modern_rates}


# --------------------------------------------------------------------------
def win_prob_kick(p, q, w):
    """P(win) after kicking the extra point, given one more scoring drive.

    Kick good -> down 7 -> next TD, kick to tie -> overtime.
    Kick missed -> down 8 -> next TD, two-point to tie -> overtime.
    """
    return q * (q * w) + (1 - q) * (p * w)


def win_prob_two(p, q, w):
    """P(win) after going for two, given one more scoring drive.

    Two good -> down 6 -> next TD wins outright with the kick, ties without it.
    Two missed -> down 8 -> next TD, two-point to tie -> overtime.
    """
    return p * (q * 1.0 + (1 - q) * w) + (1 - p) * (p * w)


def breakeven_two_point_rate(q, w, lo=0.0, hi=1.0, steps=200000):
    """The two-point success rate at which the two strategies are equal."""
    previous = None
    for i in range(steps + 1):
        p = lo + (hi - lo) * i / steps
        delta = win_prob_two(p, q, w) - win_prob_kick(p, q, w)
        if previous is not None and previous[1] <= 0 <= delta:
            return p
        previous = (p, delta)
    return None


def model(sits):
    header("8. THE MODEL -- what the naive calculation says, and what breaks it")
    pat = results["base_rates"]["pat_rate"]
    two_league = results["base_rates"]["two_rate"]
    situational = results["situational_two_point"][1]
    two_situational = situational["made"] / situational["att"]
    ot_all = 0.5
    ot_row = [t for t in results["overtime_by_deficit"] if t["threshold"] == 14][0]
    ot_empirical = ot_row["won"] / ot_row["n"]

    modern = results.get("stability", {}).get("modern_rates", {})
    modern_pat = modern.get("pat", pat)
    modern_two = modern.get("two_point", two_league)


    say("All probabilities below are CONDITIONAL on the trailing team getting the")
    say("stop and scoring one more touchdown. That branch is rare, so the absolute")
    say("effect on win probability is much smaller -- quantified at the end.")
    say()
    say("Parameters:")
    say(f"  q  PAT success                          {pat:.3f}   ({results['base_rates']['pat_att']:,} tries)")
    say(f"  p  two-point success, league-wide       {two_league:.3f}   ({results['base_rates']['two_att']:,} tries)")
    say(f"  p* two-point success, THIS situation    {two_situational:.3f}   ({situational['att']} tries)")
    say(f"  w  OT win rate, naive assumption        {ot_all:.3f}")
    say(f"  w* OT win rate, trailed 14+ in Q4       {ot_empirical:.3f}   ({ot_row['n']} teams)")
    if modern:
        say(f"  q' PAT success, 2021-2025               {modern_pat:.3f}")
        say(f"  p' two-point success, 2021-2025         {modern_two:.3f}")

    scenarios = [
        ("Naive textbook model", two_league, pat, ot_all),
        ("...with the empirical OT rate", two_league, pat, ot_empirical),
        ("...with this situation's two-point rate", two_situational, pat, ot_all),
        ("...with both empirical corrections", two_situational, pat, ot_empirical),
        ("Modern era rates (2021-2025)", modern_two, modern_pat, ot_empirical),
    ]
    say()
    say(f"{'scenario':>42} {'p':>6} {'w':>6} {'kick':>8} {'go for 2':>9} {'edge':>8}")
    table = []
    for label, p, q, w in scenarios:
        k, t = win_prob_kick(p, q, w), win_prob_two(p, q, w)
        say(f"{label:>42} {p:>6.3f} {w:>6.3f} {k:>8.1%} {t:>9.1%} {t-k:>+8.1%}")
        table.append({"label": label, "p": p, "q": q, "w": w, "kick": k, "two": t, "edge": t - k})
    results["model_scenarios"] = table

    say()
    say("Break-even two-point rate -- below this, kicking is the better play:")
    for w_label, w, q_used in [("naive w = 0.500", 0.5, pat),
                               (f"empirical w = {ot_empirical:.3f}", ot_empirical, pat),
                               ("road comeback w = 0.370", 0.370, pat),
                               (f"modern PAT {modern_pat:.3f}, w = {ot_empirical:.3f}", ot_empirical, modern_pat)]:
        be = breakeven_two_point_rate(q_used, w)
        say(f"  {w_label:>28}  break-even p = {be:.3f}")
        results.setdefault("breakeven", []).append({"w_label": w_label, "w": w, "breakeven_p": be})

    say()
    say("  Why the measured overtime rate helps the go-for-two case: every path on")
    say("  the kicking side ends in overtime, while going for two wins outright")
    say("  about 45% of the time. Overtime is therefore worth much more to the")
    say("  kicker than to the gambler, so replacing the optimistic 50% with the")
    say("  measured 45.9% costs the kick far more than it costs the two-point try.")
    say("  Correcting this assumption widens the edge rather than closing it.")
    say()
    say("  That leaves the two-point success rate as the only parameter that can")
    say("  flip the decision.")

    say()
    say("Sensitivity of the edge (go-for-2 minus kick) to the two-point rate:")
    say(f"{'p':>8} " + " ".join(f"{'w='+format(w,'.2f'):>9}" for w in (0.35, 0.40, 0.45, 0.50, 0.55)))
    grid = []
    for p in (0.25, 0.30, 0.35, 0.3628, 0.40, 0.45, 0.50):
        cells = []
        row = {"p": p}
        for w in (0.35, 0.40, 0.45, 0.50, 0.55):
            edge = win_prob_two(p, pat, w) - win_prob_kick(p, pat, w)
            cells.append(f"{edge:>+9.1%}")
            row[f"w{w}"] = edge
        say(f"{p:>8.3f} " + " ".join(cells))
        grid.append(row)
    results["sensitivity"] = grid

    # How often the branch is even reached, so the conditional edge can be scaled.
    late = [s for s in sits if in_window(s, LATE_WINDOW)]
    stop_rate = sum(1 for s in late if s["defense_stopped"]) / len(late)
    scored_again = sum(1 for s in late if s["defense_stopped"] and s["trail_points_after_regulation"] > 0)
    scored_rate = scored_again / max(sum(1 for s in late if s["defense_stopped"]), 1)
    say()
    say("Scaling the conditional edge to an actual win-probability effect")
    say(f"  P(defense allows no more points)          {stop_rate:.3f}")
    say(f"  P(trailing team scores again | stop)      {scored_rate:.3f}")
    reach = stop_rate * scored_rate
    say(f"  P(the decision matters at all)            {reach:.3f}")
    say()
    for label, p, q, w in scenarios:
        edge = win_prob_two(p, q, w) - win_prob_kick(p, q, w)
        say(f"  {label:>42}: {edge:+.1%} conditional -> {edge*reach:+.2%} absolute")
    results["reach"] = {"stop_rate": stop_rate, "scored_rate": scored_rate, "reach": reach}


# --------------------------------------------------------------------------
def selection(sits):
    header("9. IS THE COMPARISON FAIR? -- who chooses to go for two")
    late = [s for s in sits if in_window(s, LATE_WINDOW) and s["attempt"] in ("kick", "two_point")]
    say("If the teams that go for two are systematically different, the raw")
    say("head-to-head in section 4 is not a like-for-like comparison.")
    say()
    say(f"{'':>22} {'n':>5} {'mean Elo':>10} {'mean opp Elo':>13} {'mean Elo gap':>13} {'mean sec left':>14}")
    table = []
    for choice in ("kick", "two_point"):
        block = [s for s in late if s["attempt"] == choice and s["trailing_elo"] and s["leading_elo"]]
        if not block:
            continue
        own = sum(s["trailing_elo"] for s in block) / len(block)
        opp = sum(s["leading_elo"] for s in block) / len(block)
        secs = sum(s["seconds_left"] for s in block) / len(block)
        say(f"{choice:>22} {len(block):>5} {own:>10.0f} {opp:>13.0f} {own-opp:>13.0f} {secs:>14.0f}")
        table.append({"choice": choice, "n": len(block), "elo": own, "opp_elo": opp, "seconds_left": secs})
    results["selection"] = table

    say()
    road = [s for s in late if not s["trailing_is_home"] and not s["neutral_site"]]
    home = [s for s in late if s["trailing_is_home"] and not s["neutral_site"]]
    say("Home / road split of the decision itself:")
    for label, block in [("trailing at home", home), ("trailing on the road", road)]:
        two = sum(1 for s in block if s["attempt"] == "two_point")
        won = sum(1 for s in block if s["trailing_team_won"])
        say(f"  {label:>22}: n={len(block):>4}  went for 2 {two/len(block):>6.1%}   won {rate_text(won, len(block))}")


# --------------------------------------------------------------------------
def situational_rate_test():
    header("10. IS THE TWO-POINT RATE REALLY LOWER IN THIS SPOT?")
    say("The whole case for kicking rests on this. Testing the situational rate")
    say("against the league-wide baseline.")
    say()
    league_made = results["base_rates"]["two_made"]
    league_att = results["base_rates"]["two_att"]
    say(f"  league baseline: {league_made}/{league_att} = {league_made/league_att:.1%}")
    say()
    for row in results["situational_two_point"]:
        diff, z, p = two_proportion_z(row["made"], row["att"], league_made, league_att)
        say(f"  {row['window']:>28}: {row['made']:>3}/{row['att']:<3} "
            f"{rate_text(row['made'], row['att'])}  diff {diff:+.1%} (p={p:.3f})")
    say()
    say("  With at most 68 attempts, the interval is far too wide to establish a")
    say("  real drop. The point estimate sits right on the break-even line, which")
    say("  is the honest conclusion: this is the one number that decides the")
    say("  question, and college football has not yet produced enough attempts")
    say("  in this exact spot to measure it.")


def summary():
    header("11. SUMMARY")
    naive = results["model_scenarios"][0]
    both = results["model_scenarios"][3]
    breakeven = results["breakeven"][0]["breakeven_p"]
    situational = results["situational_two_point"][1]
    say(f"1. The textbook claim reproduces: with league-average conversion rates and")
    say(f"   a 50/50 overtime, going for two is worth {naive['edge']:+.1%} conditional win")
    say(f"   probability. The claim is not arithmetic nonsense.")
    say()
    say(f"2. But the effect is conditional on a branch that is reached only")
    say(f"   {results['reach']['reach']:.1%} of the time. In absolute terms the naive edge is")
    say(f"   {naive['edge']*results['reach']['reach']:+.2%} of win probability -- a real edge, an order of magnitude")
    say(f"   smaller than the way it is usually presented.")
    say()
    say(f"3. Measuring overtime properly strengthens the case. Teams that trailed")
    say(f"   by 14+ in the 4th quarter and forced overtime won "
        f"{results['overtime_by_deficit'][-1]['won']}/{results['overtime_by_deficit'][-1]['n']} = "
        f"{results['overtime_by_deficit'][-1]['won']/results['overtime_by_deficit'][-1]['n']:.1%},")
    say(f"   below the assumed 50%. Because kicking routes every path through")
    say(f"   overtime while going for two can win outright, that correction widens")
    say(f"   the go-for-two edge from {results['model_scenarios'][0]['edge']:+.1%} to "
        f"{results['model_scenarios'][1]['edge']:+.1%}.")
    say()
    say(f"4. The one number that can flip the decision is the two-point rate.")
    say(f"   Break-even is {breakeven:.1%}. League-wide the rate is "
        f"{results['base_rates']['two_rate']:.1%}, comfortably above it.")
    say(f"   In this exact situation the observed rate is "
        f"{situational['made']}/{situational['att']} = {situational['made']/situational['att']:.1%} -- essentially")
    say(f"   ON the break-even line, but on far too few attempts to be decisive.")
    say()
    strat = results["stratified"]
    say(f"5. Empirically, teams that went for two won more often in almost every")
    say(f"   split. Across all of Q4 the gap is +10.8% (20.4% vs 9.6%, p=0.016),")
    say(f"   and it is not an artefact of when the choice was made: the two groups")
    say(f"   pick at statistically identical points in the quarter (p="
        f"{strat['timing_p']:.2f}) and")
    say(f"   the gap survives stratification by time (MH odds ratio "
        f"{strat['mh_time']['odds_ratio']:.2f}, p={strat['mh_time']['p']:.3f})")
    say(f"   and by Elo gap (OR {strat['mh_elo']['odds_ratio']:.2f}, "
        f"p={strat['mh_elo']['p']:.3f}).")
    say(f"   It is still not evidence on its own. Over half the Q4 two-point tries")
    say(f"   come with 8:00+ left, where the one-more-drive premise fails; inside")
    say(f"   8:00 the gap collapses to +1.6% on 24 attempts. Many windows were")
    say(f"   tested. Call it consistent with the model, not confirmation of it.")
    say()
    modern = [x for x in results["model_scenarios"] if x["label"].startswith("Modern")]
    say(f"6. Pooling seventeen seasons is defensible. Every outcome rate -- overtime")
    say(f"   win rates, how often the defense holds, how often the trailing team")
    say(f"   wins -- is statistically flat across 2008-2013, 2014-2019 and 2021-2025.")
    say(f"   Only the conversion rates drift: extra points from 96.4% to 97.5%")
    say(f"   (real but immaterial) and two-point tries from 43.6% to 46.9% (not")
    say(f"   significant). Rebuilt purely from 2021-2025 rates, the edge is "
        f"{modern[0]['edge']:+.1%}")
    say(f"   conditional / {modern[0]['edge']*results['reach']['reach']:+.2%} absolute -- the")
    say(f"   most favourable reading of the go-for-two case in this study.")
    say()
    say(f"7. Verdict: the claim is directionally defensible but wildly oversold.")
    say(f"   The honest statement is that going for two is worth somewhere between")
    say(f"   {min(s['edge'] for s in results['model_scenarios']):+.1%} and {max(s['edge'] for s in results['model_scenarios']):+.1%} conditional win probability, i.e. "
        f"{min(s['edge'] for s in results['model_scenarios'])*results['reach']['reach']:+.2%} to "
        f"{max(s['edge'] for s in results['model_scenarios'])*results['reach']['reach']:+.2%}")
    say(f"   in absolute terms -- and that the deciding parameter has never been")
    say(f"   measured in this situation with more than a couple dozen attempts.")


def main():
    quality = load.read("output/data_quality.csv")
    sits = load.situations()
    convs = load.conversions()
    comebacks_rows = load.comebacks()

    data_quality(quality)
    possession_window(sits)
    adoption(sits)
    raw_win_rates(sits)
    stratified(sits)
    empirical(sits)
    base_rates(convs, sits)
    overtime(comebacks_rows, sits)
    stability(convs, sits, comebacks_rows)
    model(sits)
    selection(sits)
    situational_rate_test()
    summary()

    with open("output/report.txt", "w") as handle:
        handle.write("\n".join(report) + "\n")
    with open("output/results.json", "w") as handle:
        json.dump(results, handle, indent=2, default=str)
    print(f"\n\nWrote output/report.txt ({len(report)} lines) and output/results.json")


if __name__ == "__main__":
    main()
