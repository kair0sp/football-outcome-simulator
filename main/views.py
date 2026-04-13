import json
from django.shortcuts import render, redirect
from django.contrib.auth.models import User
from django.contrib.auth import login, authenticate
from django.contrib.auth.decorators import login_required
from django.http import StreamingHttpResponse, JsonResponse
from django.views.decorators.http import require_GET
from .forms import RegisterForm
from main.services.simulation_engine import match_simulation
from main.services.data_service import (load_season_fixtures, load_snapshots, get_season_teams, 
                                        get_match_features, get_season_fixtures_grouped, get_head_to_head, 
                                        get_standings_at_matchweek
                                        )
from main.services.scenario_service import (stream_scenario, stream_first_occurrence, stream_season_simulation, 
                                            check_condition_already_met, check_condition_impossible
                                            )


MAX_SIMULATIONS = 1_000_000


def home_view(request):
    return render(request, "main/home.html")


def how_it_works_view(request):
    return render(request, "main/how_it_works.html")


def faq_view(request):
    return render(request, "main/faq.html")


def privacy_view(request):
    return render(request, "main/privacy.html")


def contact_view(request):
    return render(request, "main/contact.html")


def forgot_password_view(request):
    return render(request, "main/forgot_password.html")


def login_view(request):
    error = None

    if request.method == "POST":
        email_input = request.POST.get("email", "").lower().strip()
        password    = request.POST.get("password", "")

        if not email_input or not password:
            error = "Please enter both email and password."
        else:
            user = authenticate(request, username=email_input, password=password)
            if user is None:
                error = "Invalid email or password."
            else:
                login(request, user)
                return redirect("main:home")

    return render(request, "main/login.html", {"error": error})


def register_view(request):
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            email_input = form.cleaned_data["email"]
            password    = form.cleaned_data["password1"]

            user = User.objects.create_user(
                username=email_input,
                email=email_input,
                password=password
            )

            login(request, user)
            return redirect(request.GET.get("next", "main:home"))
    else:
        form = RegisterForm()

    return render(request, "main/register.html", {"form": form})


@login_required
def match_simulation_view(request):
    seasons = [f'{y}/{str(y + 1)[2:]}' for y in range(2024, 2002, -1)]
    return render(request, 'main/match_simulation.html', {
        'seasons':         seasons,
        'max_simulations': MAX_SIMULATIONS,
    })


@login_required
@require_GET
def match_simulation_stream_view(request):
    def event_stream():
        try:
            season_name = request.GET.get('season', '').strip()
            home_team   = request.GET.get('home_team', '').strip()
            away_team   = request.GET.get('away_team', '').strip()
            match_date_str = request.GET.get('match_date', '').strip()

            try:
                matchweek     = int(request.GET.get('matchweek', 1))
                n_simulations = int(request.GET.get('n_simulations', 10000))
            except ValueError:
                yield _sse_event('scenario_error', {'message': 'Invalid parameters.'})
                return

            if not all([season_name, home_team, away_team]):
                yield _sse_event('scenario_error', {'message': 'Missing required parameters.'})
                return

            if not (1 <= n_simulations <= MAX_SIMULATIONS):
                yield _sse_event('scenario_error', {'message': f'Simulations must be between 1 and {MAX_SIMULATIONS:,}.'})
                return

            yield _sse_event('status', {'message': 'Loading parameters...'})

            snapshots = load_snapshots(season_name)
            if not snapshots:
                yield _sse_event('scenario_error', {'message': f'No model parameters found for {season_name}.'})
                return

            # use the most recent snapshot taken before this matchweek
            available_matchweeks = sorted(snapshots.keys())
            valid       = [m for m in available_matchweeks if m <= matchweek]
            snapshot_mw = valid[-1] if valid else available_matchweeks[0]
            params      = snapshots[snapshot_mw]

            yield _sse_event('status', {'message': 'Loading features...'})

            # h2h is none if no previous meetings exist between these teams
            h2h = None
            if match_date_str:
                try:
                    from datetime import date
                    before_date = date.fromisoformat(match_date_str[:10])
                    h2h = get_head_to_head(home_team, away_team, before_date)
                except (ValueError, TypeError):
                    pass

            # returns None for early matchweeks where rolling window cannot be filled
            # match_simulation falls back to pure poisson in that case
            match_features = get_match_features(season_name, home_team, away_team, matchweek)

            yield _sse_event('status', {'message': 'Running simulations...'})

            result = match_simulation(home_team, away_team, params, n_simulations, match_features=match_features)

            n = result['n_simulations']
            goal_matrix_pct = [
                [round(int(result['goal_matrix'][h][a]) / n * 100, 2) for a in range(11)]
                for h in range(11)
            ]

            yield _sse_event('complete', {
                'home_team':            result['home_team'],
                'away_team':            result['away_team'],
                'n_simulations':        n,
                'home_wins':            result['home_wins'],
                'draws':                result['draws'],
                'away_wins':            result['away_wins'],
                'home_win_pct':         result['home_win_pct'],
                'draw_pct':             result['draw_pct'],
                'away_win_pct':         result['away_win_pct'],
                'avg_home_goals':       result['avg_home_goals'],
                'avg_away_goals':       result['avg_away_goals'],
                'home_clean_sheet_pct': result['home_clean_sheet_pct'],
                'away_clean_sheet_pct': result['away_clean_sheet_pct'],
                'goal_matrix_pct':      goal_matrix_pct,
                'h2h':                  h2h,
            })

        except Exception as e:
            yield _sse_event('scenario_error', {'message': str(e)})

    response = StreamingHttpResponse(event_stream(), content_type='text/event-stream')
    response['Cache-Control']     = 'no-cache'
    response['X-Accel-Buffering'] = 'no'
    return response


@login_required
def probability_explorer_view(request):
    seasons    = [f'{y}/{str(y + 1)[2:]}' for y in range(2024, 2002, -1)]
    matchweeks = list(range(1, 38))
    return render(request, "main/probability_explorer.html", {
        'seasons':         seasons,
        'matchweeks':      matchweeks,
        'max_simulations': MAX_SIMULATIONS,
    })


@login_required
def scenario_explorer_view(request):
    seasons    = [f'{y}/{str(y + 1)[2:]}' for y in range(2024, 2002, -1)]
    teams      = get_season_teams(seasons[0])
    matchweeks = list(range(1, 38))
    return render(request, "main/scenario_explorer.html", {
        'seasons':         seasons,
        'teams':           teams,
        'matchweeks':      matchweeks,
        'max_simulations': MAX_SIMULATIONS,
    })


@login_required
@require_GET
def scenario_explorer_stream_view(request):
    def event_stream():
        try:
            season_name    = request.GET.get('season', '').strip()
            scenario_type  = request.GET.get('scenario_type', '').strip()
            from_matchweek = int(request.GET.get('from_matchweek', 1))

            try:
                max_simulations = int(request.GET.get('max_simulations', '100000'))
            except ValueError:
                yield _sse_event('scenario_error', {'message': 'Invalid number of simulations.'})
                return

            if not (1 <= max_simulations <= MAX_SIMULATIONS):
                yield _sse_event('scenario_error', {'message': f'Simulations must be between 1 and {MAX_SIMULATIONS:,}.'})
                return

            if not season_name:
                yield _sse_event('scenario_error', {'message': 'No season selected.'})
                return

            try:
                scenario_params = _parse_first_occurrence_params(request.GET, scenario_type)
            except (ValueError, TypeError) as e:
                yield _sse_event('scenario_error', {'message': f'Invalid parameters: {e}'})
                return

            yield _sse_event('status', {'message': 'Loading model parameters...'})

            snapshots  = load_snapshots(season_name)
            fixture_df = load_season_fixtures(season_name)
            if fixture_df.empty:
                yield _sse_event('scenario_error', {'message': f'No fixtures found for {season_name}.'})
                return

            all_fixtures       = fixture_df[['home_team', 'away_team', 'matchweek']].to_dict('records')
            remaining_fixtures = [f for f in all_fixtures if f['matchweek'] >= from_matchweek]

            if not remaining_fixtures:
                yield _sse_event('scenario_error', {'message': 'No remaining fixtures for the selected matchweek.'})
                return

            seed_standings = get_standings_at_matchweek(season_name, from_matchweek) if from_matchweek > 1 else None

            # check if the condition is trivially satisfied by real standings before simulating
            if seed_standings and from_matchweek > 1:
                n_teams = len(set(f['home_team'] for f in all_fixtures) | set(f['away_team'] for f in all_fixtures))
                if check_condition_already_met(scenario_type, scenario_params, seed_standings, n_teams):
                    yield _sse_event('scenario_error', {
                        'message': 'This condition is already satisfied by the real standings at matchweek ' + str(from_matchweek - 1) + '. Choose a stricter condition or an earlier matchweek.'
                    })
                    return

                # checks if a condition is impossible to satisfy given the real league standings at that point
                if check_condition_impossible(scenario_type, scenario_params, seed_standings, remaining_fixtures):
                    yield _sse_event('scenario_error', {
                        'message': 'This condition is impossible to satisfy from matchweek ' + str(from_matchweek - 1) + ' given the real standings. Choose a different condition or an earlier matchweek.'
                    })
                    return

            yield _sse_event('status', {'message': 'Searching for scenario...'})

            for attempted, result in stream_first_occurrence(remaining_fixtures, snapshots, scenario_type, scenario_params, max_simulations, seed_standings=seed_standings):
                if result is not None:
                    yield _sse_event('complete', {
                        'simulations_taken': attempted,
                        'final_table':       result['final_table'],
                        'fixtures':          result['fixtures'],
                        'matchweek_tables':  result['matchweek_tables'],
                    })
                else:
                    if attempted >= max_simulations:
                        yield _sse_event('not_found', {
                            'message': f'Condition not met within {max_simulations:,} simulations.'
                        })
                    else:
                        yield _sse_event('progress', {
                            'attempted': attempted,
                            'total':     max_simulations,
                        })

        except Exception as e:
            yield _sse_event('scenario_error', {'message': str(e)})

    response = StreamingHttpResponse(event_stream(), content_type='text/event-stream')
    response['Cache-Control']     = 'no-cache'
    response['X-Accel-Buffering'] = 'no'
    return response


@login_required
@require_GET
def probability_explorer_stream_view(request):
    def event_stream():
        try:
            season_name    = request.GET.get('season', '').strip()
            scenario_type  = request.GET.get('scenario_type', '').strip()
            from_matchweek = int(request.GET.get('from_matchweek', 1))

            try:
                n_simulations = int(request.GET.get('n_simulations', '1000'))
            except ValueError:
                yield _sse_event('scenario_error', {'message': 'Invalid number of simulations.'})
                return

            if not (1 <= n_simulations <= MAX_SIMULATIONS):
                yield _sse_event('scenario_error', {'message': f'Simulations must be between 1 and {MAX_SIMULATIONS:,}.'})
                return

            if not season_name:
                yield _sse_event('scenario_error', {'message': 'No season selected.'})
                return

            try:
                scenario_params = _parse_scenario_params(request.GET, scenario_type)
            except (ValueError, TypeError) as e:
                yield _sse_event('scenario_error', {'message': f'Invalid parameters: {e}'})
                return

            yield _sse_event('status', {'message': 'Computing model parameters...'})

            snapshots  = load_snapshots(season_name)
            fixture_df = load_season_fixtures(season_name)
            if fixture_df.empty:
                yield _sse_event('scenario_error', {'message': f'No fixtures found for {season_name}.'})
                return

            all_fixtures       = fixture_df[['home_team', 'away_team', 'matchweek']].to_dict('records')
            remaining_fixtures = [f for f in all_fixtures if f['matchweek'] >= from_matchweek]

            if not remaining_fixtures:
                yield _sse_event('scenario_error', {'message': 'No remaining fixtures for the selected matchweek.'})
                return

            seed_standings = get_standings_at_matchweek(season_name, from_matchweek) if from_matchweek > 1 else None

            yield _sse_event('status', {'message': 'Running simulations...'})

            for completed, table in stream_scenario(remaining_fixtures, snapshots, n_simulations, scenario_type, scenario_params, seed_standings=seed_standings):
                is_final   = completed >= n_simulations
                event_type = 'complete' if is_final else 'progress'
                yield _sse_event(event_type, {
                    'completed': completed,
                    'total':     n_simulations,
                    'table':     table,
                })

        except Exception as e:
            yield _sse_event('scenario_error', {'message': str(e)})

    response = StreamingHttpResponse(event_stream(), content_type='text/event-stream')
    response['Cache-Control']     = 'no-cache'
    response['X-Accel-Buffering'] = 'no'
    return response


@login_required
def season_simulation(request):
    seasons = [f'{y}/{str(y + 1)[2:]}' for y in range(2024, 2002, -1)]
    matchweeks = list(range(1, 38))
    return render(request, 'main/season_simulation.html', {
        'seasons':         seasons,
        'matchweeks':      matchweeks,
        'max_simulations': MAX_SIMULATIONS,
    })


@login_required
@require_GET
def season_simulation_stream(request):
    season_str     = request.GET.get('season', '')
    from_matchweek = int(request.GET.get('from_matchweek', 1))

    # parse deduction pairs - sent as repeated deduction_team/deduction_value params
    deduction_teams  = request.GET.getlist('deduction_team')
    deduction_values = request.GET.getlist('deduction_value')
    points_deductions = {}
    for team, value in zip(deduction_teams, deduction_values):
        try:
            points_deductions[team.strip()] = int(value)
        except (ValueError, TypeError):
            pass

    try:
        n_simulations = int(request.GET.get('n_simulations', 10000))
    except (ValueError, TypeError):
        n_simulations = 10000

    def event_stream():
        try:
            if not season_str:
                yield _sse_event('scenario_error', {'message': 'No season provided.'})
                return

            if not (1 <= n_simulations <= MAX_SIMULATIONS):
                yield _sse_event('scenario_error', {'message': f'Simulations must be between 1 and {MAX_SIMULATIONS:,}.'})
                return

            season_start_year = int(season_str.split('/')[0])

            yield _sse_event('status', {'message': 'Loading fixtures...'})
            fixture_df = load_season_fixtures(season_str)
            if fixture_df.empty:
                yield _sse_event('scenario_error', {'message': f'No fixtures found for {season_str}.'})
                return

            all_fixtures       = fixture_df[['home_team', 'away_team', 'matchweek']].to_dict('records')
            remaining_fixtures = [f for f in all_fixtures if f['matchweek'] >= from_matchweek]

            if not remaining_fixtures:
                yield _sse_event('scenario_error', {'message': 'No remaining fixtures for the selected matchweek.'})
                return

            yield _sse_event('status', {'message': 'Loading parameters...'})
            snapshots = load_snapshots(season_str)

            # compute seed standings from real results
            seed_standings = get_standings_at_matchweek(season_str, from_matchweek) if from_matchweek > 1 else None

            yield _sse_event('status', {'message': 'Simulating...'})

            for completed, result in stream_season_simulation(
                remaining_fixtures, snapshots, n_simulations, season_start_year,
                seed_standings=seed_standings, points_deductions=points_deductions if points_deductions else None
            ):
                if result is None:
                    yield _sse_event('progress', {'attempted': completed, 'total': n_simulations})
                else:
                    yield _sse_event('complete', result)

        except Exception as e:
            yield _sse_event('scenario_error', {'message': str(e)})

    response = StreamingHttpResponse(event_stream(), content_type='text/event-stream')
    response['Cache-Control']     = 'no-cache'
    response['X-Accel-Buffering'] = 'no'
    return response


@login_required
def get_season_teams_view(request):
    season_name = request.GET.get('season', '').strip()
    if not season_name:
        return JsonResponse({'teams': []})
    return JsonResponse({'teams': get_season_teams(season_name)})


@login_required
def profile_view(request):
    return render(request, "main/profile.html")


def _sse_event(event_type, data):
    return f'event: {event_type}\ndata: {json.dumps(data)}\n\n'


def _parse_scenario_params(get_params, scenario_type):
    params = {}

    if scenario_type == 'position':
        params['position_min'] = int(get_params.get('position_min', 1))
        params['position_max'] = int(get_params.get('position_max', 1))

    elif scenario_type == 'goals':
        params['goal_type']  = get_params.get('goal_type', 'scored')
        params['operator']   = get_params.get('operator', 'exact')
        params['threshold']  = int(get_params.get('threshold', 0))
        t2 = get_params.get('threshold2', '').strip()
        params['threshold2'] = int(t2) if t2 else None

    elif scenario_type == 'points':
        params['operator']   = get_params.get('operator', 'exact')
        params['threshold']  = int(get_params.get('threshold', 0))
        t2 = get_params.get('threshold2', '').strip()
        params['threshold2'] = int(t2) if t2 else None

    elif scenario_type == 'streak':
        params['streak_type']   = get_params.get('streak_type', 'winning')
        params['streak_length'] = int(get_params.get('streak_length', 2))

    return params


def _parse_first_occurrence_params(get_params, scenario_type):
    params = {}

    if scenario_type == 'team_record':
        params['team']      = get_params.get('team', '').strip()
        params['record']    = get_params.get('record', 'wins')
        params['operator']  = get_params.get('operator', 'exact')
        params['threshold'] = int(get_params.get('threshold', 0))
        t2 = get_params.get('threshold2', '').strip()
        params['threshold2'] = int(t2) if t2 else None

    elif scenario_type == 'multi_team_record':
        # teams are sent as a comma separated string from the frontend
        teams_raw        = get_params.get('teams', '')
        params['teams']  = [t.strip() for t in teams_raw.split(',') if t.strip()]
        params['record']    = get_params.get('record', 'wins')
        params['operator']  = get_params.get('operator', 'exact')
        params['threshold'] = int(get_params.get('threshold', 0))
        t2 = get_params.get('threshold2', '').strip()
        params['threshold2'] = int(t2) if t2 else None

    elif scenario_type == 'relegation':
        teams_raw       = get_params.get('teams', '')
        params['teams'] = [t.strip() for t in teams_raw.split(',') if t.strip()]

    elif scenario_type == 'invincible':
        params['team'] = get_params.get('team', '').strip()
    
    elif scenario_type == 'team_points':
        params['team']      = get_params.get('team', '').strip()
        params['operator']  = get_params.get('operator', 'exact')
        params['threshold'] = int(get_params.get('threshold', 0))
        t2 = get_params.get('threshold2', '').strip()
        params['threshold2'] = int(t2) if t2 else None

    elif scenario_type == 'team_goals':
        params['team']      = get_params.get('team', '').strip()
        params['goal_type'] = get_params.get('goal_type', 'scored')
        params['operator']  = get_params.get('operator', 'exact')
        params['threshold'] = int(get_params.get('threshold', 0))
        t2 = get_params.get('threshold2', '').strip()
        params['threshold2'] = int(t2) if t2 else None

    return params


@login_required
@require_GET
def get_season_fixtures_view(request):
    season_name = request.GET.get('season', '').strip()
    if not season_name:
        return JsonResponse({'fixtures': {}})
    return JsonResponse({'fixtures': get_season_fixtures_grouped(season_name)})


@login_required
@require_GET
def get_standings_view(request):
    season_name    = request.GET.get('season', '').strip()
    from_matchweek = int(request.GET.get('from_matchweek', 1))
    if not season_name or from_matchweek <= 1:
        return JsonResponse({'standings': []})
    standings_dict = get_standings_at_matchweek(season_name, from_matchweek)
    sorted_table = sorted(
        [
            {
                'team':    t,
                'played':  s['played'],
                'wins':    s['wins'],
                'draws':   s['draws'],
                'losses':  s['losses'],
                'gf':      s['gf'],
                'ga':      s['ga'],
                'gd':      s['gf'] - s['ga'],
                'pts':     s['pts'],
            }
            for t, s in standings_dict.items()
        ],
        key=lambda r: (r['pts'], r['gd'], r['gf']),
        reverse=True
    )
    return JsonResponse({'standings': sorted_table})