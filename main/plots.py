import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'dissertation.settings')
import django
django.setup()

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import ConfusionMatrixDisplay
import main.services.ml_models as ml
import main.services.model_evaluation as me
from main.services.data_service import load_match_data
from main.services.feature_engineering import build_features


CHARTS_DIR = r'C:\Users\kairo\Documents\Uni\Predicting and Simulating Premier League Outcomes Using Machine Learning\Code Analysis'


def plot_confusion_matrices(results, acc):
    labels = results['lr']['labels']

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))

    for ax, key, title, accuracy in zip(
        axes,
        ['lr', 'rf'],
        ['Logistic Regression', 'Random Forest'],
        [acc['lr_accuracy'], acc['rf_accuracy']]
    ):
        disp = ConfusionMatrixDisplay(
            confusion_matrix=results[key]['matrix'],
            display_labels=labels,
        )
        disp.plot(ax=ax, cmap='Blues', colorbar=False, values_format='d')
        ax.set_title(f'{title}\nAccuracy: {accuracy:.1%}')
        ax.set_xlabel('Predicted Outcome')
        ax.set_ylabel('Actual Outcome')

    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, 'confusion_matrices.png'), dpi=150, bbox_inches='tight')
    plt.show()


def plot_rf_feature_importances(rf_model):
    fi = me.get_feature_importances(rf_model)

    fig, ax = plt.subplots(figsize=(10, 8))

    y_pos = range(len(fi['names']) - 1, -1, -1)
    ax.barh(y_pos, fi['scores'], color='steelblue')
    ax.set_yticks(y_pos)
    ax.set_yticklabels(fi['names'], fontsize=9)
    ax.set_xlabel('Feature Importance Score')
    ax.set_title('Random Forest Feature Importances')
    ax.grid(True, axis='x', alpha=0.3)

    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, 'rf_feature_importances.png'), dpi=150, bbox_inches='tight')
    plt.show()


def plot_lr_feature_importances(lr_model, scaler):
    lr_fi = me.get_lr_feature_importances(lr_model, scaler)

    fig, ax = plt.subplots(figsize=(10, 8))

    y_pos = range(len(lr_fi['names']) - 1, -1, -1)
    ax.barh(y_pos, lr_fi['scores'], color='steelblue')
    ax.set_yticks(y_pos)
    ax.set_yticklabels(lr_fi['names'], fontsize=9)
    ax.set_xlabel('Mean Absolute Coefficient')
    ax.set_title('Logistic Regression Feature Importances')
    ax.grid(True, axis='x', alpha=0.3)

    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, 'lr_feature_importances.png'), dpi=150, bbox_inches='tight')
    plt.show()


def plot_three_way_rps(matchweek_rps, season_avgs):
    matchweeks = sorted(matchweek_rps.keys())
    dynamic_vals   = [matchweek_rps[mw]['dynamic']   for mw in matchweeks]
    ensemble_vals  = [matchweek_rps[mw]['ensemble']  for mw in matchweeks]
    bookmaker_vals = [matchweek_rps[mw]['bookmaker'] for mw in matchweeks]

    fig, ax = plt.subplots(figsize=(18, 6))

    # 6 week rolling average for each plot
    window = 6

    dynamic_smooth   = pd.Series(dynamic_vals).rolling(window, center=True).mean()
    ensemble_smooth  = pd.Series(ensemble_vals).rolling(window, center=True).mean()
    bookmaker_smooth = pd.Series(bookmaker_vals).rolling(window, center=True).mean()

    ax.plot(matchweeks, dynamic_smooth,   color='steelblue',  label='Dynamic Model',       linewidth=1.5)
    ax.plot(matchweeks, ensemble_smooth,  color='seagreen',   label='Calibrated Ensemble', linewidth=1.5)
    ax.plot(matchweeks, bookmaker_smooth, color='darkorange', label='Bookmaker',           linewidth=1.5)

    # season boundary dividers
    for boundary in [38.5, 76.5]:
        ax.axvline(x=boundary, color='black', linewidth=1.2, linestyle='--', alpha=0.4)

    # season labels positioned at top of chart
    y_label = ax.get_ylim()[0] + (ax.get_ylim()[1] - ax.get_ylim()[0]) * 0.97
    for x_pos, label in [(19, '2022/23'), (57, '2023/24'), (95, '2024/25')]:
        ax.text(x_pos, y_label, label, ha='center', fontsize=10,
            fontweight='bold', color='dimgrey')

    ax.set_xlabel('Matchweek (Sequential Across Seasons)')
    ax.set_ylabel('Average RPS')
    ax.set_title('Model vs Bookmaker RPS Per Matchweek (2022/23 to 2024/25, 6-Week Rolling Average)')
    ax.legend(loc='upper right')
    ax.grid(True, alpha=0.3)

    summary = (
        f"Season average RPS   Dynamic Model: {season_avgs['dynamic']:.4f}   "
        f"Calibrated Ensemble: {season_avgs['ensemble']:.4f}   "
        f"Bookmaker: {season_avgs['bookmaker']:.4f}"
    )
    fig.text(0.5, -0.02, summary, ha='center', fontsize=9)

    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, 'rps_three_way_comparison.png'), dpi=150, bbox_inches='tight')
    plt.show()


def plot_draw_calibration(poisson_draw_probs, blended_draw_probs):
    # poisson_draw_probs: list of P(D) from Dixon-Coles on actual draw matches
    # blended_draw_probs: list of P(D) from ensemble on actual draw matches
    avg_poisson = np.mean(poisson_draw_probs)
    avg_blended = np.mean(blended_draw_probs)

    fig, ax = plt.subplots(figsize=(7, 5))

    bars = ax.bar(
        ['Dixon-Coles\n(Dynamic)', 'Calibrated\nEnsemble'],
        [avg_poisson, avg_blended],
        color=['steelblue', 'seagreen'],
        width=0.4,
        edgecolor='white'
    )

    for bar, val in zip(bars, [avg_poisson, avg_blended]):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.005,
            f'{val:.4f}',
            ha='center', va='bottom', fontsize=10
        )

    ax.set_ylabel('Average P(Draw)')
    ax.set_title('Average Draw Probability on Actual Draw Matches')
    ax.set_ylim(0, max(avg_poisson, avg_blended) * 1.2)
    ax.grid(True, axis='y', alpha=0.3)

    n = len(poisson_draw_probs)
    fig.text(0.5, -0.02, f'Based on {n} actual draw matches (2022/23 to 2024/25)', ha='center', fontsize=9)

    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, 'draw_calibration.png'), dpi=150, bbox_inches='tight')
    plt.show()


def plot_correction_firing_rate(firing_by_matchweek):
    matchweeks = sorted(firing_by_matchweek.keys())
    rates = [
        100 * firing_by_matchweek[mw]['fired'] / firing_by_matchweek[mw]['total']
        if firing_by_matchweek[mw]['total'] > 0 else 0
        for mw in matchweeks
    ]

    fig, ax = plt.subplots(figsize=(16, 5))

    ax.bar(matchweeks, rates, color='steelblue', edgecolor='white', zorder=3)

    # target range as a translucent horizontal band (20-30%)
    ax.axhspan(20, 30, alpha=0.10, color='seagreen', label='Target range (20-30%)', zorder=2)

    ax.axhline(
        y=np.mean(rates), color='darkorange', linewidth=1.5,
        linestyle='--', label=f'Mean: {np.mean(rates):.1f}%', zorder=4
    )

    ax.set_xlabel('Matchweek')
    ax.set_ylabel('Draw Correction Firing Rate (%)')
    ax.set_title('Draw Correction Firing Rate by Matchweek (2022/23 to 2024/25)')
    ax.legend()
    ax.grid(True, axis='y', alpha=0.3, zorder=1)

    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, 'correction_firing_rate.png'), dpi=150, bbox_inches='tight')
    plt.show()


def plot_gap_distribution(gaps, threshold):
    # gaps: list of (lr P(D) - poisson P(D)) values for all matches
    fig, ax = plt.subplots(figsize=(10, 5))

    ax.hist(gaps, bins=40, color='steelblue', edgecolor='white', alpha=0.85)
    ax.axvline(x=threshold, color='darkorange', linewidth=2, linestyle='--', label=f'Threshold = {threshold}')
    ax.axvline(x=0, color='grey', linewidth=1, linestyle=':')

    ax.set_xlabel('LR P(Draw) - Poisson P(Draw)')
    ax.set_ylabel('Number of Matches')
    ax.set_title('Distribution of Draw Probability Gap (LR vs Dixon-Coles)')
    ax.legend()
    ax.grid(True, axis='y', alpha=0.3)

    fired = sum(1 for g in gaps if g > threshold)
    fig.text(0.5, -0.02, f'Correction fires on {fired}/{len(gaps)} matches ({100*fired/len(gaps):.1f}%)', ha='center', fontsize=9)

    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, 'gap_distribution.png'), dpi=150, bbox_inches='tight')
    plt.show()


def plot_season_points_comparison(raw_table, cal_table):
    # raw_table, cal_table: avg_table lists from season_simulation
    teams = [row['team'] for row in raw_table]
    raw_pts = [row['avg_points'] for row in raw_table]
    cal_pts = [row['avg_points'] for row in cal_table]

    # sort by raw points descending
    sorted_data = sorted(zip(teams, raw_pts, cal_pts), key=lambda x: x[1], reverse=True)
    teams, raw_pts, cal_pts = zip(*sorted_data)

    x = np.arange(len(teams))
    width = 0.35

    fig, ax = plt.subplots(figsize=(16, 6))

    ax.bar(x - width / 2, raw_pts, width, label='Dixon-Coles (Raw)', color='steelblue', edgecolor='white')
    ax.bar(x + width / 2, cal_pts, width, label='Calibrated Ensemble', color='seagreen', edgecolor='white')

    ax.set_xlabel('Team')
    ax.set_ylabel('Average Points')
    ax.set_title('Average Points Per Team: Raw vs Calibrated Season Simulation (2024/25)')
    ax.set_xticks(x)
    ax.set_xticklabels(teams, rotation=45, ha='right', fontsize=8)
    ax.legend()
    ax.grid(True, axis='y', alpha=0.3)

    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, 'season_points_comparison.png'), dpi=150, bbox_inches='tight')
    plt.show()


def plot_draw_rate_progression(draw_counts, actual_draws=93):
    # actual_draws: real PL draw count for reference
    labels = [d['label'] for d in draw_counts]
    values = [d['draws'] for d in draw_counts]

    fig, ax = plt.subplots(figsize=(10, 5))

    bars = ax.bar(labels, values, color='steelblue', edgecolor='white', width=0.5)

    for bar, val in zip(bars, values):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.5,
            f'{val:.1f}',
            ha='center', va='bottom', fontsize=9
        )

    ax.axhline(y=actual_draws, color='darkorange', linewidth=1.5,
               linestyle='--', label=f'Actual 2024/25')

    ax.set_ylabel('Average Draws Per Season (Matches)')
    ax.set_title('Draw Rate Across Calibration Configurations (2024/25 Season Simulation)')
    ax.legend(loc='upper left')
    ax.grid(True, axis='y', alpha=0.3)

    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, 'draw_rate_progression.png'), dpi=150, bbox_inches='tight')
    plt.show()


if __name__ == '__main__':
    df = load_match_data()
    df, le = build_features(df)
    X_train, X_test, y_train, y_test, train_df, test_df = ml.split_dataset(df)

    lr_model, scaler = ml.train_logistic_regression(X_train, y_train)
    rf_model = ml.train_random_forest_classifier(X_train, y_train)

    results = me.generate_confusion_matrices(lr_model, scaler, rf_model, X_test, y_test)
    acc = me.compute_accuracy(lr_model, scaler, rf_model, X_test, y_test)

    plot_confusion_matrices(results, acc)
    plot_rf_feature_importances(rf_model)
    plot_lr_feature_importances(lr_model, scaler)