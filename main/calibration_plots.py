import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'dissertation.settings')
import django
django.setup()

import numpy as np
import main.services.calibration as cal
from main.services.data_service import load_match_data, load_betting_odds
from main.services.feature_engineering import build_features
from main.services.ml_models import get_ml_probabilities
from main.services.statistical_model import load_and_prepare_data, predict_match, compute_dynamic_parameters
from main.services.model_evaluation import compute_rps
from main.plots import (
    plot_three_way_rps, plot_draw_calibration,
    plot_correction_firing_rate, plot_gap_distribution
)


full_df = load_and_prepare_data()
df, le = build_features(load_match_data())
test = df[df['start_year'] >= 2022].dropna()
odds_df = load_betting_odds()

test_seasons = ['2022/23', '2023/24', '2024/25']
all_snapshots = {}
for season in test_seasons:
    try:
        all_snapshots[season] = compute_dynamic_parameters(full_df, season)
    except Exception as e:
        print(f"skipped season {season}: {e}")

season_offsets = {'2022/23': 0, '2023/24': 38, '2024/25': 76}

matchweek_rps       = {}
firing_by_matchweek = {}
gaps                = []
poisson_draw_on_actual_draws = []
blended_draw_on_actual_draws = []
dynamic_rps_all     = []
ensemble_rps_all    = []
bookmaker_rps_all   = []

for _, row in test.iterrows():
    match_features = row.to_dict()
    home      = row['home_team']
    away      = row['away_team']
    season    = row['season']
    matchweek = int(row['matchweek'])
    actual    = row['result']
    seq_mw    = season_offsets[season] + matchweek

    try:
        snapshots = all_snapshots.get(season)
        if snapshots is None or matchweek not in snapshots:
            continue

        params = snapshots[matchweek]
        pred   = predict_match(home, away, params)
        op     = pred['outcome_probabilities']
        poisson_probs = {'home': op['home_win'], 'draw': op['draw'], 'away': op['away_win']}

        lr_proba, rf_proba = get_ml_probabilities(home, away, match_features)
        lr_probs = {'home': lr_proba[0], 'draw': lr_proba[1], 'away': lr_proba[2]}
        rf_probs = {'home': rf_proba[0], 'draw': rf_proba[1], 'away': rf_proba[2]}

        blended = cal.blend_probabilities(poisson_probs, lr_probs, rf_probs)

        gap   = lr_probs['draw'] - poisson_probs['draw']
        fired = gap > cal.DRAW_THRESHOLD
        gaps.append(gap)

        if seq_mw not in firing_by_matchweek:
            firing_by_matchweek[seq_mw] = {'fired': 0, 'total': 0}
        firing_by_matchweek[seq_mw]['total'] += 1
        if fired:
            firing_by_matchweek[seq_mw]['fired'] += 1

        if actual == 'D':
            poisson_draw_on_actual_draws.append(poisson_probs['draw'])
            blended_draw_on_actual_draws.append(blended['draw'])

        dynamic_rps  = compute_rps([poisson_probs['home'], poisson_probs['draw'], poisson_probs['away']], actual)
        ensemble_rps = compute_rps([blended['home'], blended['draw'], blended['away']], actual)
        dynamic_rps_all.append(dynamic_rps)
        ensemble_rps_all.append(ensemble_rps)

        if seq_mw not in matchweek_rps:
            matchweek_rps[seq_mw] = {'dynamic': [], 'ensemble': [], 'bookmaker': []}
        matchweek_rps[seq_mw]['dynamic'].append(dynamic_rps)
        matchweek_rps[seq_mw]['ensemble'].append(ensemble_rps)

        # bookmaker lookup using corrected column names
        odds_row = odds_df[
            (odds_df['home_team'] == home) &
            (odds_df['away_team'] == away) &
            (odds_df['season'] == season)
        ]
        if not odds_row.empty:
            r = odds_row.iloc[0]
            bm_probs = [r['implied_prob_home'], r['implied_prob_draw'], r['implied_prob_away']]
            bm_rps   = compute_rps(bm_probs, actual)
            bookmaker_rps_all.append(bm_rps)
            matchweek_rps[seq_mw]['bookmaker'].append(bm_rps)

    except Exception as e:
        print(f"skipped {home} vs {away}: {e}")

# average per matchweek, only include matchweeks where bookmaker data exists
mw_avg = {}
for mw, v in matchweek_rps.items():
    if v['bookmaker']:
        mw_avg[mw] = {
            'dynamic':   np.mean(v['dynamic']),
            'ensemble':  np.mean(v['ensemble']),
            'bookmaker': np.mean(v['bookmaker']),
        }

season_avgs = {
    'dynamic':   np.mean(dynamic_rps_all),
    'ensemble':  np.mean(ensemble_rps_all),
    'bookmaker': np.mean(bookmaker_rps_all),
}

print(f"season avg RPS - dynamic: {season_avgs['dynamic']:.4f}  ensemble: {season_avgs['ensemble']:.4f}  bookmaker: {season_avgs['bookmaker']:.4f}")

plot_three_way_rps(mw_avg, season_avgs)
plot_draw_calibration(poisson_draw_on_actual_draws, blended_draw_on_actual_draws)
plot_correction_firing_rate(firing_by_matchweek)
plot_gap_distribution(gaps, cal.DRAW_THRESHOLD)