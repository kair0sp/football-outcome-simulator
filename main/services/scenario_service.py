from main.services.statistical_model import scoreline_matrix
from main.services.simulation_engine import _build_sampling_distribution, _sample_scoreline


STREAK_CHARS = {
    'winning': 'W',
    'drawing': 'D',
    'losing':  'L',
}

# operations that the user can apply to scenarios
VALID_OPERATORS = {'exact', 'over', 'under', 'range'}


def _prepare_simulation(season_fixtures, snapshots):
    # extracts teams and pre computes per fixture scoreline distributions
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


# runs n seasons and collects per-team per-simulation raw data
def _run_batch(teams, season_fixtures, fixture_distributions, n, points_deductions=None):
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
        pts        = {t: 0 for t in teams}
        gf         = {t: 0 for t in teams}
        ga         = {t: 0 for t in teams}
        result_seq = {t: [] for t in teams}

        if points_deductions:
            for team, deduction in points_deductions.items():
                if team in pts:
                    pts[team] -= int(deduction)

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


# returns true if the result sequence contains a consecutive run of the length the user specificed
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


# counts the number of times each team meets the scenario condition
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


# raises ValueError with a descriptive message for any invalid parameter combination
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


# simulates seasons in batches to improve computational efficiency, yields intermediate results after each batch
def stream_scenario(season_fixtures, snapshots, n_simulations, scenario_type, scenario_params, points_deductions=None):
    validate_scenario_params(scenario_type, scenario_params)

    teams, fixture_distributions = _prepare_simulation(season_fixtures, snapshots)
    counts     = {t: 0 for t in teams}
    completed  = 0
    batch_size = max(100, n_simulations // 25)

    while completed < n_simulations:
        current_batch = min(batch_size, n_simulations - completed)
        batch_raw     = _run_batch(teams, season_fixtures, fixture_distributions, current_batch, points_deductions)
        _accumulate_counts(counts, batch_raw, teams, scenario_type, scenario_params)
        completed    += current_batch
        partial_table = _build_result_table(teams, counts, completed)
        yield completed, partial_table


# wrappers so i can easily get a final result table for a given scenario without having to deal with generators in the route handlers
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