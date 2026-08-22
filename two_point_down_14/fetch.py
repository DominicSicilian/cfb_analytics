"""CFBD fetching + on-disk caching for the down-14 two-point project.

Reuses the raw-REST client from third_and_short (Bearer auth, 429/5xx backoff)
but keeps its own cache directory so the season range can extend back to 2008.
Seasons already pulled by third_and_short are symlinked into cache/.
"""

import json
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR.parent / "third_and_short"))

from tas_fetch import _cfbd_get  # noqa: E402

CACHE_DIR = PROJECT_DIR / "cache"

# Seasons with >=97% play-by-play coverage. 2020 is excluded for COVID.
SEASONS = [y for y in range(2008, 2026) if y != 2020]

MAX_REGULAR_WEEK = 17


def _cached(path: Path, endpoint: str, params: dict, use_cache: bool = True) -> list:
    if use_cache and path.exists():
        return json.loads(path.read_text())
    rows = _cfbd_get(endpoint, params)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows))
    return rows


def week_plays(year: int, week: int, season_type: str, use_cache: bool = True) -> list:
    return _cached(
        CACHE_DIR / str(year) / f"plays_{season_type}_{week:02d}.json",
        "/plays",
        {"year": year, "week": week, "seasonType": season_type, "classification": "fbs"},
        use_cache,
    )


def season_plays(year: int, use_cache: bool = True, verbose: bool = False) -> list:
    """Every FBS play for a season, regular season plus postseason."""
    plays, empty_streak = [], 0
    for week in range(1, MAX_REGULAR_WEEK + 1):
        rows = week_plays(year, week, "regular", use_cache)
        if verbose:
            print(f"  {year} regular week {week:>2}: {len(rows):>6} plays")
        plays.extend(rows)
        empty_streak = empty_streak + 1 if not rows else 0
        if empty_streak >= 2:
            break

    rows = week_plays(year, 1, "postseason", use_cache)
    if verbose:
        print(f"  {year} postseason      : {len(rows):>6} plays")
    plays.extend(rows)
    return plays


def season_games(year: int, use_cache: bool = True) -> list:
    """Every FBS game for a season. Final scores here are the source of truth
    for win/loss -- play-by-play misses some overtime walk-off scores."""
    games = []
    for season_type in ("regular", "postseason"):
        games.extend(
            _cached(
                CACHE_DIR / str(year) / f"games_{season_type}.json",
                "/games",
                {"year": year, "seasonType": season_type, "classification": "fbs"},
                use_cache,
            )
        )
    return games
