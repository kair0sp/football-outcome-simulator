import os
import glob
import pandas as pd
import matplotlib.pyplot as plt


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = r'C:\Users\kairo\Documents\Uni\Predicting and Simulating Premier League Outcomes Using Machine Learning\dissertation\pl_scores'
CHARTS_DIR = r'C:\Users\kairo\Documents\Uni\Predicting and Simulating Premier League Outcomes Using Machine Learning\Code Analysis'


# computes average home wdl percentage for each team and each season
def load_wdl_by_season(data_dir):
    records = []

    pattern = os.path.join(data_dir, 'pl_*_scores.csv')
    for filepath in sorted(glob.glob(pattern)):
        filename = os.path.basename(filepath)
        # extract season string
        season_raw = filename.replace('pl_', '').replace('_scores.csv', '')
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
            'home': home_pct,
            'draw': draw_pct,
            'away': away_pct,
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

    fig.text(0.5, -0.02,
        f'Season averages (1995/96 to 2024/25):  Home Win: {avg_home:.1f}%   Draw: {avg_draw:.1f}%   Away Win: {avg_away:.1f}%',
        ha='center', fontsize=9, color='black')

    plt.xticks(rotation=45, ha='right', fontsize=8)
    plt.tight_layout()
    plt.savefig(os.path.join(CHARTS_DIR, 'wdl_trend.png'), dpi=150, bbox_inches='tight')
    plt.show()


if __name__ == '__main__':
    df = load_wdl_by_season(DATA_DIR)
    plot_wdl_trend(df)