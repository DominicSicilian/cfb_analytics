"""Pull every season's plays and games into the local cache.

Safe to re-run: anything already cached is read from disk, so a repeat run makes
no API requests at all. Run this once, then every other script works offline.
"""

import fetch

for year in fetch.SEASONS:
    print(f"=== {year} ===", flush=True)
    games = fetch.season_games(year)
    print(f"  games: {len(games)}", flush=True)
    plays = fetch.season_plays(year, verbose=True)
    print(f"  {year} total plays: {len(plays)}", flush=True)

print(f"\n{fetch.cache_report()}")
