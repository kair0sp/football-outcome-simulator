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
    path("simulate-match/", views.simulate_match_view, name="simulate_match"),
    path("simulate-scenario/", views.simulate_scenario_view, name="simulate_scenario"),
    path("simulate-scenario/stream/", views.simulate_scenario_stream_view, name="simulate_scenario_stream"),
    path("simulate-season/", views.simulate_season_view, name="simulate_season"),
]