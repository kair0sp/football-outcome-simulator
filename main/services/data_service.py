# to query data from mysql database
import pandas as pd
from main.models import Match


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
        'home_goals',
        'away_goals',
    ).order_by('match_number')

    df = pd.DataFrame(list(queryset))

    if df.empty:
        return df

    df = df.rename(columns={
        'home_team__team_name': 'home_team',
        'away_team__team_name': 'away_team',
    })

    return df