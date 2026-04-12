import numpy as np
from main.services.statistical_model import scoreline_matrix
from main.services.simulation_engine import (
    _build_sampling_distribution, _sample_scoreline, ECL_INTRODUCTION_YEAR, _init_accumulators, _update_accumulators,
    )


STREAK_CHARS = {
    'winning': 'W',
    'drawing': 'D',
    'losing':  'L',
}

VALID_OPERATORS = {'exact', 'over', 'under', 'range'}

# valid record types for team_record and multi_team_record scenarios
VALID_RECORDS = {'wins', 'draws', 'losses'}

# shared coords array mapping flat index 0-120 to (home_goals, away_goals)
# built once at module level as it is identical for every fixture
_COORDS_ARRAY = np.array([(x, y) for x in range(11) for y in range(11)], dtype=np.int32)


"""
SHARED HELPERS
"""


# extracts teams and pre-computes per-fixture scoreline distributions
def _prepare_simulation(season_fixtures, snapshots):
    teams = sorted(
        set(f['home_team'] for f in season_fixtures) |
        set(f['away_team'] for f in season_fixtures)
    )

    available_matchweeks = sorted(snapshots.keys())
    fixture_distributions = {}

    for fixture in season_fixtures:
        ht  = fixture['home_team']
        at  = fixture['away_team']
        mw  = fixture['matchweek']
        key = (mw, ht, at)
        if key not in fixture_distributions:
            valid       = [m for m in available_matchweeks if m <= mw]
            snapshot_mw = valid[-1] if valid else available_matchweeks[0]
            matrix      = scoreline_matrix(ht, at, snapshots[snapshot_mw])
            probs, coords = _build_sampling_distribution(matrix)
            fixture_distributions[key] = (probs, coords)

    return teams, fixture_distributions


# evaluates a numeric value against an operator and threshold
def _check_numeric_condition(value, operator, threshold, threshold2=None):
    if operator == 'exact':
        return value == threshold
    if operator == 'over':
        return value > threshold
    if operator == 'under':
        return value < threshold
    if operator == 'range':
        return threshold <= value <= threshold2
    raise ValueError(f'unknown operator: {operator}')


# returns true if the result sequence contains a consecutive run of at least the given length
def _has_streak(results, streak_char, length):
    count = 0
    for r in results:
        if r == streak_char:
            count += 1
            if count >= length:
                return True
        else:
            count = 0
    return False


# builds a sorted league table in the required column order from raw accumulators
def _build_table_rows(teams, pts, gf, ga, wins, draws, losses):
    sorted_teams = sorted(
        teams,
        key=lambda t: (pts[t], gf[t] - ga[t], gf[t]),
        reverse=True
    )
    return [
        {
            'position': pos + 1,
            'team':     t,
            'mp':       wins[t] + draws[t] + losses[t],
            'wins':     wins[t],
            'draws':    draws[t],
            'losses':   losses[t],
            'gf':       gf[t],
            'ga':       ga[t],
            'gd':       gf[t] - ga[t],
            'points':   pts[t],
        }
        for pos, t in enumerate(sorted_teams)
    ]



# initialises per simulation accumulators and tracks league table stats for if the user
# wants to start the simulation mid season
def _init_standings(teams, seed_standings=None):
    if seed_standings:
        return (
            {t: seed_standings.get(t, {}).get('pts', 0)    for t in teams},
            {t: seed_standings.get(t, {}).get('gf', 0)     for t in teams},
            {t: seed_standings.get(t, {}).get('ga', 0)     for t in teams},
            {t: seed_standings.get(t, {}).get('wins', 0)   for t in teams},
            {t: seed_standings.get(t, {}).get('draws', 0)  for t in teams},
            {t: seed_standings.get(t, {}).get('losses', 0) for t in teams},
        )
    return (
        {t: 0 for t in teams},
        {t: 0 for t in teams},
        {t: 0 for t in teams},
        {t: 0 for t in teams},
        {t: 0 for t in teams},
        {t: 0 for t in teams},
    )


# used to apply points deductions to a team chosen by the user
def _apply_points_deductions(pts, points_deductions):
    if points_deductions:
        for team, deduction in points_deductions.items():
            if team in pts:
                pts[team] -= int(deduction)


"""
PROBABILITY EXPLORER
"""


# runs n seasons and collects per-team raw data for the probability explorer
def _run_batch(teams, season_fixtures, fixture_distributions, n, points_deductions=None, seed_standings=None):
    raw = {
        t: {
            'positions':     [],
            'goals_for':     [],
            'goals_against': [],
            'points':        [],
            'results':       [],
        }
        for t in teams
    }

    for _ in range(n):
        # uses real league standings from the matchweek the user chooses
        pts, gf, ga, _, _, _ = _init_standings(teams, seed_standings)
        result_seq = {t: [] for t in teams}

        _apply_points_deductions(pts, points_deductions)

        for fixture in season_fixtures:
            ht  = fixture['home_team']
            at  = fixture['away_team']
            mw  = fixture['matchweek']
            key = (mw, ht, at)
            probs, coords = fixture_distributions[key]
            hg, ag = _sample_scoreline(probs, coords)

            gf[ht] += hg
            ga[ht] += ag
            gf[at] += ag
            ga[at] += hg

            if hg > ag:
                pts[ht] += 3
                result_seq[ht].append('W')
                result_seq[at].append('L')
            elif hg == ag:
                pts[ht] += 1
                pts[at] += 1
                result_seq[ht].append('D')
                result_seq[at].append('D')
            else:
                pts[at] += 3
                result_seq[at].append('W')
                result_seq[ht].append('L')

        # sort by points, then goal difference, then goals for (official pl tiebreakers)
        sorted_table = sorted(
            teams,
            key=lambda t: (pts[t], gf[t] - ga[t], gf[t]),
            reverse=True
        )
        positions = {t: pos + 1 for pos, t in enumerate(sorted_table)}

        for t in teams:
            raw[t]['positions'].append(positions[t])
            raw[t]['goals_for'].append(gf[t])
            raw[t]['goals_against'].append(ga[t])
            raw[t]['points'].append(pts[t])
            raw[t]['results'].append(result_seq[t])

    return raw


# evaluates the condition against a batch of raw data and adds hits to the running counts
def _accumulate_counts(counts, batch_raw, teams, scenario_type, scenario_params):
    for t in teams:
        if scenario_type == 'position':
            pos_min = scenario_params['position_min']
            pos_max = scenario_params['position_max']
            counts[t] += sum(
                1 for pos in batch_raw[t]['positions']
                if pos_min <= pos <= pos_max
            )

        elif scenario_type == 'goals':
            goal_type  = scenario_params['goal_type']
            operator   = scenario_params['operator']
            threshold  = scenario_params['threshold']
            threshold2 = scenario_params.get('threshold2')
            data_key   = 'goals_for' if goal_type == 'scored' else 'goals_against'
            counts[t] += sum(
                1 for v in batch_raw[t][data_key]
                if _check_numeric_condition(v, operator, threshold, threshold2)
            )

        elif scenario_type == 'points':
            operator   = scenario_params['operator']
            threshold  = scenario_params['threshold']
            threshold2 = scenario_params.get('threshold2')
            counts[t] += sum(
                1 for v in batch_raw[t]['points']
                if _check_numeric_condition(v, operator, threshold, threshold2)
            )

        elif scenario_type == 'streak':
            streak_type   = scenario_params['streak_type']
            streak_length = scenario_params['streak_length']
            streak_char   = STREAK_CHARS[streak_type]
            counts[t] += sum(
                1 for results in batch_raw[t]['results']
                if _has_streak(results, streak_char, streak_length)
            )


# converts running counts into a sorted results table with percentages
def _build_result_table(teams, counts, completed):
    rows = [
        {
            'team':       t,
            'count':      counts[t],
            'percentage': round(counts[t] / completed * 100, 2) if completed > 0 else 0.0,
        }
        for t in teams
    ]
    return sorted(rows, key=lambda r: r['count'], reverse=True)


# validates probability explorer scenario parameters before simulation
def validate_scenario_params(scenario_type, scenario_params):
    if scenario_type == 'position':
        pos_min = scenario_params.get('position_min')
        pos_max = scenario_params.get('position_max')
        if pos_min is None or pos_max is None:
            raise ValueError('position_min and position_max are required.')
        if not (1 <= pos_min <= pos_max <= 20):
            raise ValueError('Positions must satisfy 1 <= position_min <= position_max <= 20.')

    elif scenario_type == 'goals':
        if scenario_params.get('goal_type') not in ('scored', 'conceded'):
            raise ValueError("goal_type must be 'scored' or 'conceded'.")
        if scenario_params.get('operator') not in VALID_OPERATORS:
            raise ValueError(f"operator must be one of {VALID_OPERATORS}.")
        if scenario_params.get('operator') == 'range' and scenario_params.get('threshold2') is None:
            raise ValueError("threshold2 is required when operator is 'range'.")

    elif scenario_type == 'points':
        if scenario_params.get('operator') not in VALID_OPERATORS:
            raise ValueError(f"operator must be one of {VALID_OPERATORS}.")
        if scenario_params.get('operator') == 'range' and scenario_params.get('threshold2') is None:
            raise ValueError("threshold2 is required when operator is 'range'.")

    elif scenario_type == 'streak':
        if scenario_params.get('streak_type') not in STREAK_CHARS:
            raise ValueError(f"streak_type must be one of {list(STREAK_CHARS.keys())}.")
        if scenario_params.get('streak_length', 0) < 2:
            raise ValueError('streak_length must be at least 2.')

    else:
        raise ValueError(f"unknown scenario_type: '{scenario_type}'.")


# runs n simulations in batches and yields a live results table after each batch
def stream_scenario(season_fixtures, snapshots, n_simulations, scenario_type, scenario_params, points_deductions=None, seed_standings=None):
    validate_scenario_params(scenario_type, scenario_params)

    teams, fixture_distributions = _prepare_simulation(season_fixtures, snapshots)
    counts     = {t: 0 for t in teams}
    completed  = 0
    batch_size = max(100, n_simulations // 25)

    while completed < n_simulations:
        current_batch = min(batch_size, n_simulations - completed)
        batch_raw     = _run_batch(teams, season_fixtures, fixture_distributions, current_batch, points_deductions, seed_standings)
        _accumulate_counts(counts, batch_raw, teams, scenario_type, scenario_params)
        completed    += current_batch
        partial_table = _build_result_table(teams, counts, completed)
        yield completed, partial_table


# convenience wrappers for non streaming use
def run_position_scenario(season_fixtures, snapshots, n_simulations, position_min, position_max, points_deductions=None):
    scenario_params = {'position_min': position_min, 'position_max': position_max}
    table = []
    for _, table in stream_scenario(season_fixtures, snapshots, n_simulations, 'position', scenario_params, points_deductions):
        pass
    return table


def run_goals_scenario(season_fixtures, snapshots, n_simulations, goal_type, operator, threshold, threshold2=None, points_deductions=None):
    scenario_params = {'goal_type': goal_type, 'operator': operator, 'threshold': threshold, 'threshold2': threshold2}
    table = []
    for _, table in stream_scenario(season_fixtures, snapshots, n_simulations, 'goals', scenario_params, points_deductions):
        pass
    return table


def run_points_scenario(season_fixtures, snapshots, n_simulations, operator, threshold, threshold2=None, points_deductions=None):
    scenario_params = {'operator': operator, 'threshold': threshold, 'threshold2': threshold2}
    table = []
    for _, table in stream_scenario(season_fixtures, snapshots, n_simulations, 'points', scenario_params, points_deductions):
        pass
    return table


def run_streak_scenario(season_fixtures, snapshots, n_simulations, streak_type, streak_length, points_deductions=None):
    scenario_params = {'streak_type': streak_type, 'streak_length': streak_length}
    table = []
    for _, table in stream_scenario(season_fixtures, snapshots, n_simulations, 'streak', scenario_params, points_deductions):
        pass
    return table


"""
SCENARIO EXPLORER
"""


# builds ordered fixture list and cumulative probability matrix for vectorised sampling
# fixtures are sorted by matchweek and the prob matrix rows match that order
def _prepare_vectorised_fixtures(season_fixtures, snapshots):
    teams = sorted(
        set(f['home_team'] for f in season_fixtures) |
        set(f['away_team'] for f in season_fixtures)
    )

    available_matchweeks = sorted(snapshots.keys())
    ordered_fixtures     = sorted(season_fixtures, key=lambda f: f['matchweek'])
    n_fixtures           = len(ordered_fixtures)

    # build (n_fixtures, 121) cumulative probability matrix
    # each row is the cumsum of the flat scoreline distribution for that fixture
    prob_matrix = np.zeros((n_fixtures, 121))
    for i, fixture in enumerate(ordered_fixtures):
        ht  = fixture['home_team']
        at  = fixture['away_team']
        mw  = fixture['matchweek']
        valid       = [m for m in available_matchweeks if m <= mw]
        snapshot_mw = valid[-1] if valid else available_matchweeks[0]
        matrix      = scoreline_matrix(ht, at, snapshots[snapshot_mw])
        prob_matrix[i] = matrix.flatten()

    # cumsum computed once upfront so per-simulation sampling is a single numpy operation
    cum_prob_matrix = np.cumsum(prob_matrix, axis=1)
    # guard against floating point drift so the last column is exactly 1.0
    cum_prob_matrix[:, -1] = 1.0

    # precompute total games per team for early termination checks
    games_per_team = {t: 0 for t in teams}
    for f in ordered_fixtures:
        games_per_team[f['home_team']] += 1
        games_per_team[f['away_team']] += 1

    matchweeks = sorted(set(f['matchweek'] for f in ordered_fixtures))

    return teams, ordered_fixtures, cum_prob_matrix, matchweeks, games_per_team


# returns true if the record condition is still achievable given current count and remaining games
# used to detect impossibility mid-season to exit the simulation early and make simulations more efficient
def _can_still_meet_record_condition(current, remaining, operator, threshold, threshold2=None):
    if operator == 'exact':
        # impossible if already exceeded threshold, or cant reach it even if the team wins every remaining game
        return current <= threshold and current + remaining >= threshold
    if operator == 'over':
        # impossible if cant exceed threshold even winning every remaining game
        return current + remaining > threshold
    if operator == 'under':
        # impossible once current count has already reached or exceeded threshold
        return current < threshold
    if operator == 'range':
        # impossible if already exceeded upper bound, or cant reach lower bound
        return current <= threshold2 and current + remaining >= threshold
    return True


# returns true if the condition the user specified is satisfied for a completed simulation
def _check_first_occurrence_condition(scenario_type, scenario_params, final_table, wins, draws, losses, n_teams, pts=None, gf=None, ga=None):
    record_map = {'wins': wins, 'draws': draws, 'losses': losses}

    if scenario_type == 'team_record':
        team = scenario_params['team']
        data = record_map[scenario_params['record']]
        return _check_numeric_condition(
            data[team],
            scenario_params['operator'],
            scenario_params['threshold'],
            scenario_params.get('threshold2')
        )

    elif scenario_type == 'multi_team_record':
        data = record_map[scenario_params['record']]
        return all(
            _check_numeric_condition(
                data[t],
                scenario_params['operator'],
                scenario_params['threshold'],
                scenario_params.get('threshold2')
            )
            for t in scenario_params['teams']
        )

    elif scenario_type == 'relegation':
        relegated = {row['team'] for row in final_table if row['position'] > n_teams - 3}
        return all(t in relegated for t in scenario_params['teams'])

    elif scenario_type == 'invincible':
        return losses[scenario_params['team']] == 0
    
    elif scenario_type == 'team_points':
        return _check_numeric_condition(
            pts[scenario_params['team']],
            scenario_params['operator'],
            scenario_params['threshold'],
            scenario_params.get('threshold2')
    )

    elif scenario_type == 'team_goals':
        data = gf if scenario_params['goal_type'] == 'scored' else ga
        return _check_numeric_condition(
            data[scenario_params['team']],
            scenario_params['operator'],
            scenario_params['threshold'],
                scenario_params.get('threshold2')
    )

    return False


# checks if the scenario condition is already satisfied by the seed standings alone
def check_condition_already_met(scenario_type, scenario_params, seed_standings, n_teams):
    if not seed_standings:
        return False

    teams = list(seed_standings.keys())
    pts    = {t: seed_standings[t]['pts']    for t in teams}
    gf     = {t: seed_standings[t]['gf']     for t in teams}
    ga     = {t: seed_standings[t]['ga']     for t in teams}
    wins   = {t: seed_standings[t]['wins']   for t in teams}
    draws  = {t: seed_standings[t]['draws']  for t in teams}
    losses = {t: seed_standings[t]['losses'] for t in teams}

    sorted_teams = sorted(
        teams,
        key=lambda t: (pts[t], gf[t] - ga[t], gf[t]),
        reverse=True
    )
    final_table = [
        {'team': t, 'position': pos + 1}
        for pos, t in enumerate(sorted_teams)
    ]

    try:
        return _check_first_occurrence_condition(
            scenario_type, scenario_params, final_table,
            wins, draws, losses, n_teams, pts=pts, gf=gf, ga=ga
        )
    except (KeyError, TypeError):
        return False
    

# checks if a condition is impossible to meet given the current league standings
# simulation will not occur if condition is impossible
def check_condition_impossible(scenario_type, scenario_params, seed_standings, remaining_fixtures):
    if not seed_standings:
        return False

    # compute max remaining games per team from remaining fixtures
    games_left = {}
    if remaining_fixtures:
        for f in remaining_fixtures:
            games_left[f['home_team']] = games_left.get(f['home_team'], 0) + 1
            games_left[f['away_team']] = games_left.get(f['away_team'], 0) + 1

    if scenario_type == 'team_points':
        team    = scenario_params['team']
        current = seed_standings.get(team, {}).get('pts', 0)
        # max points achievable: current + 3 per remaining game
        remaining = games_left.get(team, 0)
        op        = scenario_params['operator']
        threshold = scenario_params['threshold']
        if op == 'under':
            return current >= threshold
        if op == 'exact':
            return current > threshold
        if op == 'over':
            return current + remaining * 3 <= threshold

    elif scenario_type == 'team_goals':
        team      = scenario_params['team']
        data_key  = 'gf' if scenario_params['goal_type'] == 'scored' else 'ga'
        current   = seed_standings.get(team, {}).get(data_key, 0)
        op        = scenario_params['operator']
        threshold = scenario_params['threshold']
        if op == 'under':
            return current >= threshold
        if op == 'exact':
            return current > threshold
        if op == 'over':
            # max goals: use a generous upper bound of 10 per remaining game
            return current + games_left.get(team, 0) * 10 <= threshold

    elif scenario_type == 'team_record':
        team      = scenario_params['team']
        data_key  = scenario_params['record']
        current   = seed_standings.get(team, {}).get(data_key, 0)
        op        = scenario_params['operator']
        threshold = scenario_params['threshold']
        if op == 'under':
            return current >= threshold
        if op == 'exact':
            return current > threshold
        if op == 'over':
            return current + games_left.get(team, 0) <= threshold

    elif scenario_type == 'multi_team_record':
        data_key  = scenario_params['record']
        op        = scenario_params['operator']
        threshold = scenario_params['threshold']
        if op == 'under' or op == 'exact':
            return any(
                seed_standings.get(t, {}).get(data_key, 0) >= threshold
                for t in scenario_params['teams']
            )
        if op == 'over':
            return any(
                seed_standings.get(t, {}).get(data_key, 0) + games_left.get(t, 0) <= threshold
                for t in scenario_params['teams']
            )

    return False


# validates scenario explorer condition parameters before simulation
def validate_first_occurrence_params(scenario_type, scenario_params):
    if scenario_type == 'team_record':
        if not scenario_params.get('team'):
            raise ValueError('team is required.')
        if scenario_params.get('record') not in VALID_RECORDS:
            raise ValueError(f"record must be one of {VALID_RECORDS}.")
        if scenario_params.get('operator') not in VALID_OPERATORS:
            raise ValueError(f"operator must be one of {VALID_OPERATORS}.")
        if scenario_params.get('operator') == 'range' and scenario_params.get('threshold2') is None:
            raise ValueError("threshold2 is required when operator is 'range'.")

    elif scenario_type == 'multi_team_record':
        teams = scenario_params.get('teams', [])
        if not teams:
            raise ValueError('at least one team must be selected.')
        if scenario_params.get('record') not in VALID_RECORDS:
            raise ValueError(f"record must be one of {VALID_RECORDS}.")
        if scenario_params.get('operator') not in VALID_OPERATORS:
            raise ValueError(f"operator must be one of {VALID_OPERATORS}.")
        if scenario_params.get('operator') == 'range' and scenario_params.get('threshold2') is None:
            raise ValueError("threshold2 is required when operator is 'range'.")

    elif scenario_type == 'relegation':
        teams = scenario_params.get('teams', [])
        if not (1 <= len(teams) <= 3):
            raise ValueError('between 1 and 3 teams must be selected for relegation.')

    elif scenario_type == 'invincible':
        if not scenario_params.get('team'):
            raise ValueError('team is required.')
    
    elif scenario_type == 'team_points':
        if not scenario_params.get('team'):
            raise ValueError('team is required.')
        if scenario_params.get('operator') not in VALID_OPERATORS:
            raise ValueError(f"operator must be one of {VALID_OPERATORS}.")
        if scenario_params.get('operator') == 'range' and scenario_params.get('threshold2') is None:
            raise ValueError("threshold2 is required when operator is 'range'.")

    elif scenario_type == 'team_goals':
        if not scenario_params.get('team'):
            raise ValueError('team is required.')
        if scenario_params.get('goal_type') not in ('scored', 'conceded'):
            raise ValueError("goal_type must be 'scored' or 'conceded'.")
        if scenario_params.get('operator') not in VALID_OPERATORS:
            raise ValueError(f"operator must be one of {VALID_OPERATORS}.")
        if scenario_params.get('operator') == 'range' and scenario_params.get('threshold2') is None:
            raise ValueError("threshold2 is required when operator is 'range'.")

    else:
        raise ValueError(f"unknown scenario_type: '{scenario_type}'.")


# runs simulations one at a time and yields the first season where the condition is met
def stream_first_occurrence(season_fixtures, snapshots, scenario_type, scenario_params, max_simulations=100_000, points_deductions=None, seed_standings=None):
    validate_first_occurrence_params(scenario_type, scenario_params)

    teams, ordered_fixtures, cum_prob_matrix, matchweeks, games_per_team = \
        _prepare_vectorised_fixtures(season_fixtures, snapshots)

    n_teams    = len(teams)
    n_fixtures = len(ordered_fixtures)

    # group ordered fixture indices by matchweek for snapshot building
    mw_fixture_indices = {}
    for i, f in enumerate(ordered_fixtures):
        mw = f['matchweek']
        if mw not in mw_fixture_indices:
            mw_fixture_indices[mw] = []
        mw_fixture_indices[mw].append(i)

    # extract early termination parameters once outside the loop
    early_term_type = None
    if scenario_type == 'invincible':
        early_term_type  = 'invincible'
        inv_team         = scenario_params['team']
    elif scenario_type in ('team_record', 'multi_team_record', 'team_points', 'team_goals'):
        early_term_type  = 'record'
        record_operator   = scenario_params['operator']
        record_threshold  = scenario_params['threshold']
        record_threshold2 = scenario_params.get('threshold2')

        if scenario_type == 'team_points':
            record_key   = 'points'
            record_teams = [scenario_params['team']]
        elif scenario_type == 'team_goals':
            record_key   = scenario_params['goal_type']
            record_teams = [scenario_params['team']]
        else:
            record_key   = scenario_params['record']
            record_teams = (
                [scenario_params['team']] if scenario_type == 'team_record'
                else scenario_params['teams']
            )

    progress_interval = max(1, max_simulations // 100)

    for attempt in range(1, max_simulations + 1):

        # samples all 380 scorelines in one vectorised numpy call
        u       = np.random.random(n_fixtures)
        indices = (cum_prob_matrix >= u[:, np.newaxis]).argmax(axis=1)
        home_goals_all = _COORDS_ARRAY[indices, 0]
        away_goals_all = _COORDS_ARRAY[indices, 1]

        # initialise per season accumulators
        pts, gf, ga, wins, draws, losses = _init_standings(teams, seed_standings)

        _apply_points_deductions(pts, points_deductions)

        games_played     = {t: 0 for t in teams}
        all_fixtures_out = []
        matchweek_tables = {}
        abandoned        = False

        for mw in matchweeks:
            for i in mw_fixture_indices[mw]:
                ht = ordered_fixtures[i]['home_team']
                at = ordered_fixtures[i]['away_team']
                hg = int(home_goals_all[i])
                ag = int(away_goals_all[i])

                gf[ht] += hg
                ga[ht] += ag
                gf[at] += ag
                ga[at] += hg
                games_played[ht] += 1
                games_played[at] += 1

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

                all_fixtures_out.append({
                    'matchweek':  mw,
                    'home_team':  ht,
                    'away_team':  at,
                    'home_goals': hg,
                    'away_goals': ag,
                })

                # abandons simulation as soon as target team loses a match for invincible scenario
                if early_term_type == 'invincible' and (
                    (ht == inv_team and hg < ag) or (at == inv_team and ag < hg)
                ):
                    abandoned = True
                    break

                #  checks if record condition is still achievable
                if early_term_type == 'record':
                    record_map = {'wins': wins, 'draws': draws, 'losses': losses, 'points': pts, 'scored': gf, 'conceded': ga}
                    data = record_map[record_key]
                    for t in record_teams:
                        remaining = games_per_team[t] - games_played[t]
                        # points and goals can accumulate faster than 1 per game so scaled accordingly
                        if record_key == 'points':
                            effective_remaining = remaining * 3
                        elif record_key in ('scored', 'conceded'):
                            effective_remaining = remaining * 10
                        else:
                            effective_remaining = remaining
                        if not _can_still_meet_record_condition(
                            data[t], effective_remaining, record_operator, record_threshold, record_threshold2
                        ):
                            abandoned = True
                            break
                    if abandoned:
                        break
                            
            # snapshot the cumulative table after every matchweek completes
            matchweek_tables[mw] = _build_table_rows(teams, pts, gf, ga, wins, draws, losses)

        if abandoned:
            if attempt % progress_interval == 0:
                yield attempt, None
            continue

        final_table = matchweek_tables[matchweeks[-1]]

        if _check_first_occurrence_condition(scenario_type, scenario_params, final_table, wins, draws, losses, n_teams, pts=pts, gf=gf, ga=ga):
            yield attempt, {
                'simulations_taken': attempt,
                'final_table':       final_table,
                'fixtures':          all_fixtures_out,
                'matchweek_tables':  matchweek_tables,
            }
            return

        if attempt % progress_interval == 0:
            yield attempt, None

    # condition was never met within the cap
    yield max_simulations, None


"""
SEASON SIMULATION STREAMING
"""


# number of full season simulations to run per batch before checking progress
_SEASON_SIM_BATCH = 500


def stream_season_simulation(season_fixtures, snapshots, n_simulations, season_start_year, points_deductions=None, seed_standings=None):
    if n_simulations < 1:
        raise ValueError('n_simulations must be at least 1.')
    if not season_fixtures:
        raise ValueError('season_fixtures is empty.')

    teams, ordered_fixtures, cum_prob_matrix, matchweeks, _ = \
        _prepare_vectorised_fixtures(season_fixtures, snapshots)

    n_teams      = len(teams)
    n_fixtures   = len(ordered_fixtures)
    ecl_eligible = season_start_year >= ECL_INTRODUCTION_YEAR

    # group fixture indices by matchweek for iterating in order
    mw_fixture_indices = {}
    for i, f in enumerate(ordered_fixtures):
        mw = f['matchweek']
        if mw not in mw_fixture_indices:
            mw_fixture_indices[mw] = []
        mw_fixture_indices[mw].append(i)

    acc         = _init_accumulators(teams, n_teams)
    points_freq = {t: {} for t in teams}

    completed         = 0
    progress_interval = max(_SEASON_SIM_BATCH, n_simulations // 100)
    next_yield        = progress_interval

    while completed < n_simulations:
        batch = min(_SEASON_SIM_BATCH, n_simulations - completed)

        for _ in range(batch):
            # sample all 380 fixtures in one vectorised numpy call
            u       = np.random.random(n_fixtures)
            indices = (cum_prob_matrix >= u[:, np.newaxis]).argmax(axis=1)
            home_goals_all = _COORDS_ARRAY[indices, 0]
            away_goals_all = _COORDS_ARRAY[indices, 1]

            pts, gf, ga, wins, draws, losses = _init_standings(teams, seed_standings)

            if points_deductions:
                for team, ded in points_deductions.items():
                    if team in pts:
                        pts[team] -= int(ded)

            for mw in matchweeks:
                for i in mw_fixture_indices[mw]:
                    ht = ordered_fixtures[i]['home_team']
                    at = ordered_fixtures[i]['away_team']
                    hg = int(home_goals_all[i])
                    ag = int(away_goals_all[i])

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

            sorted_table = sorted(
                teams,
                key=lambda t: (pts[t], gf[t] - ga[t], gf[t]),
                reverse=True
            )

            _update_accumulators(acc, sorted_table, pts, gf, ga, wins, draws, losses, ecl_eligible, n_teams)

            for t in teams:
                v = pts[t]
                points_freq[t][v] = points_freq[t].get(v, 0) + 1

        completed += batch
        if completed >= next_yield or completed == n_simulations:
            yield completed, None
            next_yield = completed + progress_interval

    avg_table = sorted(
        [
            {
                'team':                t,
                'avg_wins':            round(acc['total_wins'][t]   / n_simulations, 2),
                'avg_draws':           round(acc['total_draws'][t]  / n_simulations, 2),
                'avg_losses':          round(acc['total_losses'][t] / n_simulations, 2),
                'avg_goals_for':       round(acc['total_gf'][t]     / n_simulations, 2),
                'avg_goals_against':   round(acc['total_ga'][t]     / n_simulations, 2),
                'avg_goal_difference': round((acc['total_gf'][t] - acc['total_ga'][t]) / n_simulations, 2),
                'avg_points':          round(acc['total_pts'][t]    / n_simulations, 2),
            }
            for t in teams
        ],
        key=lambda r: r['avg_points'],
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

    position_matrix = {
        t: {
            pos: round(acc['positions'][t][pos] / n_simulations * 100, 2)
            for pos in range(1, n_teams + 1)
        }
        for t in teams
    }

    # excludes points values that never occurred
    points_distribution = {
        t: {
            str(v): round(cnt / n_simulations * 100, 3)
            for v, cnt in sorted(points_freq[t].items())
        }
        for t in teams
    }

    yield n_simulations, {
        'avg_table':           avg_table,
        'probabilities':       probabilities,
        'position_matrix':     position_matrix,
        'points_distribution': points_distribution,
        'ecl_eligible':        ecl_eligible,
        'n_simulations':       n_simulations,
        'teams':               teams,
    }