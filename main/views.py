import email
from django.shortcuts import render, redirect
from django.contrib.auth.models import User
from django.contrib.auth import login, authenticate
from django.contrib.auth.decorators import login_required
from .forms import RegisterForm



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

    # storing email and password
    if request.method == "POST":
        email = request.POST.get("email", "").lower().strip()
        password = request.POST.get("password", "")

        # if the user has not entered either an email or password
        if not email or not password:
            error = "Please enter both email and password."
        else:
            user = authenticate(request, username=email, password=password)

            # if email or password is invalid
            if user is None:
                error = "Invalid email or password."
            else:
                login(request, user)
                return redirect("main:home")   # redirects user to home page upon successful login

    return render(request, "main/login.html", {"error": error})


def register_view(request):
    if request.method == "POST":
        form = RegisterForm(request.POST)
        # if user enters valid email and password. uses the credentials that are stored in forms.py to create a new user
        if form.is_valid():
            email = form.cleaned_data["email"]
            password = form.cleaned_data["password1"]

            # creates a user object and stores it in the database
            user = User.objects.create_user(
                username=email,
                email=email,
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
    return render(request, "main/simulate_scenario.html")


@login_required
def simulate_season_view(request):
    return render(request, "main/simulate_season.html")


@login_required
def profile_view(request):
    return render(request, "main/profile.html")