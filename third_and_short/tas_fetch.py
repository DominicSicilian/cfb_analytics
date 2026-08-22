"""CFBD play-by-play fetching + on-disk caching for the 3rd-and-short project.

Follows the raw-REST pattern already used in recruiting_ratings.py (Bearer auth,
429/5xx retry with backoff) rather than the cfbd SDK, since play-by-play work is
much easier against plain dicts.
"""

import json
import os
import time
from pathlib import Path

import requests

BASE_URL = "https://api.collegefootballdata.com"
PROJECT_DIR = Path(__file__).resolve().parent
CACHE_DIR = PROJECT_DIR / "cache"
DEFAULT_MAX_RETRIES = 8

# Regular season is 1..15 (16 in some years); postseason is a single "week 1" bucket.
MAX_REGULAR_WEEK = 17


def get_api_key() -> str:
    """Read the key from CFBD_API_KEY, falling back to the repo's .cfbd_key file."""
    api_key = os.getenv("CFBD_API_KEY")
    if api_key:
        return api_key.strip()

    for candidate in (PROJECT_DIR / ".cfbd_key", PROJECT_DIR.parent / ".cfbd_key"):
        if candidate.exists():
            key = candidate.read_text().strip()
            if key:
                return key

    raise RuntimeError(
        "Missing CFBD API key. Set CFBD_API_KEY or place the key in .cfbd_key."
    )


def _cfbd_get(endpoint: str, params: dict, max_retries: int = DEFAULT_MAX_RETRIES) -> list:
    headers = {
        "Authorization": f"Bearer {get_api_key()}",
        "accept": "application/json",
    }
    url = f"{BASE_URL}{endpoint}"

    for attempt in range(max_retries):
        resp = requests.get(url, headers=headers, params=params, timeout=120)

        if resp.status_code == 429:
            retry_after = resp.headers.get("Retry-After")
            try:
                sleep_seconds = max(0.5, float(retry_after))
            except (TypeError, ValueError):
                sleep_seconds = min(2 ** attempt, 60)
            print(f"  rate limited on {endpoint}; sleeping {sleep_seconds:.1f}s")
            time.sleep(sleep_seconds)
            continue

        if 500 <= resp.status_code <= 599:
            sleep_seconds = min(2 ** attempt, 30)
            print(f"  server error {resp.status_code} on {endpoint}; sleeping {sleep_seconds:.1f}s")
            time.sleep(sleep_seconds)
            continue

        if resp.status_code == 401:
            raise RuntimeError(
                "CFBD returned 401 Unauthorized. Check that CFBD_API_KEY / .cfbd_key "
                "holds the raw key value."
            )

        resp.raise_for_status()
        return resp.json()

    raise RuntimeError(f"Exhausted {max_retries} retries on {endpoint}")


def fbs_teams(year: int, use_cache: bool = True) -> dict:
    """Return {school: conference} for FBS teams in `year`."""
    cache_path = CACHE_DIR / str(year) / "fbs_teams.json"
    if use_cache and cache_path.exists():
        rows = json.loads(cache_path.read_text())
    else:
        rows = _cfbd_get("/teams/fbs", {"year": year})
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(rows))
    return {r["school"]: r.get("conference") for r in rows}


def _week_plays(year: int, week: int, season_type: str, use_cache: bool) -> list:
    cache_path = CACHE_DIR / str(year) / f"plays_{season_type}_{week:02d}.json"
    if use_cache and cache_path.exists():
        return json.loads(cache_path.read_text())

    rows = _cfbd_get(
        "/plays",
        {
            "year": year,
            "week": week,
            "seasonType": season_type,
            "classification": "fbs",
        },
    )
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(rows))
    return rows


def season_plays(
    year: int,
    use_cache: bool = True,
    include_postseason: bool = True,
    start_week: int = 1,
    end_week: int = MAX_REGULAR_WEEK,
) -> list:
    """Pull every FBS play for a season, week by week, with on-disk caching."""
    plays = []
    empty_streak = 0

    for week in range(start_week, end_week + 1):
        rows = _week_plays(year, week, "regular", use_cache)
        print(f"  {year} regular week {week:>2}: {len(rows):>5} plays")
        plays.extend(rows)

        # Two consecutive empty weeks means the season is over.
        empty_streak = empty_streak + 1 if not rows else 0
        if empty_streak >= 2:
            break

    if include_postseason:
        rows = _week_plays(year, 1, "postseason", use_cache)
        print(f"  {year} postseason      : {len(rows):>5} plays")
        plays.extend(rows)

    return plays
