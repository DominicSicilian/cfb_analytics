"""Pull every season's plays and games into the local cache."""
import fetch

for year in fetch.SEASONS:
    print(f"=== {year} ===", flush=True)
    games = fetch.season_games(year)
    print(f"  games: {len(games)}", flush=True)
    plays = fetch.season_plays(year, verbose=True)
    print(f"  {year} total plays: {len(plays)}", flush=True)
