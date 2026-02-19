<<<<<<< Updated upstream
from django.shortcuts import render
=======
from django.shortcuts import render, redirect
from django.contrib.auth.models import User
from django.contrib.auth import login, authenticate
from django.contrib.auth.decorators import login_required
from .forms import RegisterForm
>>>>>>> Stashed changes


def forgot_password_view(request):
    return render(request, "main/forgot_password.html")

def home_view(request):
    return render(request, "main/home.html")

def login_view(request):
    return render(request, "main/login.html")

def register_view(request):
    return render(request, "main/register.html")

@login_required
def simulate_match_view(request):
    return render(request, "main/simulate_match.html")

<<<<<<< Updated upstream
def simulate_scenario_view(request):
    return render(request, "main/simulate_scenario.html")

=======

@login_required
def simulate_scenario_view(request):
    return render(request, "main/simulate_scenario.html")


@login_required
>>>>>>> Stashed changes
def simulate_season_view(request):
    return render(request, "main/simulate_season.html")


@login_required
def account_view(request):
    return render(request, "main/account.html")