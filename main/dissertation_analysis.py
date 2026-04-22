import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'dissertation.settings')

import django
django.setup()
import glob
import pickle
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from main.services.data_service import load_match_data
from main.services.statistical_model import predict_match


BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
DATA_DIR   = r'C:\Users\kairo\Documents\Uni\Predicting and Simulating Premier League Outcomes Using Machine Learning\dissertation\pl_scores'
CHARTS_DIR = r'C:\Users\kairo\Documents\Uni\Predicting and Simulating Premier League Outcomes Using Machine Learning\Code Analysis'
SNAPSHOT_DIR = r'C:\Users\kairo\Documents\Uni\Predicting and Simulating Premier League Outcomes Using Machine Learning\dissertation\snapshot_cache'

OUTCOME_SEASON    = '2024/25'
OUTCOME_MATCHWEEK = 20

OUTCOME_FIXTURES = [
    ('Liverpool',  'Southampton'),
    ('Man City',   'Ipswich'),
    ('Arsenal',    'Liverpool'),
    ('Chelsea',    'Arsenal'),
    ('Man City',   'Newcastle'),
    ('Brentford',  'Man City'),
]


# computes average home wdl percentage for each team and each season
def load_wdl_by_season(data_dir):
    records = []

    pattern = os.path.join(data_dir, 'pl_*_scores.csv')
    for filepath in sorted(glob.glob(pattern)):
        filename = os.path.basename(filepath)
        season_raw   = filename.replace('pl_', '').replace('_scores.csv', '')
        season_label = season_raw[:4] + '/' + season_raw[5:]

        df = pd.read_csv(filepath, usecols=['FTR'], encoding='latin-1')
        df = df.dropna(subset=['FTR'])

        total = len(df)
        if total == 0:
            continue

        home_pct = (df['FTR'] == 'H').sum() / total * 100
        draw_pct = (df['FTR'] == 'D').sum() / total * 100
        away_pct = (df['FTR'] == 'A').sum() / total * 100

        records.append({
            'season': season_label,
            'home':   home_pct,
            'draw':   draw_pct,
            'away':   away_pct,
        })

    return pd.DataFrame(records)


def plot_wdl_trend(df):
    fig, ax = plt.subplots(figsize=(16, 6))

    ax.plot(df['season'], df['home'], color='steelblue',  linewidth=2, marker='o', markersize=4, label='Home Win %')
    ax.plot(df['season'], df['draw'], color='darkorange', linewidth=2, marker='o', markersize=4, label='Draw %')
    ax.plot(df['season'], df['away'], color='seagreen',   linewidth=2, marker='o', markersize=4, label='Away Win %')

    ax.axvspan(
        df[df['season'] == '2019/20'].index[0],
        df[df['season'] == '2020/21'].index[0],
        alpha=0.12, color='red', label='COVID-19 (no fans)'
    )

    ax.set_xlabel('Season')
    ax.set_ylabel('Percentage of Matches (%)')
    ax.set_title('Premier League Match Outcome Distribution by Season (1995/96 to 2024/25)')
    ax.legend()
    ax.grid(True, alpha=0.3)
    ax.set_ylim(15, 55)
    ax.margins(x=0)

    avg_home = df['home'].mean()
    avg_draw = df['draw'].mean()
    avg_away = df['away'].mean()

    fig.text(
        0.5, -0.02,
        f'Season averages (1995/96 to 2024/25):  Home Win: {avg_home:.1f}%   Draw: {avg_draw:.1f}%   Away Win: {avg_away:.1f}%',
        ha='center', fontsize=9, color='black'
    )

    plt.xticks(rotation=45, ha='right', fontsize=8)
    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, 'wdl_trend.png'), dpi=150, bbox_inches='tight')
    plt.show()


def plot_time_decay_weights():
    xi = 0.0006330

    days    = np.linspace(0, 1460, 1000)
    weights = np.exp(-xi * days)

    fig, ax = plt.subplots(figsize=(10, 5))

    ax.plot(days, weights, color='steelblue', linewidth=2)

    ax.axvline(x=1095, color='darkorange', linewidth=1.5, linestyle='--', label='Half-life (t = 1095 days, w = 0.50)')
    ax.axhline(y=0.5,  color='darkorange', linewidth=1.5, linestyle='--')
    ax.axvline(x=365,  color='seagreen',   linewidth=1.2, linestyle=':', label=f'1 year (t = 365 days, w = {np.exp(-xi * 365):.2f})')
    ax.axvline(x=730,  color='purple',     linewidth=1.2, linestyle=':', label=f'2 years (t = 730 days, w = {np.exp(-xi * 730):.2f})')

    ax.set_xlabel('Days Elapsed Since Match')
    ax.set_ylabel('Decay Weight w(t)')
    ax.set_title(f'Exponential Time Decay Function (ξ = {xi})')
    ax.legend()
    ax.grid(True, alpha=0.3)
    ax.set_ylim(0, 1.05)

    fig.text(0.5, -0.02, f'w(t) = e^(-ξt),  ξ = {xi} (derived from half-life t₁/₂ = 1095 days)', ha='center', fontsize=9)

    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, 'time_decay_weights.png'), dpi=150, bbox_inches='tight')
    plt.show()


def plot_avg_goals_per_season():
    df = load_match_data()

    season_avg = (
        df.groupby('season')
        .apply(lambda x: (x['home_goals'] + x['away_goals']).mean())
        .reset_index()
    )
    season_avg.columns = ['season', 'avg_goals']
    season_avg = season_avg.sort_values('season').reset_index(drop=True)

    fig, ax = plt.subplots(figsize=(14, 5))

    ax.plot(
        season_avg['season'],
        season_avg['avg_goals'],
        color='steelblue',
        linewidth=2,
        marker='o',
        markersize=4,
    )

    overall_avg = season_avg['avg_goals'].mean()
    ax.axhline(
        y=overall_avg,
        color='darkorange',
        linewidth=1.5,
        linestyle='--',
        label=f'Overall average: {overall_avg:.2f} goals per match'
    )

    ax.set_xlabel('Season')
    ax.set_ylabel('Average Goals Per Match')
    ax.set_title('Average Goals Per Match by Season (1995/96 to 2024/25)')
    ax.tick_params(axis='x', rotation=45)
    ax.legend()
    ax.grid(True, alpha=0.3)
    ax.margins(x=0)

    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, 'avg_goals_per_season.png'), dpi=150, bbox_inches='tight')
    plt.show()


# loads the snapshot pickle file for a given season
def _load_snapshot(snapshot_dir, season):
    filename = season.replace('/', '_') + '.pkl'
    path = os.path.join(snapshot_dir, filename)
    if not os.path.exists(path):
        raise FileNotFoundError(f'Snapshot file not found: {path}')
    with open(path, 'rb') as f:
        return pickle.load(f)


def plot_outcome_probabilities(snapshot_dir, season, matchweek, fixtures):
    snapshots = _load_snapshot(snapshot_dir, season)

    if matchweek not in snapshots:
        raise KeyError(
            f'Matchweek {matchweek} not found in snapshot. '
            f'Available matchweeks: {sorted(snapshots.keys())}'
        )

    params = snapshots[matchweek]

    results = []
    for home, away in fixtures:
        pred  = predict_match(home, away, params)
        probs = pred['outcome_probabilities']
        results.append({
            'label':    f'{home}\nvs {away}',
            'home_win': probs['home_win'],
            'draw':     probs['draw'],
            'away_win': probs['away_win'],
        })

    n         = len(results)
    x         = np.arange(n)
    bar_width = 0.25

    labels    = [r['label']    for r in results]
    home_wins = [r['home_win'] for r in results]
    draws     = [r['draw']     for r in results]
    away_wins = [r['away_win'] for r in results]

    colour_home = '#2E86AB'
    colour_draw = '#A8DADC'
    colour_away = '#E63946'

    fig, ax = plt.subplots(figsize=(13, 6))

    bars_home = ax.bar(x - bar_width, home_wins, bar_width, color=colour_home, label='Home Win', zorder=3)
    bars_draw = ax.bar(x,             draws,     bar_width, color=colour_draw, label='Draw',     zorder=3)
    bars_away = ax.bar(x + bar_width, away_wins, bar_width, color=colour_away, label='Away Win', zorder=3)

    # percentage labels above each bar
    for bars in (bars_home, bars_draw, bars_away):
        for bar in bars:
            height = bar.get_height()
            ax.annotate(
                f'{height:.1%}',
                xy=(bar.get_x() + bar.get_width() / 2, height),
                xytext=(0, 4),
                textcoords='offset points',
                ha='center', va='bottom',
                fontsize=8
            )

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9)
    ax.set_ylabel('Probability', fontsize=11)
    ax.set_ylim(0, 1.0)
    ax.set_title(
        f'Match Outcome Probabilities — Selected 2024/25 Fixtures (Matchweek {matchweek} Parameters)',
        fontsize=12, pad=12
    )
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda val, _: f'{val:.0%}'))
    ax.yaxis.grid(True, linestyle='--', alpha=0.6, zorder=0)
    ax.set_axisbelow(True)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.legend(fontsize=10, framealpha=0.9)

    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, 'match_outcome_probabilities.png'), dpi=300, bbox_inches='tight')
    plt.show()


def plot_position_probability_matrix():
    teams = [
        "Man City", "Arsenal", "Liverpool", "Newcastle", "Tottenham",
        "Chelsea", "Aston Villa", "Brighton", "Man United", "Brentford",
        "Fulham", "Crystal Palace", "Bournemouth", "West Ham", "Nott'm Forest",
        "Everton", "Wolves", "Leicester", "Ipswich", "Southampton"
    ]

    data = [
        [44.6, 33.2, 16.0,  4.3,  1.3,  0.2,  0.1,  0.1,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0],
        [40.4, 34.5, 18.5,  4.8,  1.2,  0.3,  0.2,  0.1,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0],
        [12.5, 23.5, 37.2, 15.9,  6.0,  2.8,  1.1,  0.6,  0.3,  0.1,  0.1,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0],
        [ 1.9,  6.0, 15.4, 30.7, 17.3, 11.0,  6.9,  4.0,  2.8,  1.6,  0.9,  0.6,  0.3,  0.2,  0.1,  0.1,  0.0,  0.0,  0.0,  0.0],
        [ 0.2,  0.9,  3.9, 11.0, 16.0, 14.7, 12.2, 11.1,  8.5,  6.7,  4.9,  3.6,  2.5,  1.8,  1.2,  0.5,  0.2,  0.1,  0.0,  0.0],
        [ 0.1,  0.7,  2.7,  9.2, 13.3, 13.4, 13.7, 11.9,  9.6,  8.0,  5.5,  4.2,  3.1,  2.0,  1.2,  0.8,  0.5,  0.2,  0.0,  0.0],
        [ 0.1,  0.6,  2.6,  7.8, 13.1, 13.5, 12.9, 11.4,  9.7,  8.4,  6.2,  4.7,  3.5,  2.4,  1.6,  0.9,  0.4,  0.3,  0.1,  0.0],
        [ 0.0,  0.3,  1.2,  4.9,  8.9, 10.4, 11.2, 11.8, 11.1,  9.8,  8.2,  6.9,  5.0,  3.9,  2.9,  2.0,  1.0,  0.5,  0.1,  0.0],
        [ 0.0,  0.1,  1.0,  4.0,  7.9,  9.4, 10.7, 11.1, 10.6, 10.7,  9.2,  7.4,  6.2,  4.6,  2.9,  2.1,  1.2,  0.6,  0.2,  0.0],
        [ 0.0,  0.2,  0.8,  3.5,  6.9,  9.4, 10.2, 10.9, 11.0,  9.6,  9.9,  8.3,  6.1,  5.1,  3.4,  2.5,  1.2,  0.7,  0.2,  0.0],
        [ 0.0,  0.0,  0.3,  2.0,  3.6,  6.3,  7.7,  8.6,  9.9, 10.5, 10.3,  9.9,  8.8,  7.2,  5.7,  4.1,  2.9,  1.5,  0.5,  0.1],
        [ 0.0,  0.0,  0.2,  1.1,  2.3,  3.9,  5.4,  6.4,  8.5,  9.6, 10.4, 10.6, 10.3,  9.3,  7.6,  6.2,  4.3,  2.6,  1.0,  0.3],
        [ 0.0,  0.0,  0.0,  0.2,  0.7,  1.4,  2.1,  3.1,  4.7,  6.2,  7.5,  8.9, 10.8, 11.1, 12.0, 10.6,  9.8,  6.6,  3.2,  1.1],
        [ 0.0,  0.0,  0.0,  0.2,  0.7,  1.4,  2.0,  2.8,  4.2,  5.4,  7.6,  9.0, 10.6, 11.2, 11.3, 11.3, 10.2,  6.8,  4.0,  1.3],
        [ 0.0,  0.0,  0.0,  0.1,  0.5,  0.9,  1.7,  2.5,  3.6,  5.2,  6.5,  8.6,  9.6, 10.7, 12.0, 12.6, 11.3,  8.6,  4.2,  1.5],
        [ 0.0,  0.0,  0.0,  0.1,  0.2,  0.4,  1.0,  1.6,  2.2,  3.6,  5.2,  7.0,  8.8, 10.5, 11.8, 12.7, 13.2, 12.3,  7.1,  2.2],
        [ 0.0,  0.0,  0.0,  0.1,  0.1,  0.3,  0.6,  1.2,  1.9,  2.7,  4.1,  5.4,  7.2,  9.7, 11.3, 14.1, 14.4, 14.5,  9.2,  3.3],
        [ 0.0,  0.0,  0.0,  0.0,  0.1,  0.2,  0.2,  0.8,  1.3,  1.8,  3.2,  4.3,  5.8,  8.0, 10.3, 12.4, 15.8, 18.0, 12.4,  5.4],
        [ 0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.1,  0.1,  0.2,  0.4,  0.5,  1.3,  1.8,  3.4,  5.3,  9.1, 16.8, 33.8, 27.2],
        [ 0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.0,  0.1,  0.1,  0.2,  0.6,  1.1,  1.9,  4.6, 10.0, 23.9, 57.5],
    ]

    matrix = np.array(data)
    import matplotlib.colors as mcolors

    cmap = mcolors.LinearSegmentedColormap.from_list(
        'custom', ['#f8f9fa', '#5a9fc0', '#2E5F8A', '#0a2540'], N=256
    )

    fig, ax = plt.subplots(figsize=(14, 10))
    im = ax.imshow(matrix, cmap=cmap, aspect='auto', vmin=0, vmax=60)

    positions = [str(i) for i in range(1, 21)]
    ax.set_xticks(range(20))
    ax.set_xticklabels(positions, fontsize=9)
    ax.set_yticks(range(20))
    ax.set_yticklabels(teams, fontsize=9)

    ax.set_xlabel('Final League Position', fontsize=11, labelpad=10)
    ax.set_ylabel('Team', fontsize=11, labelpad=10)
    ax.set_title(
        'Final Position Probability Matrix — 2024/25 Season (10,000 Simulations)',
        fontsize=12, pad=14
    )

    for i in range(20):
        for j in range(20):
            val = matrix[i, j]
            if val >= 1.0:
                colour = 'white' if val > 25 else 'black'
                ax.text(j, i, f'{val:.1f}', ha='center', va='center',
                        fontsize=6.5, color=colour, fontweight='bold')

    cbar = plt.colorbar(im, ax=ax, fraction=0.03, pad=0.02)
    cbar.set_label('Probability (%)', fontsize=10)

    ax.spines[:].set_visible(False)
    ax.tick_params(length=0)

    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, 'position_probability_matrix.png'), dpi=300, bbox_inches='tight')
    plt.show()


if __name__ == '__main__':
    plot_position_probability_matrix()
    plot_outcome_probabilities(SNAPSHOT_DIR, OUTCOME_SEASON, OUTCOME_MATCHWEEK, OUTCOME_FIXTURES)
    df = load_wdl_by_season(DATA_DIR)
    plot_wdl_trend(df)
    plot_avg_goals_per_season()
    plot_time_decay_weights()