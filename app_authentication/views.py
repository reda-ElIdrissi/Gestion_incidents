from django.contrib.auth import login, logout, authenticate
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404
import random
from django.core.mail import send_mail
from django.http import JsonResponse, Http404, FileResponse
from django.contrib.auth.models import User
from django.db.models import Q, Count, Avg
from django.db.models.functions import TruncMonth
from .forms import (InscriptionForm, ConnexionForm)
from django.conf import settings
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
import pyotp
import qrcode
import io
import base64

from .models import UserProfile




def login_view(request):
    if request.method == "POST":

        username = request.POST.get("username")
        password = request.POST.get("password")

        user = authenticate(request, username=username, password=password)

        if user is None:
            return render(
                request,
                "app_authentication/connexion.html",
                {"error": "Nom d'utilisateur ou mot de passe incorrect."}
            )

        request.session["user_id"] = user.id

        profile, created = UserProfile.objects.get_or_create(user=user)

        # Première connexion : afficher le QR Code
        if not profile.otp_enabled:
            return redirect("setup_2fa")

        # Connexions suivantes : demander le code OTP
        return redirect("verify_otp")

    return render(request, "app_authentication/connexion.html")


def setup_2fa(request):
    print("=== setup_2fa appelée ===")

    if "user_id" not in request.session:
        print("Pas de user_id dans la session")
        return redirect("login")

    user = User.objects.get(id=request.session["user_id"])
    print("Utilisateur :", user.username)

    profile, created = UserProfile.objects.get_or_create(user=user)
    print("Profil créé ?", created)

    if not profile.otp_secret:
        profile.generate_secret()

    print("Secret :", profile.otp_secret)

    totp = pyotp.TOTP(profile.otp_secret)

    uri = totp.provisioning_uri(
        name=user.email if user.email else user.username,
        issuer_name="Gestion des incidents de la REDAL"
    )

    print("URI :", uri)

    qr = qrcode.make(uri)

    buffer = io.BytesIO()
    qr.save(buffer, format="PNG")

    qr_code = base64.b64encode(buffer.getvalue()).decode()

    print("Longueur QR :", len(qr_code))

    return render(request, "app_authentication/setup_2fa.html", {"qr_code": qr_code})


def verify_otp(request):
    if "user_id" not in request.session:
        return redirect("login")

    user = User.objects.get(id=request.session["user_id"])

    profile, created = UserProfile.objects.get_or_create(user=user)

    if request.method == "POST":

        code = request.POST.get("otp")

        totp = pyotp.TOTP(profile.otp_secret)

        if totp.verify(code):

            profile.otp_enabled = True
            profile.save()

            login(request, user)

            request.session.pop("user_id", None)

            return redirect("dashboard")

        else:
            return render(
                request,
                "app_authentication/verify_otp.html",
                {"error": "Code Google Authenticator incorrect."}
            )

    return render(request, "app_authentication/verify_otp.html")


def inscription(request):
    if request.method == "POST":
        form = InscriptionForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect('connexion')
    else:
        form = InscriptionForm()

    return render(request, 'app_authentication/inscription.html', {'form': form})


def connexion(request):
    if request.method == "POST":
        form = ConnexionForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            return redirect('stats')
    else:
        form = ConnexionForm()
    return render(request, 'app_authentication/connexion.html', {'form': form})


def deconnexion(request):
    logout(request)
    return redirect('connexion')


@login_required
def profil_user(request):
    user = request.user

    if request.method == 'POST':
        form = PasswordChangeForm(user, request.POST)

        if form.is_valid():
            user = form.save()

            # 🔥 IMPORTANT : éviter déconnexion après changement mdp
            update_session_auth_hash(request, user)

            messages.success(request, "Mot de passe modifié avec succès ✅")
            return redirect('profil_user')
        else:
            messages.error(request, "Erreur lors du changement ❌")
    else:
        form = PasswordChangeForm(user)

    return render(request, 'app_authentication/profil_user.html', {
        'user': user,
        'form': form
    })


