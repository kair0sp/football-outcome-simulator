import numpy as np
from main.services.statistical_model import scoreline_matrix
from main.services.calibration import blend_probabilities
from main.services.ml_models import get_ml_probabilities


"""
MONTE CARLO SIMULATION ENGINE
"""



# builds a flat array of 121 scoreline probabilities from a normalised 11x11 matrix,
# and a matching array of (home_goals, away_goals) index pairs used for sampling
def _build_sampling_distribution(matrix):
    probs  = matrix.flatten()
    coords = [(x, y) for x in range(11) for y in range(11)]
    return probs, coords


# draws a single scoreline from the probability distribution defined by the matrix
def _sample_scoreline(probs, coords):
    idx = np.random.choice(len(coords), p=probs)
    return coords[idx]   # returns (home_goals, away_goals)


def _calibrate_matrix(matrix, home_team, away_team, match_features, apply_draw_correction=True):
    # compute raw outcome probabilities from the scoreline matrix
    raw_home = sum(matrix[x][y] for x in range(11) for y in range(11) if x > y)
    raw_draw = sum(matrix[x][y] for x in range(11) for y in range(11) if x == y)
    raw_away = sum(matrix[x][y] for x in range(11) for y in range(11) if x < y)

    poisson_probs = {'home': raw_home, 'draw': raw_draw, 'away': raw_away}

    try:
        lr_proba, rf_proba = get_ml_probabilities(home_team, away_team, match_features)
        lr_probs = {'home': lr_proba[0], 'draw': lr_proba[1], 'away': lr_proba[2]}
        rf_probs = {'home': rf_proba[0], 'draw': rf_proba[1], 'away': rf_proba[2]}
        calibrated = blend_probabilities(poisson_probs, lr_probs, rf_probs, apply_draw_correction=apply_draw_correction)
    except Exception:
        # fall back to raw matrix if calibration fails
        return matrix

    scaled = np.zeros((11, 11))
    for x in range(11):
        for y in range(11):
            if x > y and raw_home > 0:
                scaled[x][y] = matrix[x][y] * (calibrated['home'] / raw_home)
            elif x == y and raw_draw > 0:
                scaled[x][y] = matrix[x][y] * (calibrated['draw'] / raw_draw)
            elif x < y and raw_away > 0:
                scaled[x][y] = matrix[x][y] * (calibrated['away'] / raw_away)

    total = scaled.sum()
    if total > 0:
        scaled = scaled / total

    return scaled


# merges two separate params dicts for a cross-season match simulation as user may choose to simulate a match
# between 2 teams from different seasons
# rho is averaged across both seasons as a middle ground
def _build_cross_season_params(home_team, away_team, home_params, away_params):
    return {
        'attack': {
            home_team: home_params['attack'][home_team],
            away_team: away_params['attack'][away_team],
        },
        'defence': {
            home_team: home_params['defence'][home_team],
            away_team: away_params['defence'][away_team],
        },
        'gamma': home_params['gamma'],
        'rho':   (home_params['rho'] + away_params['rho']) / 2,
    }



"""
MATCH SIMULATION
"""

# simulates a single fixture between 2 teams n amount of times
def match_simulation(home_team, away_team, params, n_simulations, away_params=None, match_features=None):
    if n_simulations < 1:
        raise ValueError(f'n_simulations must be at least 1, got {n_simulations}.')

    # merges the two params dicts before building the matrix for cross season matches
    if away_params is not None:
        merged_params = _build_cross_season_params(home_team, away_team, params, away_params)
    else:
        merged_params = params

    # builds the scoreline probability matrix once
    matrix = scoreline_matrix(home_team, away_team, merged_params)

    if match_features is not None:
        matrix = _calibrate_matrix(matrix, home_team, away_team, match_features)

    probs, coords = _build_sampling_distribution(matrix)

    home_wins = 0
    draws     = 0
    away_wins = 0
    total_home_goals = 0
    total_away_goals = 0
    home_clean_sheets = 0
    away_clean_sheets = 0
    goal_matrix = np.zeros((11, 11), dtype=int)
    scorelines  = []

    for _ in range(n_simulations):
        hg, ag = _sample_scoreline(probs, coords)

        scorelines.append((hg, ag))
        goal_matrix[hg][ag] += 1
        total_home_goals += hg
        total_away_goals += ag

        if hg > ag:
            home_wins += 1
        elif hg == ag:
            draws += 1
        else:
            away_wins += 1

        if ag == 0:
            home_clean_sheets += 1
        if hg == 0:
            away_clean_sheets += 1

    return {
        'home_team':            home_team,
        'away_team':            away_team,
        'n_simulations':        n_simulations,
        'home_wins':            home_wins,
        'draws':                draws,
        'away_wins':            away_wins,
        'home_win_pct':         round(home_wins / n_simulations * 100, 2),
        'draw_pct':             round(draws     / n_simulations * 100, 2),
        'away_win_pct':         round(away_wins / n_simulations * 100, 2),
        'avg_home_goals':       round(total_home_goals / n_simulations, 3),
        'avg_away_goals':       round(total_away_goals / n_simulations, 3),
        'home_clean_sheet_pct': round(home_clean_sheets / n_simulations * 100, 2),
        'away_clean_sheet_pct': round(away_clean_sheets / n_simulations * 100, 2),
        'goal_matrix':          goal_matrix,
        'scorelines':           scorelines,
    }



"""
SEASON SIMULATION
"""


ECL_INTRODUCTION_YEAR = 2021


# initialises per team accumulator dictionary
def _init_accumulators(teams, n_teams):
    return {
        'title':        {t: 0 for t in teams},
        'ucl':          {t: 0 for t in teams},
        'el':           {t: 0 for t in teams},
        'ecl':          {t: 0 for t in teams},
        'relegated':    {t: 0 for t in teams},
        'total_pts':    {t: 0 for t in teams},
        'total_gf':     {t: 0 for t in teams},
        'total_ga':     {t: 0 for t in teams},
        'total_wins':   {t: 0 for t in teams},
        'total_draws':  {t: 0 for t in teams},
        'total_losses': {t: 0 for t in teams},
        'positions':    {t: {pos: 0 for pos in range(1, n_teams + 1)} for t in teams},
    }


def _update_accumulators(acc, sorted_table, pts, gf, ga, wins, draws, losses, ecl_eligible, n_teams):
    for pos, team in enumerate(sorted_table):
        rank = pos + 1
        if rank == 1:
            acc['title'][team] += 1
        if rank <= 4:
            acc['ucl'][team] += 1
        elif rank <= 6:
            acc['el'][team] += 1
        elif rank == 7 and ecl_eligible:
            acc['ecl'][team] += 1
        if rank > n_teams - 3:
            acc['relegated'][team] += 1
        acc['positions'][team][rank] += 1

    for t in sorted_table:
        acc['total_pts'][t]    += pts[t]
        acc['total_gf'][t]     += gf[t]
        acc['total_ga'][t]     += ga[t]
        acc['total_wins'][t]   += wins[t]
        acc['total_draws'][t]  += draws[t]
        acc['total_losses'][t] += losses[t]


# simulates an entire season n amount of times
def season_simulation(season_fixtures, snapshots, n_simulations, season_start_year, points_deductions=None):
    if n_simulations < 1:
        raise ValueError(f'n_simulations must be at least 1, got {n_simulations}.')

    if not season_fixtures:
        raise ValueError('season_fixtures is empty. Cannot simulate a season with no fixtures.')

    teams = sorted(set(
        f['home_team'] for f in season_fixtures
    ) | set(
        f['away_team'] for f in season_fixtures
    ))

    n_teams = len(teams)

    # pre computes scoreline distributions
    # model is dynamic so each matchweek has its own parameters so distributions are matchweek specific
    fixture_distributions = {}
    available_matchweeks = sorted(snapshots.keys())
    for fixture in season_fixtures:
        ht = fixture['home_team']
        at = fixture['away_team']
        mw = fixture['matchweek']
        key = (mw, ht, at)
        if key not in fixture_distributions:
            # find the most recent snapshot available before current matchweek
            valid = [m for m in available_matchweeks if m <= mw]
            if not valid:
                snapshot_mw = available_matchweeks[0]
            else:
                snapshot_mw = valid[-1]
            snapshot_params = snapshots[snapshot_mw]
            matrix = scoreline_matrix(ht, at, snapshot_params)
            
            probs, coords = _build_sampling_distribution(matrix)
            fixture_distributions[key] = (probs, coords)

    # outcomes im tracking for each team
    ecl_eligible    = season_start_year >= ECL_INTRODUCTION_YEAR
    acc             = _init_accumulators(teams, n_teams)
    points_distribution = {t: [] for t in teams}

    # store each simulation's final sorted table for returning the last run
    last_final_table = None

    for _ in range(n_simulations):

        # initialise per-simulation standings
        pts = {t: 0 for t in teams}
        gf  = {t: 0 for t in teams}
        ga  = {t: 0 for t in teams}
        wins   = {t: 0 for t in teams}
        draws  = {t: 0 for t in teams}
        losses = {t: 0 for t in teams}

        # apply points deductions at the start of each simulated season
        if points_deductions:
            for team, deduction in points_deductions.items():
                if team in pts:
                    pts[team] -= int(deduction)

        # simulate every fixture
        for fixture in season_fixtures:
            ht = fixture['home_team']
            at = fixture['away_team']
            mw = fixture['matchweek']
            key = (mw, ht, at)
            probs, coords = fixture_distributions[key]

            hg, ag = _sample_scoreline(probs, coords)

            gf[ht] += hg
            ga[ht] += ag
            gf[at] += ag
            ga[at] += hg

            if hg > ag:
                pts[ht] += 3
                wins[ht]   += 1
                losses[at] += 1
            elif hg == ag:
                pts[ht] += 1
                pts[at] += 1
                draws[ht] += 1
                draws[at] += 1
            else:
                pts[at] += 3
                wins[at]   += 1
                losses[ht] += 1

        # sort the final table: points desc, then goal difference desc, then goals for desc
        # this matches the official Premier League tiebreaker ordering
        sorted_table = sorted(
            teams,
            key=lambda t: (pts[t], gf[t] - ga[t], gf[t]),
            reverse=True
        )

        # record the final table for this simulation
        last_final_table = [
            {
                'team':           t,
                'position':       pos + 1,
                'played':         len([f for f in season_fixtures if f['home_team'] == t or f['away_team'] == t]),
                'wins':           wins[t],
                'draws':          draws[t],
                'losses':         losses[t],
                'goals_for':      gf[t],
                'goals_against':  ga[t],
                'goal_difference': gf[t] - ga[t],
                'points':         pts[t],
            }
            for pos, t in enumerate(sorted_table)
        ]

        _update_accumulators(acc, sorted_table, pts, gf, ga, wins, draws, losses, ecl_eligible, n_teams)

        for t in teams:
            points_distribution[t].append(pts[t])

    # build average table sorted by average points descending
    avg_table = sorted(
        [
            {
                'team':                t,
                'avg_points':          round(acc['total_pts'][t]    / n_simulations, 2),
                'avg_goals_for':       round(acc['total_gf'][t]     / n_simulations, 2),
                'avg_goals_against':   round(acc['total_ga'][t]     / n_simulations, 2),
                'avg_goal_difference': round((acc['total_gf'][t] - acc['total_ga'][t]) / n_simulations, 2),
                'avg_wins':            round(acc['total_wins'][t]   / n_simulations, 2),
                'avg_draws':           round(acc['total_draws'][t]  / n_simulations, 2),
                'avg_losses':          round(acc['total_losses'][t] / n_simulations, 2),
            }
            for t in teams
        ],
        key=lambda row: row['avg_points'],
        reverse=True
    )

    probabilities = {
        t: {
            'title_pct':     round(acc['title'][t]     / n_simulations * 100, 2),
            'ucl_pct':       round(acc['ucl'][t]       / n_simulations * 100, 2),
            'el_pct':        round(acc['el'][t]        / n_simulations * 100, 2),
            'ecl_pct':       round(acc['ecl'][t]       / n_simulations * 100, 2),
            'relegated_pct': round(acc['relegated'][t] / n_simulations * 100, 2),
        }
        for t in teams
    }

    return {
        'n_simulations':       n_simulations,
        'final_table':         last_final_table,
        'avg_table':           avg_table,
        'probabilities':       probabilities,
        'points_distribution': points_distribution,
        'position_matrix': {
            t: {
                pos: round(acc['positions'][t][pos] / n_simulations * 100, 2)
                for pos in range(1, n_teams + 1)
            }
            for t in teams
        }
    }