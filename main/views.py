from django.shortcuts import render


def forgot_password_view(request):
    return render(request, "main/forgot_password.html")

def home_view(request):
    return render(request, "main/home.html")

def login_view(request):
    return render(request, "main/login.html")

def register_view(request):
    return render(request, "main/register.html")

def simulate_match_view(request):
    return render(request, "main/simulate_match.html")

def simulate_scenario_view(request):
    return render(request, "main/simulate_scenario.html")

def simulate_season_view(request):
    return render(request, "main/simulate_season.html")