from django.urls import path
from . import views


app_name = "main"

urlpatterns = [
    path("forgot-password/", views.forgot_password_view, name="forgot_password"),
    path("", views.home_view, name="home"),
    path("login/", views.login_view, name="login"),
    path("register/", views.register_view, name="register"),
    path("simulate-match/", views.simulate_match_view, name="simulate_match"),
    path("simulate-scenario/", views.simulate_scenario_view, name="simulate_scenario"),
    path("simulate-season/", views.simulate_season_view, name="simulate_season"),
    path("account/", views.account_view, name="account"),
]