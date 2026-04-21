
from main.services.data_service import load_season_fixtures, load_snapshots, get_match_features
from main.services.statistical_model import scoreline_matrix
from main.services.simulation_engine import _calibrate_matrix, _build_sampling_distribution, _sample_scoreline
import numpy as np

fixtures = load_season_fixtures('2024/25')
fixture_list = fixtures.to_dict('records')
snapshots = load_snapshots('2024/25')
available_matchweeks = sorted(snapshots.keys())

n_simulations = 10000
teams = sorted(set(f['home_team'] for f in fixture_list) | set(f['away_team'] for f in fixture_list))

fixture_distributions = {}
for fixture in fixture_list:
    ht = fixture['home_team']
    at = fixture['away_team']
    mw = fixture['matchweek']
    key = (mw, ht, at)
    if key not in fixture_distributions:
        valid = [m for m in available_matchweeks if m <= mw]
        snapshot_mw = valid[-1] if valid else available_matchweeks[0]
        params = snapshots[snapshot_mw]
        matrix = scoreline_matrix(ht, at, params)
        match_features = get_match_features('2024/25', ht, at, mw)
        if match_features is not None:
            matrix = _calibrate_matrix(matrix, ht, at, match_features)
        probs, coords = _build_sampling_distribution(matrix)
        fixture_distributions[key] = (probs, coords)

total_draws = 0
total_pts = {t: 0 for t in teams}

for _ in range(n_simulations):
    pts = {t: 0 for t in teams}
    season_draws = 0
    for fixture in fixture_list:
        ht = fixture['home_team']
        at = fixture['away_team']
        mw = fixture['matchweek']
        key = (mw, ht, at)
        probs, coords = fixture_distributions[key]
        hg, ag = _sample_scoreline(probs, coords)
        if hg > ag:
            pts[ht] += 3
        elif hg == ag:
            pts[ht] += 1
            pts[at] += 1
            season_draws += 1
        else:
            pts[at] += 3
    total_draws += season_draws
    for t in teams:
        total_pts[t] += pts[t]

avg_draws = total_draws / n_simulations
avg_pts = {t: round(total_pts[t] / n_simulations, 2) for t in teams}
top_team = max(avg_pts, key=avg_pts.get)

print(f"calibrated avg total draws per season: {avg_draws:.1f}")
print(f"calibrated top team: {top_team} with {avg_pts[top_team]} avg points")
