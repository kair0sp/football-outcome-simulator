import pandas as pd
from datetime import datetime, timedelta, date
from main.services.data_service import load_match_data
import numpy as np
from scipy.optimize import minimize
from math import factorial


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
# w(t) = e^-ξt
# decay rate derived from t = 1095 days (3 years) and w(t) = 0.5 (half life)
# xi = -ln(w(t)) / t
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


def estimate_parameters(df, teams, initial_params=None):
    n = len(teams)

    if initial_params is not None:
        print('Using initial values from previous matchweek parameters...')
        params_init = initial_params
    else:
        # stage 1: get initial values from Maher's iterative scheme
        print('Running Maher iterative scheme for initial values...')
        alpha_init, beta_init = _maher_iterative_scheme(df, teams)

    # initial gamma: based on home effect parameter of 1.31 reported by
    # Dixon and Coles (1997) for Premier League data (Statistical Models paper, Table 4.1)
    # initial rho: small negative starting value consistent with Dixon-Coles findings
    # where rho = 0.143 was reported for the 2013/14 Premier League season (Statistical Models paper, Section 4.1.1)

        # build initial parameter vector: [alphas, betas, gamma, rho]
        params_init = np.concatenate([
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
        params_init,
        args=(df, teams),
        method='L-BFGS-B',
        bounds=bounds,
        options={'ftol': 1e-12, 'gtol': 1e-8, 'maxiter': 100000}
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
        'rho':     float(rho_opt),
        'raw_params': np.concatenate([alpha_opt, beta_opt, [gamma_opt], [rho_opt]])
    }



"""
PARAMETER VALIDATION
"""

def validate_parameters(params, teams):
    alpha = np.array([params['attack'][t]  for t in teams])
    beta  = np.array([params['defence'][t] for t in teams])
    gamma = params['gamma']
    rho   = params['rho']

    print('\n--- Parameter Validation Report ---')
    errors   = []
    warnings = []

    # alpha normalisation constraint (Dixon-Coles, Section 3.3)
    alpha_mean = np.mean(alpha)
    if not np.isclose(alpha_mean, 1.0, atol=1e-6):
        errors.append(f'Alpha mean = {alpha_mean:.8f} (expected 1.0). Normalisation failed.')
    else:
        print(f'[PASS] Alpha mean = {alpha_mean:.8f}')

    # checking that alpha and beta are both positive
    alpha_at_bound = [t for t, a in zip(teams, alpha) if a <= 0.011]
    beta_at_bound  = [t for t, b in zip(teams, beta)  if b <= 0.011]

    if any(alpha <= 0) or any(beta <= 0):
        errors.append('One or more alpha/beta values are non-positive. Model is invalid.')
    else:
        print(f'[PASS] All alpha and beta values are positive.')

    if alpha_at_bound:
        warnings.append(f'Alpha at lower bound for: {alpha_at_bound}. Limited data likely.')
    if beta_at_bound:
        warnings.append(f'Beta at lower bound for: {beta_at_bound}. Limited data likely.')

    # checking that gamma (home advantage) is a plausible value
    if not (1.0 <= gamma <= 2.0):
        errors.append(f'Gamma = {gamma:.4f} is outside the valid range (1.0, 2.0).')
    elif gamma < 1.05 or gamma > 1.6:
        warnings.append(f'Gamma = {gamma:.4f} is outside the typical EPL range (1.05, 1.6).')
    else:
        print(f'[PASS] Gamma = {gamma:.4f} (typical range: 1.05–1.60)')

    # checking that rho is a small non-zero value
    if not (-1.0 <= rho <= 1.0):
        errors.append(f'Rho = {rho:.4f} is outside the absolute valid range (-1.0, 1.0).')
    elif abs(rho) > 0.5:
        warnings.append(f'Rho = {rho:.4f} has an unusually large magnitude.')
    else:
        print(f'[PASS] Rho = {rho:.4f}')

    # checking that tau is positive for all scores under 2.5 goals
    tau_violations = []
    for i, home_team in enumerate(teams):
        for j, away_team in enumerate(teams):
            if home_team == away_team:
                continue
            lam = alpha[i] * beta[j] * gamma   # expected home goals
            mu  = alpha[j] * beta[i]   # expected away goals

            tau_checks = {
                '(0,0)': 1 - lam * mu * rho,
                '(0,1)': 1 + lam * rho,
                '(1,0)': 1 + mu  * rho,
                '(1,1)': 1 - rho,
            }

            for score, tau_val in tau_checks.items():
                if tau_val <= 0:
                    tau_violations.append(
                        f'{home_team} vs {away_team} | score {score} | tau = {tau_val:.6f}'
                    )

    if tau_violations:
        errors.append(
            f'Tau is non-positive for {len(tau_violations)} match/score combination(s). '
            f'First violation: {tau_violations[0]}'
        )
    else:
        print(f'[PASS] Tau is strictly positive for all team pairings and low-score cases.')

    # ranked attack and defence summary
    print('\nTop 5 by attack (alpha):')
    for t, a in sorted(zip(teams, alpha), key=lambda x: -x[1])[:5]:
        print(f'  {t:<25} alpha = {a:.4f}')

    print('Bottom 5 by attack (alpha):')
    for t, a in sorted(zip(teams, alpha), key=lambda x: x[1])[:5]:
        print(f'  {t:<25} alpha = {a:.4f}')

    print('\nTop 5 by defence (beta, lower = better):')
    for t, b in sorted(zip(teams, beta), key=lambda x: x[1])[:5]:
        print(f'  {t:<25} beta  = {b:.4f}')

    print('Bottom 5 by defence (beta, lower = better):')
    for t, b in sorted(zip(teams, beta), key=lambda x: -x[1])[:5]:
        print(f'  {t:<25} beta  = {b:.4f}')

    # final report
    if warnings:
        print('\nWarnings:')
        for w in warnings:
            print(f'  [WARN] {w}')

    if errors:
        print('\nErrors:')
        for e in errors:
            print(f'  [ERROR] {e}')
        raise ValueError(f'Parameter validation failed with {len(errors)} error(s). See above.')

    print('\n[OK] All parameter validation checks passed.')
    return True



"""
DYNAMIC MODELLING
"""

# returns an ordered list of (matchweeks and prediction_date) tuples for a given season
def get_matchweek_boundaries(df, season_name):
    season_df = df[df['season'] == season_name].copy()

    if season_df.empty:
        raise ValueError(f'No matches found for season: {season_name}')

    matchweeks = sorted(season_df['matchweek'].unique())

    boundaries = []
    for mw in matchweeks:
        mw_matches = season_df[season_df['matchweek'] == mw]
        first_match_date = mw_matches['match_date'].min()

        # prediction date is the day before the first match in this matchweek
        prediction_date = first_match_date - pd.Timedelta(days=1)

        boundaries.append((int(mw), prediction_date))
    
    boundaries = sorted(boundaries, key=lambda x: x[1])

    print(f'Season {season_name}: {len(boundaries)} matchweek boundaries generated.')
    return boundaries


DYNAMIC_MODEL_MIN_SEASON = 2003

# reduced from 5 to 2 after testing as a larger window caused parameters to stagnate across matchweeks due to the volume of historial data which overwhelmed new match results
# 2 seasons provides sufficient data for stable MLE convergence while remaining recent enough to reflect current team quality and league scoring rates
ROLLING_WINDOW_SEASONS = 2


def compute_dynamic_parameters(df, season_name):
    # enforce the season scope guard
    try:
        start_year = int(season_name.split('/')[0])
    except (ValueError, IndexError):
        raise ValueError(
            f'season_name must be in the format "YYYY/YY", got: {season_name}'
        )

    if start_year < DYNAMIC_MODEL_MIN_SEASON:
        raise ValueError(
            f'Dynamic modelling is only supported from 2003/04 onwards. '
            f'Requested season: {season_name}'
        )
    
    window_start_year = start_year - ROLLING_WINDOW_SEASONS
    all_start_years = df['start_year'].unique()
    valid_years = [y for y in all_start_years if y >= window_start_year and y <= start_year]
    df_window = df[df['start_year'].isin(valid_years)].copy()

    if df_window.empty:
        raise ValueError(
            f'No training data found within the {ROLLING_WINDOW_SEASONS}-season '
            f'rolling window before {season_name}.'
        )

    print(f'\n=== Computing dynamic parameters for {season_name} ===')
    print(f'Training window: {min(valid_years)}/{str(min(valid_years)+1)[2:]} '
          f'to {max(valid_years)}/{str(max(valid_years)+1)[2:]} '
          f'({len(valid_years)} seasons)')

    boundaries = get_matchweek_boundaries(df, season_name)

    snapshots = {}
    prev_raw_params = None

    season_teams = sorted(
        set(df[df['season'] == season_name]['home_team'].unique()) |
        set(df[df['season'] == season_name]['away_team'].unique())
    )

    for matchweek, prediction_date in boundaries:
        print(f'\n--- Matchweek {matchweek} | Prediction date: {prediction_date.date()} ---')

        weighted_df = calculate_time_decay_weights(df_window, prediction_date)

        if weighted_df.empty:
            print(f'Warning: No data available before {prediction_date.date()}. Skipping matchweek {matchweek}.')
            continue
        
        # collects every team that appears in the weighted training data for a particular matchweek
        all_teams = sorted(
            set(weighted_df['home_team'].unique()) |
            set(weighted_df['away_team'].unique())
        )

        n_params_expected = 2 * len(all_teams) + 2 # all alphas, betas and gamma and rho

        if prev_raw_params is None or len(prev_raw_params) != n_params_expected:
            params = estimate_parameters(weighted_df, all_teams)
        else:
            params = estimate_parameters(weighted_df, all_teams, initial_params=prev_raw_params)

        prev_raw_params = params['raw_params']
        
        # assign default parameters for any current season teams
        # missing from the training window (e.g. newly promoted sides)
        league_avg_alpha = np.mean(list(params['attack'].values()))
        league_avg_beta  = np.mean(list(params['defence'].values()))

        for team in season_teams:
            if team not in params['attack']:
                params['attack'][team]  = league_avg_alpha
                params['defence'][team] = league_avg_beta
                print(f'Info: {team} has no history in training window. Assigned league average parameters.')

        snapshots[matchweek] = {
            'season':          season_name,
            'prediction_date': prediction_date,
            'teams':           season_teams,
            'attack':          params['attack'],
            'defence':         params['defence'],
            'gamma':           params['gamma'],
            'rho':             params['rho'],
        }

    print(f'\n=== Dynamic parameter computation complete. {len(snapshots)} snapshots generated. ===')
    return snapshots


def get_parameters_for_matchweek(snapshots, matchweek):
    if matchweek not in snapshots:
        raise ValueError(f'No snapshot found for matchweek {matchweek}.')
    return snapshots[matchweek]



"""
SCORELINE PROBABILITY MATRIX
"""

# builds a normalised 11x11 scoreline probability matrix for a given match
# each cell (x, y) holds the probability of the home team scoring x goals and the away team scoring y goals
def scoreline_matrix(home_team, away_team, params):
    alpha = params['attack']
    beta  = params['defence']
    gamma = params['gamma']
    rho   = params['rho']

    if home_team not in alpha or away_team not in alpha:
        raise ValueError(f'Unknown team(s): {home_team}, {away_team}. Check parameter snapshot.')

    # expected goals for home and away team
    lam = alpha[home_team] * beta[away_team] * gamma
    mu  = alpha[away_team] * beta[home_team]

    matrix = np.zeros((11, 11))

    for x in range(11):
        for y in range(11):
            # joint poisson probability mass function for each scoreline
            # derived from Maher (1982) who modelled home and away goals as independent
            # poisson random variables, retained by Dixon and Coles (1997) in equation 3.2
            poisson_prob = (
                np.exp(-lam) * (lam ** x) / factorial(x) *
                np.exp(-mu)  * (mu  ** y) / factorial(y)
            )

            # dixon-coles tau correction for low scores
            if   x == 0 and y == 0:
                tau = 1 - (lam * mu * rho)
            elif x == 0 and y == 1:
                tau = 1 + (lam * rho)
            elif x == 1 and y == 0:
                tau = 1 + (mu  * rho)
            elif x == 1 and y == 1:
                tau = 1 - rho
            else:
                tau = 1.0

            matrix[x][y] = tau * poisson_prob

    # normalise so all 121 cells sum to 1
    total = matrix.sum()
    if total > 0:
        matrix = matrix / total

    return matrix


# derives home win, draw and away win probabilities from a normalised scoreline matrix
def get_outcome_probabilities(matrix):
    home_win = sum(matrix[x][y] for x in range(11) for y in range(11) if x > y)
    draw     = sum(matrix[x][y] for x in range(11) for y in range(11) if x == y)
    away_win = sum(matrix[x][y] for x in range(11) for y in range(11) if x < y)

    return {
        'home_win': float(home_win),
        'draw':     float(draw),
        'away_win': float(away_win)
    }


# function that returns the scoreline matrix, outcome probabilities, and most likely scoreline
def predict_match(home_team, away_team, params):
    matrix = scoreline_matrix(home_team, away_team, params)
    outcome_probs = get_outcome_probabilities(matrix)

    # find the most likely scoreline (cell with highest probability)
    max_index = np.unravel_index(np.argmax(matrix), matrix.shape)
    most_likely_scoreline = {
        'home_goals': int(max_index[0]),
        'away_goals': int(max_index[1]),
        'probability': float(matrix[max_index])
    }

    return {
        'home_team':             home_team,
        'away_team':             away_team,
        'scoreline_matrix':      matrix,
        'outcome_probabilities': outcome_probs,
        'most_likely_scoreline': most_likely_scoreline
    }