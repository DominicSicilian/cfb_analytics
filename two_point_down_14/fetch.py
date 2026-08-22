"""CFBD fetching with a strict cache-first policy.

Every API response is written to disk under cache/ and every request checks that
cache before touching the network. Nothing in this project bypasses it: the only
function that can issue an HTTP request is `_cached`, and it only does so on a
miss. Cache misses are counted and reported so a run that quietly hits the API is
visible rather than silent.

Set CFBD_OFFLINE=1 to make a cache miss raise instead of fetching -- useful for
re-running the analysis with a guarantee that no request is made.
"""

import json
import os
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR.parent / "third_and_short"))

from tas_fetch import _cfbd_get  # noqa: E402

CACHE_DIR = PROJECT_DIR / "cache"

# Seasons with >=97% play-by-play coverage. 2020 is excluded for COVID.
SEASONS = [y for y in range(2008, 2026) if y != 2020]

MAX_REGULAR_WEEK = 17

# Counters so a run reports exactly how much it took from disk versus the network.
STATS = {"hits": 0, "misses": 0}


def offline():
    return os.getenv("CFBD_OFFLINE", "").strip() not in ("", "0", "false", "False")


class CacheMiss(RuntimeError):
    """Raised when CFBD_OFFLINE is set and a request is not already cached."""


def _cached(path: Path, endpoint: str, params: dict) -> list:
    """Return the cached response, fetching and storing it only on a miss."""
    if path.exists():
        STATS["hits"] += 1
        return json.loads(path.read_text())

    if offline():
        raise CacheMiss(f"CFBD_OFFLINE is set and {path.relative_to(PROJECT_DIR)} is not cached")

    STATS["misses"] += 1
    print(f"  cache miss -> GET {endpoint} {params}", flush=True)
    rows = _cfbd_get(endpoint, params)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Write via a temporary file so an interrupted run cannot leave a truncated
    # cache entry that would later be read as a valid empty response.
    temp_path = path.with_suffix(path.suffix + ".partial")
    temp_path.write_text(json.dumps(rows))
    temp_path.replace(path)
    return rows


def cache_report():
    total = STATS["hits"] + STATS["misses"]
    if not total:
        return "no CFBD requests"
    fetched = f", {STATS['misses']} fetched" if STATS["misses"] else ""
    return f"{STATS['hits']}/{total} served from cache{fetched}"


def week_plays(year: int, week: int, season_type: str) -> list:
    return _cached(
        CACHE_DIR / str(year) / f"plays_{season_type}_{week:02d}.json",
        "/plays",
        {"year": year, "week": week, "seasonType": season_type, "classification": "fbs"},
    )


def season_plays(year: int, verbose: bool = False) -> list:
    """Every FBS play for a season, regular season plus postseason."""
    plays, empty_streak = [], 0
    for week in range(1, MAX_REGULAR_WEEK + 1):
        rows = week_plays(year, week, "regular")
        if verbose:
            print(f"  {year} regular week {week:>2}: {len(rows):>6} plays")
        plays.extend(rows)
        empty_streak = empty_streak + 1 if not rows else 0
        if empty_streak >= 2:
            break

    rows = week_plays(year, 1, "postseason")
    if verbose:
        print(f"  {year} postseason      : {len(rows):>6} plays")
    plays.extend(rows)
    return plays


def season_games(year: int) -> list:
    """Every FBS game for a season. Final scores here are the source of truth for
    win/loss -- play-by-play misses some overtime walk-off scores."""
    games = []
    for season_type in ("regular", "postseason"):
        games.extend(
            _cached(
                CACHE_DIR / str(year) / f"games_{season_type}.json",
                "/games",
                {"year": year, "seasonType": season_type, "classification": "fbs"},
            )
        )
    return games
