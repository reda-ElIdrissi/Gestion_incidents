import base64
import io

import qrcode
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .forms import CodeOTPForm, LoginCaptchaForm
from .models import ProfilA2F

# ── Étape 1 : Login + CAPTCHA ─────────────────────────────────────────────────


def login_view(request):
    """Connexion avec CAPTCHA — redirige vers A2F si activée."""
    if request.user.is_authenticated:
        return redirect("dashboard")

    form = LoginCaptchaForm(request.POST or None)

    if request.method == "POST":
        if form.is_valid():
            username = form.cleaned_data["username"]
            password = form.cleaned_data["password"]
            user = authenticate(request, username=username, password=password)

            if user is not None:
                if not user.is_active:
                    messages.error(request, "Ce compte est désactivé.")
                    return render(
                        request, "app_authentification/login.html", {"form": form}
                    )

                # Vérifier si A2F est activée pour cet utilisateur
                try:
                    profil_a2f = user.a2f
                    a2f_active = profil_a2f.a2f_active and profil_a2f.setup_complet
                except ProfilA2F.DoesNotExist:
                    a2f_active = False

                if a2f_active:
                    # Stocker l'user en session sans le connecter
                    request.session["a2f_user_id"] = user.pk
                    request.session["a2f_username"] = user.username
                    return redirect("a2f_verify")
                else:
                    # Pas d'A2F — connexion directe
                    login(request, user)
                    messages.success(
                        request, f"Bienvenue, {user.get_full_name() or user.username} !"
                    )
                    return redirect(request.GET.get("next", "dashboard"))
            else:
                messages.error(request, "Identifiant ou mot de passe incorrect.")
        else:
            # Erreur CAPTCHA ou formulaire
            if form.errors.get("captcha"):
                messages.error(request, "Code CAPTCHA incorrect. Veuillez réessayer.")

    return render(request, "app_authentification/login.html", {"form": form})


def logout_view(request):
    logout(request)
    return redirect("login")


# ── Étape 2 : Vérification code OTP ──────────────────────────────────────────


def a2f_verify(request):
    """Deuxième étape : saisir le code OTP de l'application mobile."""
    user_id = request.session.get("a2f_user_id")
    if not user_id:
        return redirect("login")

    from django.contrib.auth.models import User

    try:
        user = User.objects.get(pk=user_id)
    except User.DoesNotExist:
        return redirect("login")

    form = CodeOTPForm(request.POST or None)

    if request.method == "POST":
        if form.is_valid():
            code = form.cleaned_data["code"].replace(" ", "")
            try:
                profil_a2f = user.a2f
                if profil_a2f.verifier_code(code):
                    # Code valide — connexion
                    del request.session["a2f_user_id"]
                    login(
                        request,
                        user,
                        backend="django.contrib.auth.backends.ModelBackend",
                    )
                    messages.success(
                        request, f"Bienvenue, {user.get_full_name() or user.username} !"
                    )
                    return redirect("dashboard")
                else:
                    messages.error(request, "Code incorrect ou expiré. Réessayez.")
            except ProfilA2F.DoesNotExist:
                messages.error(request, "Configuration A2F introuvable.")
                return redirect("login")

    return render(
        request,
        "app_authentification/a2f_verify.html",
        {
            "form": form,
            "username": user.get_full_name() or user.username,
        },
    )


# ── Setup A2F — Activer l'A2F sur son compte ─────────────────────────────────


@login_required
def a2f_setup(request):
    """Page de configuration A2F : affiche le QR code à scanner."""
    profil_a2f, created = ProfilA2F.objects.get_or_create(user=request.user)

    if created or not profil_a2f.secret:
        profil_a2f.generer_secret()

    # Générer le QR code en base64
    uri = profil_a2f.get_provisioning_uri()
    qr = qrcode.QRCode(
        version=1,
        box_size=6,
        border=4,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
    )
    qr.add_data(uri)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#1B3A6B", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    qr_b64 = base64.b64encode(buffer.getvalue()).decode()

    form = CodeOTPForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        code = form.cleaned_data["code"].replace(" ", "")
        if profil_a2f.verifier_code(code):
            profil_a2f.a2f_active = True
            profil_a2f.setup_complet = True
            profil_a2f.save(update_fields=["a2f_active", "setup_complet"])
            messages.success(
                request,
                "✓ A2F activée avec succès ! Votre compte est maintenant sécurisé.",
            )
            return redirect("a2f_status")
        else:
            messages.error(
                request, "Code incorrect. Scannez à nouveau le QR code et réessayez."
            )

    return render(
        request,
        "app_authentification/a2f_setup.html",
        {
            "form": form,
            "qr_b64": qr_b64,
            "secret": profil_a2f.secret,
            "profil_a2f": profil_a2f,
        },
    )


@login_required
def a2f_desactiver(request):
    """Désactiver l'A2F après confirmation OTP."""
    form = CodeOTPForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        code = form.cleaned_data["code"].replace(" ", "")
        try:
            profil_a2f = request.user.a2f
            if profil_a2f.verifier_code(code):
                profil_a2f.a2f_active = False
                profil_a2f.setup_complet = False
                profil_a2f.secret = ""
                profil_a2f.save()
                messages.success(request, "A2F désactivée.")
                return redirect("a2f_status")
            else:
                messages.error(request, "Code incorrect.")
        except ProfilA2F.DoesNotExist:
            return redirect("a2f_status")

    return render(request, "app_authentification/a2f_desactiver.html", {"form": form})


@login_required
def a2f_status(request):
    """Page de statut A2F dans le profil."""
    try:
        profil_a2f = request.user.a2f
    except ProfilA2F.DoesNotExist:
        profil_a2f = None

    return render(
        request,
        "app_authentification/a2f_status.html",
        {
            "profil_a2f": profil_a2f,
        },
    )
