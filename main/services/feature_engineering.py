import pandas as pd
import numpy as np
from sklearn.preprocessing import LabelEncoder


# builds all features needed for ml model training
def build_features(df, window=5):
    df = df.copy()

    df = add_rolling_form(df, window)
    df = add_home_away_rates(df, window)
    df = add_head_to_head(df, window)
    df = add_season_context(df)
    df = add_rivalry_flag(df)
    df, le = encode_teams(df)

    # drop rows when rolling window cant be filled  properly
    df = df.dropna(subset=[
    'home_rolling_scored',
    'home_rolling_conceded',
    'home_goal_diff',
    'home_goals_deviation',
    'home_conceded_deviation',
    'home_clean_sheet_rate',
    'home_points_per_match',
    'home_win_rate',
    'home_draw_rate',
    'home_specific_win_rate',

    'away_rolling_scored',
    'away_rolling_conceded',
    'away_goal_diff',
    'away_goals_deviation',
    'away_conceded_deviation',
    'away_clean_sheet_rate',
    'away_points_per_match',
    'away_win_rate',
    'away_draw_rate',
    'away_specific_win_rate',
    ])

    df = df.reset_index(drop=True)

    return df, le


# calculates rolling stats for both home and away teams based on their last N matches prior
# to that match
def add_rolling_form(df, window=5):
    # build a per-team match history that tracks goals and results
    # regardless of whether the team was home or away
    records = []

    for _, row in df.iterrows():
        records.append({
            'team': row['home_team'],
            'match_id': row['match_id'],
            'start_year': row['start_year'],
            'match_number': row['match_number'],
            'goals_scored': row['home_goals'],
            'goals_conceded': row['away_goals'],
            'result': row['result'],
            'team_result': 'W' if row['result'] == 'H' else ('D' if row['result'] == 'D' else 'L')
        })
        records.append({
            'team': row['away_team'],
            'match_id': row['match_id'],
            'start_year': row['start_year'],
            'match_number': row['match_number'],
            'goals_scored': row['away_goals'],
            'goals_conceded': row['home_goals'],
            'result': row['result'],
            'team_result': 'W' if row['result'] == 'A' else ('D' if row['result'] == 'D' else 'L')
        })

    history = pd.DataFrame(records).sort_values(['team', 'start_year', 'match_number']).reset_index(drop=True)
    team_series = history['team'].copy()

    # shifting by 1 so current match isnt taken into consideration in rolling stats
    def team_rolling_stats(group):

        
        def get_streak(results, streak_type):
            count = 0
            for r in reversed(results):
                if r == streak_type:
                    count += 1
                else:
                    break
            return count
        
        def get_streak_unbeaten(results_list):
            count = 0
            for r in reversed(results_list):
                if r in ('W', 'D'):
                    count += 1
                else:
                    break
            return count

        group['current_win_streak'] = [
            get_streak(group['team_result'].iloc[max(0, i-5):i].tolist(), 'W')
            for i in range(len(group))
        ]

        group['current_loss_streak'] = [
            get_streak(group['team_result'].iloc[max(0, i-5):i].tolist(), 'L')
            for i in range(len(group))
        ]

        group['current_unbeaten_streak'] = [
            get_streak_unbeaten(group['team_result'].iloc[max(0, i-5):i].tolist())
            for i in range(len(group))
        ]

        group = group.copy()
        group['rolling_scored'] = (
            group['goals_scored'].shift(1).rolling(window, min_periods=window).mean()
        )

        group['rolling_conceded'] = (
            group['goals_conceded'].shift(1).rolling(window, min_periods=window).mean()
        )

        group['goal_diff'] = (
            (group['goals_scored'] - group['goals_conceded'])
            .shift(1).rolling(window, min_periods=window).mean()
        )

        group['goals_deviation'] = (
            group['goals_scored'].shift(1).rolling(window, min_periods=window).std()
        )

        group['conceded_deviation'] = (
            group['goals_conceded'].shift(1).rolling(window, min_periods=window).std()
        )

        group['clean_sheet_rate'] = (
            (group['goals_conceded'] == 0).astype(int)
            .shift(1).rolling(window, min_periods=window).mean()
        )

        group['match_points'] = group['team_result'].map({'W': 3, 'D': 1, 'L': 0})
        group['points_per_match'] = (
            group['match_points']
            .shift(1).rolling(window, min_periods=window).mean()
        )

        group['win_rate'] = (
            (group['team_result'] == 'W').astype(int)
            .shift(1).rolling(window, min_periods=window).mean()
        )

        group['draw_rate'] = (
            (group['team_result'] == 'D').astype(int)
            .shift(1).rolling(window, min_periods=window).mean()
        )

        group['loss_rate'] = (
            (group['team_result'] == 'L').astype(int)
            .shift(1).rolling(window, min_periods=window).mean()
        )
        return group

    history = history.groupby('team', group_keys=False).apply(team_rolling_stats)
    history = history.reset_index(drop=True)

    if 'team' not in history.columns:
        history['team'] = team_series.values

    # merge home team rolling stats
    home_stats = history[['team', 'match_id', 'rolling_scored', 'rolling_conceded', 'win_rate',
                          'draw_rate', 'goal_diff', 'goals_deviation', 'conceded_deviation',
                          'clean_sheet_rate', 'points_per_match', 'current_win_streak',
                          'current_loss_streak', 'current_unbeaten_streak']].copy()
    
    home_stats.columns = ['home_team', 'match_id', 'home_rolling_scored', 'home_rolling_conceded',
                          'home_win_rate', 'home_draw_rate', 'home_goal_diff', 'home_goals_deviation',
                          'home_conceded_deviation', 'home_clean_sheet_rate', 'home_points_per_match',
                          'home_current_win_streak', 'home_current_loss_streak',
                          'home_current_unbeaten_streak']

    df = df.merge(home_stats, on=['match_id', 'home_team'], how='left')

    # merge away team rolling stats
    away_stats = history[['team', 'match_id', 'rolling_scored', 'rolling_conceded', 'win_rate',
                          'draw_rate', 'goal_diff', 'goals_deviation', 'conceded_deviation',
                          'clean_sheet_rate', 'points_per_match', 'current_win_streak',
                          'current_loss_streak', 'current_unbeaten_streak']].copy()
    
    away_stats.columns = ['away_team', 'match_id', 'away_rolling_scored', 'away_rolling_conceded',
                          'away_win_rate', 'away_draw_rate', 'away_goal_diff', 'away_goals_deviation',
                          'away_conceded_deviation', 'away_clean_sheet_rate', 'away_points_per_match',
                          'away_current_win_streak', 'away_current_loss_streak',
                          'away_current_unbeaten_streak']

    df = df.merge(away_stats, on=['match_id', 'away_team'], how='left')

    return df


# calculates home and away rolling stats seperately as teams perform differently depending on
# if theyre home or away
def add_home_away_rates(df, window=5):
    home_matches = df[['match_id', 'home_team', 'start_year', 'match_number', 'result']].copy()
    home_matches['home_win'] = (home_matches['result'] == 'H').astype(int)
    home_matches = home_matches.sort_values(['home_team', 'start_year', 'match_number'])
    home_matches['home_specific_win_rate'] = (
        home_matches.groupby('home_team')['home_win']
        .transform(lambda x: x.shift(1).rolling(window, min_periods=window).mean())
    )

    away_matches = df[['match_id', 'away_team', 'start_year', 'match_number', 'result']].copy()
    away_matches['away_win'] = (away_matches['result'] == 'A').astype(int)
    away_matches = away_matches.sort_values(['away_team', 'start_year', 'match_number'])
    away_matches['away_specific_win_rate'] = (
        away_matches.groupby('away_team')['away_win']
        .transform(lambda x: x.shift(1).rolling(window, min_periods=window).mean())
    )

    df = df.merge(
        home_matches[['match_id', 'home_team', 'home_specific_win_rate']],
        on=['match_id', 'home_team'], how='left'
    )
    df = df.merge(
        away_matches[['match_id', 'away_team', 'away_specific_win_rate']],
        on=['match_id', 'away_team'], how='left'
    )

    return df


# calculates historical head to head record between 2 teams based on their previous meetings prior to that match
# calculated as a WDL percentage
def add_head_to_head(df, window=5):
    df = df.sort_values(['start_year', 'match_number']).reset_index(drop=True)

    h2h_home_wins = []
    h2h_draws = []

    for idx, row in df.iterrows():
        ht = row['home_team']
        at = row['away_team']
        mn = row['match_number']
        sy = row['start_year']

        # get all previous meetings between these two teams
        previous = df[
            (df['home_team'] == ht) &
            (df['away_team'] == at) &
            ((df['start_year'] < sy) | ((df['start_year'] == sy) & (df['match_number'] < mn)))
        ].tail(window)

        # if the 2 teams have never played each other, append nan
        if len(previous) == 0:
            h2h_home_wins.append(np.nan)
            h2h_draws.append(np.nan)
        else:
            h2h_home_wins.append((previous['result'] == 'H').mean())
            h2h_draws.append((previous['result'] == 'D').mean())

    df['h2h_home_win_rate'] = h2h_home_wins
    df['h2h_draw_rate'] = h2h_draws

    # fill missing h2h with league average (these are not dropped like rolling stats)
    df['h2h_home_win_rate'] = df['h2h_home_win_rate'].fillna(df['h2h_home_win_rate'].mean())
    df['h2h_draw_rate'] = df['h2h_draw_rate'].fillna(df['h2h_draw_rate'].mean())

    return df


# indentifies newly promoted teams for each season
def get_promoted_teams(df):
    # get all unique seasons sorted chronologically
    seasons = sorted(df['season'].unique(), key=lambda s: int(s.split('/')[0]))

    promoted = {}

    for i in range(1, len(seasons)):
        current_season = seasons[i]
        previous_season = seasons[i - 1]

        # get all teams that appeared in each season
        current_teams = set(
            df[df['season'] == current_season]['home_team'].unique()
        ).union(
            set(df[df['season'] == current_season]['away_team'].unique())
        )

        previous_teams = set(
            df[df['season'] == previous_season]['home_team'].unique()
        ).union(
            set(df[df['season'] == previous_season]['away_team'].unique())
        )

        # newly promoted = in current season but not in previous season
        promoted[current_season] = current_teams - previous_teams

    # first season has no previous season so no promoted teams flagged
    promoted[seasons[0]] = set()

    return promoted


# to take into account what stage of the season a match was played and if a team is newly promoted or not
def add_season_context(df):
    df = df.copy()

    # season stage based on matchweek
    def get_stage(matchweek):
        if matchweek <= 13:
            return 1
        elif matchweek <= 25:
            return 2
        else:
            return 3

    df['season_stage'] = df['matchweek'].apply(get_stage)

    # newly promoted flags
    promoted_dict = get_promoted_teams(df)

    df['is_newly_promoted_home'] = df.apply(
        lambda row: 1 if row['home_team'] in promoted_dict.get(row['season'], set()) else 0,
        axis=1
    )

    df['is_newly_promoted_away'] = df.apply(
        lambda row: 1 if row['away_team'] in promoted_dict.get(row['season'], set()) else 0,
        axis=1
    )

    return df

# flags each match that is a rivalry between 2 teams
def add_rivalry_flag(df):
    rivalries = [
        ('Arsenal', 'Chelsea'),
        ('Arsenal', 'Man United'),
        ('Arsenal', 'Tottenham'),
        ('Aston Villa', 'West Brom'),
        ('Aston Villa', 'Wolves'),
        ('Brighton', 'Crystal Palace'),
        ('Chelsea', 'Tottenham'),
        ('Everton', 'Liverpool'),
        ('Leeds', 'Man United'),
        ('Liverpool', 'Man City'),
        ('Liverpool', 'Man United'),
        ('Man City', 'Man United'),
        ('Newcastle', 'Sunderland'),
        ('Tottenham', 'West Ham'),
    ]

    # convert to a set of frozensets for symmetric lookup
    rivalry_set = set(frozenset(pair) for pair in rivalries)

    df = df.copy()

    df['is_rivalry'] = df.apply(
        lambda row: 1 if frozenset([row['home_team'], row['away_team']]) in rivalry_set else 0,
        axis=1
    )

    return df


# using label encoding to convert team names into a format that ml model can read and process
def encode_teams(df):
    le = LabelEncoder()
    all_teams = pd.concat([df['home_team'], df['away_team']]).unique()
    le.fit(all_teams)

    df['home_team_enc'] = le.transform(df['home_team'])
    df['away_team_enc'] = le.transform(df['away_team'])

    return df, le


def get_feature_columns():
    return [
        # team encoding
        'home_team_enc',
        'away_team_enc',

        # home team rolling stats
        'home_rolling_scored',
        'home_rolling_conceded',
        'home_win_rate',
        'home_draw_rate',
        'home_goal_diff',
        'home_goals_deviation',
        'home_conceded_deviation',
        'home_clean_sheet_rate',
        'home_points_per_match',

        # away team rolling stats
        'away_rolling_scored',
        'away_rolling_conceded',
        'away_win_rate',
        'away_draw_rate',
        'away_goal_diff',
        'away_goals_deviation',
        'away_conceded_deviation',
        'away_clean_sheet_rate',
        'away_points_per_match',

        # win rate
        'home_specific_win_rate',
        'away_specific_win_rate',

        # head to head record
        'h2h_home_win_rate',
        'h2h_draw_rate',

        # season context
        'season_stage',
        'is_newly_promoted_home',
        'is_newly_promoted_away',

        # momentum
        'home_current_win_streak',
        'home_current_loss_streak',
        'away_current_win_streak',
        'away_current_loss_streak',
        'home_current_unbeaten_streak',
        'away_current_unbeaten_streak',

        'is_rivalry'
    ]


# indexes the already computed feature df by fixture
def build_fixture_features(df, le):
    feature_cols = get_feature_columns()
    df = df.dropna(subset=feature_cols).copy()

    lookup = {}
    for _, row in df.iterrows():
        key = (row['home_team'], row['away_team'], int(row['matchweek']))
        lookup[key] = row[feature_cols].to_dict()

    return lookup