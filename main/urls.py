from django.urls import path
from . import views
from django.contrib.auth.views import LogoutView


app_name = "main"

urlpatterns = [
    path("forgot-password/", views.forgot_password_view, name="forgot_password"),
    path("login/", views.login_view, name="login"),
    path("logout/", LogoutView.as_view(next_page="main:home"), name="logout"),
    path("register/", views.register_view, name="register"),
    path("profile/", views.profile_view, name="profile"),

    path("", views.home_view, name="home"),
    path("faq/", views.faq_view, name="faq"),
    path("privacy/", views.privacy_view, name="privacy"),
    path("contact/", views.contact_view, name="contact"),
    path("how-it-works/", views.how_it_works_view, name="how_it_works"),

    path("simulate-match/", views.match_simulation_view, name="match_simulation"),
    path("simulate-match/stream/", views.match_simulation_stream_view, name="match_simulation_stream"),

    path('season-simulation/',         views.season_simulation,        name='season_simulation'),
    path('season-simulation/stream/',  views.season_simulation_stream, name='season_simulation_stream'),

    path("probability-explorer/", views.probability_explorer_view, name="probability_explorer"),
    path("probability-explorer/stream/", views.probability_explorer_stream_view, name="probability_explorer_stream"),

    path("scenario-explorer/", views.scenario_explorer_view, name="scenario_explorer"),
    path("scenario-explorer/stream/", views.scenario_explorer_stream_view, name="scenario_explorer_stream"),

    path("get-season-teams/", views.get_season_teams_view, name="get_season_teams"),
    path("get-season-fixtures/", views.get_season_fixtures_view, name="get_season_fixtures"),
    path("get-season-standings/", views.get_standings_view, name="get_season_standings"),
]