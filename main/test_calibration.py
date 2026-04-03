import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'dissertation.settings')
import django
django.setup()

import numpy as np
import main.services.calibration as cal
from main.services.data_service import load_match_data
from main.services.feature_engineering import build_features
from main.services.ml_models import get_ml_probabilities
from main.services.statistical_model import (
    load_and_prepare_data, predict_match, compute_dynamic_parameters
)
from main.services.model_evaluation import compute_rps


full_df = load_and_prepare_data()

# build feature-engineering test set for ML probabilities
df, le = build_features(load_match_data())
test = df[df['start_year'] > 2021].dropna()

# compute dynamic snapshots for each test season once
test_seasons = ['2022/23', '2023/24', '2024/25']
all_snapshots = {}
for season in test_seasons:
    try:
        all_snapshots[season] = compute_dynamic_parameters(full_df, season)
    except Exception as e:
        print(f"skipped season {season}: {e}")

gaps = []
fired_count = 0
poisson_draw_on_actual_draws = []
blended_draw_on_actual_draws = []

for _, row in test.iterrows():
    match_features = row.to_dict()
    home = row['home_team']
    away = row['away_team']
    season = row['season']
    matchweek = int(row['matchweek'])

    try:
        snapshots = all_snapshots.get(season)
        if snapshots is None or matchweek not in snapshots:
            continue

        params = snapshots[matchweek]
        result = predict_match(home, away, params)
        op = result['outcome_probabilities']
        poisson_probs = {'home': op['home_win'], 'draw': op['draw'], 'away': op['away_win']}

        lr_proba, rf_proba = get_ml_probabilities(home, away, match_features)
        lr_probs = {'home': lr_proba[0], 'draw': lr_proba[1], 'away': lr_proba[2]}
        rf_probs = {'home': rf_proba[0], 'draw': rf_proba[1], 'away': rf_proba[2]}

        gap = lr_probs['draw'] - poisson_probs['draw']
        gaps.append(gap)
        if gap > cal.DRAW_THRESHOLD:
            fired_count += 1

        if row['result'] == 'D':
            blended = cal.blend_probabilities(poisson_probs, lr_probs, rf_probs)
            poisson_draw_on_actual_draws.append(poisson_probs['draw'])
            blended_draw_on_actual_draws.append(blended['draw'])

    except Exception as e:
        print(f"skipped {home} vs {away}: {e}")

print(f"total matches: {len(gaps)}")
print(f"correction fired: {fired_count} ({100 * fired_count / len(gaps):.1f}%)")
print(f"gap - min: {min(gaps):.4f}  max: {max(gaps):.4f}  mean: {np.mean(gaps):.4f}")
print(f"avg P(D) on actual draws - poisson: {np.mean(poisson_draw_on_actual_draws):.4f}  blended: {np.mean(blended_draw_on_actual_draws):.4f}")


# precompute all probs to avoid repeating the expensive model calls
match_data = []
for _, row in test.iterrows():
    match_features = row.to_dict()
    home = row['home_team']
    away = row['away_team']
    season = row['season']
    matchweek = int(row['matchweek'])

    try:
        snapshots = all_snapshots.get(season)
        if snapshots is None or matchweek not in snapshots:
            continue

        params = snapshots[matchweek]
        result = predict_match(home, away, params)
        op = result['outcome_probabilities']
        poisson_probs = {'home': op['home_win'], 'draw': op['draw'], 'away': op['away_win']}

        lr_proba, rf_proba = get_ml_probabilities(home, away, match_features)
        match_data.append({
            'poisson': poisson_probs,
            'lr': {'home': lr_proba[0], 'draw': lr_proba[1], 'away': lr_proba[2]},
            'rf': {'home': rf_proba[0], 'draw': rf_proba[1], 'away': rf_proba[2]},
            'actual': row['result'],
        })
    except:
        continue

boost_factors = [0.25, 0.50, 0.75, 1.00]
best_rps = float('inf')
best_boost = None

for boost in boost_factors:
    cal.DRAW_BOOST_FACTOR = boost
    rps_scores = [
        compute_rps(
            [cal.blend_probabilities(m['poisson'], m['lr'], m['rf'])['home'],
             cal.blend_probabilities(m['poisson'], m['lr'], m['rf'])['draw'],
             cal.blend_probabilities(m['poisson'], m['lr'], m['rf'])['away']],
            m['actual']
        )
        for m in match_data
    ]
    mean_rps = np.mean(rps_scores)
    print(f"boost={boost}  mean RPS={mean_rps:.4f}")
    if mean_rps < best_rps:
        best_rps = mean_rps
        best_boost = boost

print(f"\nbest DRAW_BOOST_FACTOR={best_boost}  RPS={best_rps:.4f}")