import pandas as pd
from datetime import datetime, timedelta, date
from main.services.data_service import load_match_data
import numpy as np
from scipy.optimize import minimize


"""
LOADING IN DATA FROM DF
"""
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



"""
TIME DECAY WEIGHT CALCULATION
"""

# decay rate derived from t = 1095 days (3 years) and w(t) = 0.5 (half life)
# xi = -ln(0.5) / 1095
xi = 0.0006330 # 4 signigicant figures

# calculates a time deacay weight for every match in the df
# a match played on the prediciton date gets a weight of 1.0
# older matches get exponentially smaller weights based on xi
def calculate_time_decay_weights(df, prediction_date=None):
    if prediction_date is None:
        prediction_date = pd.Timestamp(date.today())
    else:
        prediction_date = pd.Timestamp(prediction_date)
    
    # filter out any matches after the prediction date to prevent data leakage
    df = df[df['match_date'] < prediction_date].copy()

    # calculate number of days between each match and the prediction date
    df['days_ago'] = (prediction_date - pd.to_datetime(df['match_date'])).dt.days

    # Dixon and Coles (1997) time decay formula: w(t) = exp(-xi * t)
    df['weight'] = np.exp(-xi * df['days_ago'])

    return df



"""
BIAVRIATE POISSON MODELS CORE PARAMETERS
"""

# uses Maher's closed-form iterative scheme to produce initial alpha (attack) and beta (defence) values for each team
# these values will be passed into Dixon-Coles optimiser
def _maher_iterative_scheme(df, teams, max_iterations=1000, tolerance=1e-6):
    team_index = {team: i for i, team in enumerate(teams)}
    n = len(teams)

    # initialise all parameters to 1 before iterating
    alpha = np.ones(n)
    beta = np.ones(n)
    
    for iteration in range(max_iterations):
        # saves the value of alpha and beta at the start of each iteration
        alpha_prev = alpha.copy()
        beta_prev = beta.copy()

        # update alpha for each team using current beta values
        new_alpha = np.zeros(n)
        for i, team in enumerate(teams):
            home_matches = df[df['home_team'] == team]
            away_matches = df[df['away_team'] == team]

            # weighted goals scored (home + away) for a specific team
            goals_scored = (
                (home_matches['home_goals'] * home_matches['weight']).sum() +
                (away_matches['away_goals'] * away_matches['weight']).sum()
            )

            # weighted defensive strength of opponents faced (home + away)
            beta_opponents = (
                sum(beta[team_index[t]] * w for t, w in zip(home_matches['away_team'], home_matches['weight'])) +
                sum(beta[team_index[t]] * w for t, w in zip(away_matches['home_team'], away_matches['weight']))
            )

            new_alpha[i] = goals_scored / beta_opponents if beta_opponents > 0 else 1.0

        alpha = new_alpha

        # update beta for each team using updated alpha values
        new_beta = np.zeros(n)
        for j, team in enumerate(teams):
            home_matches = df[df['home_team'] == team]
            away_matches = df[df['away_team'] == team]

            # weighted goals conceded (home + away) for a specific team
            goals_conceded = (
                (home_matches['away_goals'] * home_matches['weight']).sum() +
                (away_matches['home_goals'] * away_matches['weight']).sum()
            )

            # weighted attack strength of opponents faced (home + away)
            alpha_opponents = (
                sum(alpha[team_index[t]] * w for t, w in zip(home_matches['away_team'], home_matches['weight'])) +
                sum(alpha[team_index[t]] * w for t, w in zip(away_matches['home_team'], away_matches['weight']))
            )

            new_beta[j] = goals_conceded / alpha_opponents if alpha_opponents > 0 else 1.0

        beta = new_beta

        # checking if values have converged to a fixed stable value
        alpha_change = np.max(np.abs(alpha - alpha_prev))
        beta_change = np.max(np.abs(beta - beta_prev))

        if alpha_change < tolerance and beta_change < tolerance:
            print(f'Maher scheme converged after {iteration + 1} iterations.')
            return alpha, beta

    print(f'Warning: Maher scheme did not converge after {max_iterations} iterations.')
    return alpha, beta


# log-likelihood (equation 3.3, Dixon and Coles 1997):
#   log L = sum_k [ log(tau(x_k, y_k, lambda_k, mu_k)) +
#                   x_k * log(lambda_k) + y_k * log(mu_k) - lambda_k - mu_k ]
#
# where:
#   lambda_k = alpha_i * beta_j * gamma  (expected home goals)
#   mu_k     = alpha_j * beta_i          (expected away goals)
#   tau      = Dixon-Coles low-score correction using rho


# computes the negative Dixon-Coles log-likelihood across all matches
def _dixon_coles_log_likelihood(params, df, teams):
    n = len(teams)
    alpha = params[:n]
    beta = params[n:2 * n]
    gamma = params[-2]
    rho = params[-1]

    team_index = {team: i for i, team in enumerate(teams)}
    
    # converting team names to integer indices
    home_index = df['home_team'].map(team_index).values
    away_index = df['away_team'].map(team_index).values
    x = df['home_goals'].values
    y = df['away_goals'].values
    w = df['weight'].values

    # computing expected home and away goals for all matches simultaneously
    lambda_k = alpha[home_index] * beta[away_index] * gamma
    mu_k = alpha[away_index] * beta[home_index]

    if np.any(lambda_k <= 0) or np.any(mu_k <= 0):
        print('Warning: Non-positive expected goals encountered. Check parameter values.')
        return np.inf
    
    # computing tau correction for all matches under 2.5 goals simultaneously
    tau = np.ones(len(df))
    tau = np.where((x == 0) & (y == 0), 1 - (lambda_k * mu_k * rho), tau)
    tau = np.where((x == 0) & (y == 1), 1 + (lambda_k * rho),        tau)
    tau = np.where((x == 1) & (y == 0), 1 + (mu_k * rho),            tau)
    tau = np.where((x == 1) & (y == 1), 1 - rho,                     tau)

    if np.any(tau <= 0):
        return np.inf
    
    # equation 3.3 from Dixon and Coles (1997), vectorised across all matches
    log_likelihood = w * (
        np.log(tau)
        + x * np.log(lambda_k)
        + y * np.log(mu_k)
        - lambda_k
        - mu_k
    )

    return -log_likelihood.sum()


def estimate_parameters(df, teams):
    n = len(teams)

    # stage 1: get initial values from Maher's iterative scheme
    print('Running Maher iterative scheme for initial values...')
    alpha_init, beta_init = _maher_iterative_scheme(df, teams)

    # initial gamma: based on home effect parameter of 1.31 reported by
    # Dixon and Coles (1997) for Premier League data (Statistical Models paper, Table 4.1)
    # initial rho: small negative starting value consistent with Dixon-Coles findings
    # where rho = 0.143 was reported for the 2013/14 Premier League season (Statistical Models paper, Section 4.1.1)

    # build initial parameter vector: [alphas, betas, gamma, rho]
    initial_params = np.concatenate([
        alpha_init,
        beta_init,
        [1.3],   # gamma
        [-0.1]   # rho
    ])

    bounds = (
        [(0.01, None)] * n +   # alpha must be positive
        [(0.01, None)] * n +   # beta must be positive
        [(1.0, 2.0)]   +       # gamma bounded to a realistic EPL range
        [(-1.0, 1.0)]          # rho bounded per Dixon-Coles validity constraint
    )

    # stage 2: numerical optimisation of the full Dixon-Coles log-likelihood
    print('Running Dixon-Coles numerical optimisation...')
    result = minimize(
        _dixon_coles_log_likelihood,
        initial_params,
        args=(df, teams),
        method='L-BFGS-B',
        bounds=bounds
    )

    if not result.success:
        print(f'Warning: Optimisation did not fully converge. Reason: {result.message}')

    # extract optimised parameters
    alpha_opt = result.x[:n]
    beta_opt = result.x[n:2 * n]
    gamma_opt = result.x[-2]
    rho_opt = result.x[-1]

    # post-convergence normalisation: scale all alpha values so their mean equals 1
    # this enforces the Dixon-Coles uniqueness constraint without restricting the optimiser
    alpha_mean = np.mean(alpha_opt)
    alpha_opt = alpha_opt / alpha_mean

    print(f'Optimisation complete. gamma={gamma_opt:.4f}, rho={rho_opt:.4f}')

    return {
        'attack':  {team: alpha_opt[i] for i, team in enumerate(teams)},
        'defence': {team: beta_opt[i]  for i, team in enumerate(teams)},
        'gamma':   float(gamma_opt),
        'rho':     float(rho_opt)
    }