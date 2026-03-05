# statistical_model.py
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from main.services.data_service import load_match_data


# loads match data from the database and ensures every row has a valid match_date
# uses exact dates when possible. matchweek approximation is only applied as a fallback for the small number
# of rows where match_date is NULL
def load_and_prepare_data(season_name=None):
    df = load_match_data(season_name=season_name)

    if df.empty:
        raise ValueError('No match data returned from load_match_data.')

    df = _fill_missing_dates(df)
    df = _validate_data(df)

    return df

# approximates the date using season start year and matchweek
# exact dates are left untouched
def _fill_missing_dates(df):
    missing = df['match_date'].isna()
    missing_count = missing.sum()

    if missing_count > 0:
        print(f'Info: {missing_count} matches have no exact date. Applying matchweek approximation as fallback.')

        def approximate_date(row):
            season_start = datetime(row['start_year'], 8, 10)
            return season_start + timedelta(weeks=row['matchweek'] - 1)   # adds 7 days per matchweek

        # boolean check to find which rows are null or not
        df.loc[missing, 'match_date'] = df[missing].apply(approximate_date, axis=1)

    # ensure match_date is a consistent datetime type after the fill
    df['match_date'] = pd.to_datetime(df['match_date'])

    return df


# validates that all required columns are not null and contains clean values before modelling
def _validate_data(df):
    required_columns = [
        'match_id', 'season', 'start_year', 'home_team', 'away_team',
        'matchweek', 'home_goals', 'away_goals', 'result', 'match_date'
    ]

    missing_cols = [col for col in required_columns if col not in df.columns]
    if missing_cols:
        raise ValueError(f'Missing required columns after loading: {missing_cols}')

    assert (df['home_goals'] >= 0).all(), 'Negative home_goals detected.'
    assert (df['away_goals'] >= 0).all(), 'Negative away_goals detected.'
    assert df['match_date'].notna().all(), 'NULL match_date values remain after fill.'

    valid_results = {'H', 'D', 'A'}
    invalid = set(df['result'].unique()) - valid_results
    assert not invalid, f'Unexpected result values found: {invalid}'

    return df