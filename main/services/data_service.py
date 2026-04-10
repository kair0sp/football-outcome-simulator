import pandas as pd
from main.models import Match
import os
import pickle


ODDS_SEASONS = {
    '2022/23': 'pl_2022-23_scores.csv',
    '2023/24': 'pl_2023-24_scores.csv',
    '2024/25': 'pl_2024-25_scores.csv',
}

CSV_DIR = os.path.join(os.path.dirname(__file__), '..', '..','pl_scores')


# function to generate a dictionary of all season names and their corresponding csv file
def _generate_all_seasons_csv():
    seasons = {}
    for start_year in range(1995, 2025):
        end_year = start_year + 1
        season_name = f'{start_year}/{str(end_year)[2:]}'
        filename = f'pl_{start_year}-{str(end_year)[2:]}_scores.csv'
        seasons[season_name] = filename
    return seasons

ALL_SEASONS_CSV = _generate_all_seasons_csv()


# queries all match data and returns it as a clean dataframe
def load_match_data(season_name=None):
    queryset = Match.objects.select_related(
        'season', 'home_team', 'away_team'
    ).values(
        'match_id',
        'season__season_name',
        'season__start_year',
        'season__end_year',
        'home_team__team_name',
        'away_team__team_name',
        'match_number',
        'matchweek',
        'home_goals',
        'away_goals',
        'match_date',
    )

    if season_name:
        queryset = queryset.filter(season__season_name=season_name)

    df = pd.DataFrame(list(queryset))

    if df.empty:
        return df

    # renaming columns for easier access
    df = df.rename(columns={
        'season__season_name': 'season',
        'season__start_year': 'start_year',
        'season__end_year': 'end_year',
        'home_team__team_name': 'home_team',
        'away_team__team_name': 'away_team',
    })

    df = _clean(df)

    return df


# cleans and prepares the raw dataframe
def _clean(df):
    # drop unplayed fixtures where goals have not been recorded yet
    df = df.dropna(subset=['home_goals', 'away_goals'])

    # ensure goal columns are integers
    df['home_goals'] = df['home_goals'].astype(int)
    df['away_goals'] = df['away_goals'].astype(int)

    # sort chronologically
    df = df.sort_values(['start_year', 'match_number']).reset_index(drop=True)

    # derive match result
    df['result'] = df.apply(_get_result, axis=1)

    # derive goal difference from home team perspective
    df['goal_difference'] = df['home_goals'] - df['away_goals']

    return df


# records home wins, draws, and away wins
def _get_result(row):
    if row['home_goals'] > row['away_goals']:
        return 'H'
    elif row['home_goals'] == row['away_goals']:
        return 'D'
    else:
        return 'A'


# returns a list of all unique team names
def get_all_teams(df):
    home_teams = set(df['home_team'].unique())
    away_teams = set(df['away_team'].unique())
    return sorted(home_teams.union(away_teams))


# returns a list of all unique season names
def get_season_list(df):
    return sorted(df['season'].unique())


# returns all matches for a given season as a dataframe
# includes unplayed fixtures
def load_season_fixtures(season_name):
    queryset = Match.objects.select_related(
        'season', 'home_team', 'away_team'
    ).filter(
        season__season_name=season_name
    ).values(
        'match_id',
        'home_team__team_name',
        'away_team__team_name',
        'match_number',
        'matchweek',
        'home_goals',
        'away_goals',
        'match_date',
    ).order_by('match_number')

    df = pd.DataFrame(list(queryset))

    if df.empty:
        return df

    df = df.rename(columns={
        'home_team__team_name': 'home_team',
        'away_team__team_name': 'away_team',
    })

    return df


# loads AvgH, AvgD, AvgA pre match average betting odds from my csv files for 3 validation seasons
# implied probabilities are margin-adjusted so probabilities sum to exactly 1.0
def load_betting_odds(csv_dir=CSV_DIR):
    frames = []

    for season_name, filename in ODDS_SEASONS.items():
        filepath = os.path.join(csv_dir, filename)

        if not os.path.exists(filepath):
            print(f'Warning: CSV file not found for {season_name} at {filepath}. Skipping.')
            continue

        df = _load_single_season_odds(filepath, season_name)

        if df is not None and not df.empty:
            frames.append(df)

    if not frames:
        print('Warning: No betting odds data was loaded. Check CSV file paths.')
        return pd.DataFrame()

    combined = pd.concat(frames, ignore_index=True)
    return combined


# safely reads a csv file with fallback encoding handling
def _read_csv_safe(filepath):
    try:
        return pd.read_csv(filepath, encoding='utf-8-sig', on_bad_lines='skip')
    except UnicodeDecodeError:
        try:
            return pd.read_csv(filepath, encoding='latin-1', on_bad_lines='skip')
        except Exception as e:
            print(f'Error reading {filepath}: {e}')
            return None
    except Exception as e:
        print(f'Error reading {filepath}: {e}')
        return None


# reads a single season and extracts the avg odds columns
# handles missing ccolumns and nan values safely
def _load_single_season_odds(filepath, season_name):
    raw = _read_csv_safe(filepath)
    if raw is None:
        return None

    # check that the required columns exist in this file
    required_cols = ['Date', 'HomeTeam', 'AwayTeam', 'AvgH', 'AvgD', 'AvgA']
    missing_cols = [col for col in required_cols if col not in raw.columns]

    if missing_cols:
        print(f'Warning: {season_name} CSV is missing columns: {missing_cols}. Skipping.')
        return None

    df = raw[required_cols].copy()

    df = df.rename(columns={
        'Date': 'match_date',
        'HomeTeam': 'home_team',
        'AwayTeam': 'away_team',
        'AvgH': 'avg_home_odds',
        'AvgD': 'avg_draw_odds',
        'AvgA': 'avg_away_odds',
    })

    df['match_date'] = pd.to_datetime(df['match_date'], dayfirst=True, errors='coerce')

    # drop any rows where the date failed to parse
    date_failures = df['match_date'].isna().sum()
    if date_failures > 0:
        print(f'Warning: Dropped {date_failures} rows with unparseable dates in {season_name}.')
        df = df.dropna(subset=['match_date'])

    # tag each row with its season
    df.insert(0, 'season', season_name)

    # drop rows where any of the three odds columns are missing
    before = len(df)
    df = df.dropna(subset=['avg_home_odds', 'avg_draw_odds', 'avg_away_odds'])
    dropped = before - len(df)

    if dropped > 0:
        print(f'Info: Dropped {dropped} rows with missing odds from {season_name}.')

    # ensure odds are positive floats - invalid values would break probability conversion
    df['avg_home_odds'] = pd.to_numeric(df['avg_home_odds'], errors='coerce')
    df['avg_draw_odds'] = pd.to_numeric(df['avg_draw_odds'], errors='coerce')
    df['avg_away_odds'] = pd.to_numeric(df['avg_away_odds'], errors='coerce')

    # drop any rows with malformed values
    df = df.dropna(subset=['avg_home_odds', 'avg_draw_odds', 'avg_away_odds'])

    # guard against zero or negative odds which would cause division errors
    valid_odds = (
        (df['avg_home_odds'] > 1.0) &
        (df['avg_draw_odds'] > 1.0) &
        (df['avg_away_odds'] > 1.0)
    )
    invalid_count = (~valid_odds).sum()

    if invalid_count > 0:
        print(f'Warning: Dropping {invalid_count} rows with invalid odds values in {season_name}.')
        df = df[valid_odds]

    df = _convert_odds_to_implied_probs(df)

    df = df.reset_index(drop=True)
    return df


# converts decimal odds to margin adjusted implied probabilities
def _convert_odds_to_implied_probs(df):
    raw_home = 1.0 / df['avg_home_odds']
    raw_draw = 1.0 / df['avg_draw_odds']
    raw_away = 1.0 / df['avg_away_odds']

    total = raw_home + raw_draw + raw_away

    df['implied_prob_home'] = (raw_home / total).round(6)
    df['implied_prob_draw'] = (raw_draw / total).round(6)
    df['implied_prob_away'] = (raw_away / total).round(6)

    return df


# merges the odds and my models predicted probabilities on a match by match basis
# this df can then be fed into rps scoring function
def validate_odds_against_model(odds_df, model_predictions_df):
    if odds_df.empty:
        print('Warning: Odds dataframe is empty. Cannot merge.')
        return pd.DataFrame()

    if model_predictions_df.empty:
        print('Warning: Model predictions dataframe is empty. Cannot merge.')
        return pd.DataFrame()

    merged = pd.merge(
        odds_df,
        model_predictions_df,
        on=['season', 'home_team', 'away_team'],
        how='inner',
    )

    unmatched = len(odds_df) - len(merged)
    if unmatched > 0:
        print(f'Warning: {unmatched} matches could not be aligned between odds and model predictions.')
        print('This is likely caused by team name mismatches between CSV and database.')

    return merged


SNAPSHOT_CACHE_DIR = os.path.join(os.path.dirname(__file__), '..', '..', 'snapshot_cache')

# saves and loads precomputed model parameters to avoid redundant computation
def load_snapshots(season_name):
    import pickle
    from main.services.statistical_model import load_and_prepare_data, compute_dynamic_parameters

    os.makedirs(SNAPSHOT_CACHE_DIR, exist_ok=True)
    cache_path = os.path.join(SNAPSHOT_CACHE_DIR, f'{season_name.replace("/", "_")}.pkl')

    if os.path.exists(cache_path):
        with open(cache_path, 'rb') as f:
            return pickle.load(f)

    df        = load_and_prepare_data()
    snapshots = compute_dynamic_parameters(df, season_name)

    with open(cache_path, 'wb') as f:
        pickle.dump(snapshots, f)

    return snapshots


# returns sorted list of team names for a given season directly from the database
def get_season_teams(season_name):
    home_teams = set(
        Match.objects.filter(season__season_name=season_name)
        .values_list('home_team__team_name', flat=True).distinct()
    )
    away_teams = set(
        Match.objects.filter(season__season_name=season_name)
        .values_list('away_team__team_name', flat=True).distinct()
    )
    return sorted(home_teams | away_teams)

FEATURE_CACHE_DIR = os.path.join(os.path.dirname(__file__), '..', '..', 'feature_cache')
FEATURE_CACHE_PATH = os.path.join(FEATURE_CACHE_DIR, 'all_seasons.pkl')
_FEATURE_CACHE_MEM = {}


def _load_feature_cache():
    if 'df' in _FEATURE_CACHE_MEM:
        return _FEATURE_CACHE_MEM['df']
    if os.path.exists(FEATURE_CACHE_PATH):
        with open(FEATURE_CACHE_PATH, 'rb') as f:
            df = pickle.load(f)
        _FEATURE_CACHE_MEM['df'] = df
        return df
    return None


def get_match_features(season_name, home_team, away_team, matchweek):
    from main.services.feature_engineering import get_feature_columns

    df_feat = _load_feature_cache()
    if df_feat is None:
        return None

    match_row = df_feat[
        (df_feat['season'] == season_name) &
        (df_feat['home_team'] == home_team) &
        (df_feat['away_team'] == away_team) &
        (df_feat['matchweek'] == matchweek)
    ]

    if match_row.empty:
        return None

    feature_cols = get_feature_columns()
    non_enc_cols = [c for c in feature_cols if c not in ('home_team_enc', 'away_team_enc')]

    return match_row.iloc[0][non_enc_cols].to_dict()


# returns all fixtures for a season grouped by matchweek
# includes unplayed fixtures so any fixture in the season can be simulated
def get_season_fixtures_grouped(season_name):
    df = load_season_fixtures(season_name)
    if df.empty:
        return {}

    grouped = {}
    for _, row in df.iterrows():
        mw = int(row['matchweek'])
        if mw not in grouped:
            grouped[mw] = []
        
        match_date = row['match_date']
        date_str = match_date.isoformat() if pd.notna(match_date) and match_date is not None else None

        grouped[mw].append({
            'home_team': row['home_team'],
            'away_team': row['away_team'],
            'match_date': date_str,
        })

    return grouped


# returns h2h stats and last 5 results between 2 teams strictly before before_date
def get_head_to_head(home_team, away_team, before_date):
    from django.db.models import Q

    queryset = Match.objects.select_related(
        'home_team', 'away_team'
    ).filter(
        Q(home_team__team_name=home_team, away_team__team_name=away_team) |
        Q(home_team__team_name=away_team, away_team__team_name=home_team)
    ).filter(
        match_date__lt=before_date,
        home_goals__isnull=False,
        away_goals__isnull=False,
    ).values(
        'home_team__team_name',
        'away_team__team_name',
        'home_goals',
        'away_goals',
        'match_date',
    ).order_by('match_date')

    matches = list(queryset)

    if not matches:
        return None

    home_wins   = 0
    away_wins   = 0
    draws       = 0
    home_gf     = 0
    home_ga     = 0
    away_gf     = 0
    away_ga     = 0
    home_cs     = 0
    away_cs     = 0
    total       = len(matches)

    for m in matches:
        ht = m['home_team__team_name']
        at = m['away_team__team_name']
        hg = m['home_goals']
        ag = m['away_goals']

        # accumulate from home_team perspective regardless of which side they played
        if ht == home_team:
            home_gf += hg
            home_ga += ag
            away_gf += ag
            away_ga += hg
            if ag == 0:
                home_cs += 1
            if hg == 0:
                away_cs += 1
            if hg > ag:
                home_wins += 1
            elif hg == ag:
                draws += 1
            else:
                away_wins += 1
        else:
            home_gf += ag
            home_ga += hg
            away_gf += hg
            away_ga += ag
            if hg == 0:
                home_cs += 1
            if ag == 0:
                away_cs += 1
            if ag > hg:
                home_wins += 1
            elif hg == ag:
                draws += 1
            else:
                away_wins += 1

    # last 5 results shown exactly as played
    last_5 = [
        {
            'home_team':  m['home_team__team_name'],
            'away_team':  m['away_team__team_name'],
            'home_goals': m['home_goals'],
            'away_goals': m['away_goals'],
            'match_date': m['match_date'].strftime('%d %b %Y') if m['match_date'] else '',
        }
        for m in reversed(matches[-5:])
    ]

    return {
        'total_matches':    total,
        'home_wins':        home_wins,
        'away_wins':        away_wins,
        'draws':            draws,
        'home_avg_goals':   round(home_gf / total, 2),
        'away_avg_goals':   round(away_gf / total, 2),
        'home_cs_pct':      round(home_cs / total * 100, 1),
        'away_cs_pct':      round(away_cs / total * 100, 1),
        'last_5':           last_5,
    }


# computes real league standings up to a given matchweek in a season
def get_standings_at_matchweek(season_name, from_matchweek):
    if from_matchweek <= 1:
        return {}

    df = load_season_fixtures(season_name)
    if df.empty:
        return {}

    played = df[
        (df['matchweek'] < from_matchweek) &
        (df['home_goals'].notna()) &
        (df['away_goals'].notna())
    ]

    if played.empty:
        return {}

    teams = sorted(set(df['home_team']) | set(df['away_team']))
    standings = {
        t: {'pts': 0, 'gf': 0, 'ga': 0, 'wins': 0, 'draws': 0, 'losses': 0, 'played': 0}
        for t in teams
    }

    for _, row in played.iterrows():
        ht = row['home_team']
        at = row['away_team']
        hg = int(row['home_goals'])
        ag = int(row['away_goals'])

        standings[ht]['gf']     += hg
        standings[ht]['ga']     += ag
        standings[at]['gf']     += ag
        standings[at]['ga']     += hg
        standings[ht]['played'] += 1
        standings[at]['played'] += 1

        if hg > ag:
            standings[ht]['pts']    += 3
            standings[ht]['wins']   += 1
            standings[at]['losses'] += 1
        elif hg == ag:
            standings[ht]['pts']   += 1
            standings[at]['pts']   += 1
            standings[ht]['draws'] += 1
            standings[at]['draws'] += 1
        else:
            standings[at]['pts']    += 3
            standings[at]['wins']   += 1
            standings[ht]['losses'] += 1

    return standings