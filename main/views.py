import json
from django.shortcuts import render, redirect
from django.contrib.auth.models import User
from django.contrib.auth import login, authenticate
from django.contrib.auth.decorators import login_required
from django.http import StreamingHttpResponse
from django.views.decorators.http import require_GET
from .forms import RegisterForm
from main.services.scenario_service import stream_scenario
from main.services.data_service import load_season_fixtures, load_snapshots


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
def simulate_match_view(request):
    return render(request, "main/simulate_match.html")


@login_required
def simulate_scenario_view(request):
    # seasons range
    seasons = [f'{y}/{str(y + 1)[2:]}' for y in range(2024, 2002, -1)]
    return render(request, "main/simulate_scenario.html", {'seasons': seasons})


@login_required
@require_GET
def simulate_scenario_stream_view(request):
    def event_stream():
        # reading the 3 parameters
        try:
            season_name   = request.GET.get('season', '').strip()
            scenario_type = request.GET.get('scenario_type', '').strip()

            try:
                # fallback default value of 1000 if parsing fails or parameter is missing
                n_simulations = int(request.GET.get('n_simulations', '1000'))
            except ValueError:
                yield _sse_event('scenario_error', {'message': 'Invalid number of simulations.'})
                return

            if not (1 <= n_simulations <= 100,000):
                yield _sse_event('scenario_error', {'message': 'Simulations must be between 1 and 100,000.'})
                return

            # guard againsst empty season string
            if not season_name:
                yield _sse_event('scenario_error', {'message': 'No season selected.'})
                return

            # calls the helper that reads scenario specific fields and puts them in a dict
            try:
                scenario_params = _parse_scenario_params(request.GET, scenario_type)
            except (ValueError, TypeError) as e:
                yield _sse_event('scenario_error', {'message': f'Invalid parameters: {e}'})
                return

            yield _sse_event('status', {'message': 'Computing model parameters...'})

            snapshots = load_snapshots(season_name)

            fixture_df = load_season_fixtures(season_name)
            if fixture_df.empty:
                yield _sse_event('scenario_error', {'message': f'No fixtures found for {season_name}.'})
                return

            fixtures = fixture_df[['home_team', 'away_team', 'matchweek']].to_dict('records')

            yield _sse_event('status', {'message': 'Running simulations...'})

            for completed, table in stream_scenario(fixtures, snapshots, n_simulations, scenario_type, scenario_params):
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


@login_required
def simulate_season_view(request):
    return render(request, "main/simulate_season.html")


@login_required
def profile_view(request):
    return render(request, "main/profile.html")