from django.urls import path
from . import views
from django.contrib.auth.views import LogoutView


app_name = "main"

urlpatterns = [
    path("forgot-password/", views.forgot_password_view, name="forgot_password"),
    path("", views.home_view, name="home"),
    path("login/", views.login_view, name="login"),
    path("register/", views.register_view, name="register"),
    path("simulate-match/", views.simulate_match_view, name="simulate_match"),
    path("simulate-scenario/", views.simulate_scenario_view, name="simulate_scenario"),
    path("simulate-season/", views.simulate_season_view, name="simulate_season"),
    path("profile/", views.profile_view, name="profile"),
    path("logout/", LogoutView.as_view(next_page="main:home"), name="logout"),
    path("how-it-works/", views.how_it_works_view, name="how_it_works"),
]