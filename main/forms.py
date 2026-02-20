from django import forms
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError


# validation checks and constraints for the email, password and confirm password fields in the register form
class RegisterForm(forms.Form):
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            "placeholder": "you@example.com"
        })
    )

    password1 = forms.CharField(
        required=True,
        min_length=8,
        widget=forms.PasswordInput(attrs={
            "placeholder": "Create a password"
        })
    )

    password2 = forms.CharField(
        required=True,
        min_length=8,
        widget=forms.PasswordInput(attrs={
            "placeholder": "Confirm your password"
        })
    )

    def clean_email(self):
        email = self.cleaned_data["email"].lower().strip()
        if User.objects.filter(username=email).exists():
            raise ValidationError("An account with this email already exists.")
        return email

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("password1") != cleaned.get("password2"):
            raise ValidationError("Passwords do not match.")
        return cleaned