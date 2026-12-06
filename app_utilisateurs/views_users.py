from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib import messages
from django.db.models import Q, Count

from app_incidents.models import Profil, Zone
from app_utilisateurs.forms_users import UserCreerForm, UserModifierForm, ProfilRoleForm, MotDePasseResetForm


def _require_admin(request):
    """
    Retourne True si l'utilisateur a le rôle admin dans son profil
    OU s'il est superuser Django (createsuperuser).
    Robuste même si le profil n'existe pas (RelatedObjectDoesNotExist).
    """
    if request.user.is_superuser:
        return True
    try:
        return request.user.profil.role == 'admin'
    except Exception:
        return False


# ─── Liste des utilisateurs ───────────────────────────────────────────────────

@login_required
def liste_utilisateurs(request):
    if not _require_admin(request):
        messages.error(request, "Accès réservé aux administrateurs.")
        return redirect('dashboard')

    q = request.GET.get('q', '').strip()
    role_filtre = request.GET.get('role', '')

    qs = User.objects.select_related('profil', 'profil__zone').prefetch_related('a2f').order_by('last_name', 'first_name')

    if q:
        qs = qs.filter(
            Q(username__icontains=q) |
            Q(first_name__icontains=q) |
            Q(last_name__icontains=q) |
            Q(email__icontains=q)
        )
    if role_filtre:
        qs = qs.filter(profil__role=role_filtre)

    # Compteurs par rôle pour les badges
    compteurs = {}
    for r, _ in Profil.ROLE_CHOICES:
        compteurs[r] = Profil.objects.filter(role=r).count()

    return render(request, 'app_utilisateurs/liste.html', {
        'utilisateurs': qs,
        'q': q,
        'role_filtre': role_filtre,
        'role_choices': Profil.ROLE_CHOICES,
        'compteurs': compteurs,
        'role': 'admin',
    })


# ─── Créer un utilisateur ─────────────────────────────────────────────────────

@login_required
def creer_utilisateur(request):
    if not _require_admin(request):
        messages.error(request, "Accès réservé aux administrateurs.")
        return redirect('dashboard')

    if request.method == 'POST':
        user_form  = UserCreerForm(request.POST)
        profil_form = ProfilRoleForm(request.POST)
        if user_form.is_valid() and profil_form.is_valid():
            user = user_form.save(commit=False)
            user.first_name = user_form.cleaned_data['first_name']
            user.last_name  = user_form.cleaned_data['last_name']
            user.email      = user_form.cleaned_data.get('email', '')
            # Accès admin Django si rôle admin
            if profil_form.cleaned_data.get('role') == 'admin':
                user.is_staff = True
            user.save()

            profil = profil_form.save(commit=False)
            profil.user = user
            profil.save()

            messages.success(request, f"Utilisateur « {user.get_full_name() or user.username} » créé avec succès.")
            return redirect('liste_utilisateurs')
    else:
        user_form   = UserCreerForm()
        profil_form = ProfilRoleForm()

    return render(request, 'app_utilisateurs/form.html', {
        'user_form':   user_form,
        'profil_form': profil_form,
        'action':      'Créer',
        'role': 'admin',
    })


# ─── Modifier un utilisateur ──────────────────────────────────────────────────

@login_required
def modifier_utilisateur(request, pk):
    if not _require_admin(request):
        messages.error(request, "Accès réservé aux administrateurs.")
        return redirect('dashboard')

    utilisateur = get_object_or_404(User, pk=pk)
    profil, _   = Profil.objects.get_or_create(user=utilisateur)

    if request.method == 'POST':
        user_form   = UserModifierForm(request.POST, instance=utilisateur)
        profil_form = ProfilRoleForm(request.POST, instance=profil)
        if user_form.is_valid() and profil_form.is_valid():
            user = user_form.save(commit=False)
            # Sync is_staff avec le rôle admin
            user.is_staff = (profil_form.cleaned_data.get('role') == 'admin')
            user.save()
            profil_form.save()
            messages.success(request, f"Profil de « {utilisateur.get_full_name() or utilisateur.username} » mis à jour.")
            return redirect('liste_utilisateurs')
    else:
        user_form   = UserModifierForm(instance=utilisateur)
        profil_form = ProfilRoleForm(instance=profil)

    return render(request, 'app_utilisateurs/form.html', {
        'user_form':   user_form,
        'profil_form': profil_form,
        'action':      'Modifier',
        'utilisateur': utilisateur,
        'role': 'admin',
    })


# ─── Réinitialiser le mot de passe ───────────────────────────────────────────

@login_required
def reset_mot_de_passe(request, pk):
    if not _require_admin(request):
        messages.error(request, "Accès réservé aux administrateurs.")
        return redirect('dashboard')

    utilisateur = get_object_or_404(User, pk=pk)

    if request.method == 'POST':
        form = MotDePasseResetForm(request.POST)
        if form.is_valid():
            utilisateur.set_password(form.cleaned_data['password1'])
            utilisateur.save()
            messages.success(request, f"Mot de passe de « {utilisateur.username} » réinitialisé.")
            return redirect('liste_utilisateurs')
    else:
        form = MotDePasseResetForm()

    return render(request, 'app_utilisateurs/reset_mdp.html', {
        'form': form,
        'utilisateur': utilisateur,
        'role': 'admin',
    })


# ─── Supprimer un utilisateur ─────────────────────────────────────────────────

@login_required
def supprimer_utilisateur(request, pk):
    if not _require_admin(request):
        messages.error(request, "Accès réservé aux administrateurs.")
        return redirect('dashboard')

    utilisateur = get_object_or_404(User, pk=pk)

    # Empêcher la suppression de son propre compte
    if utilisateur == request.user:
        messages.error(request, "Vous ne pouvez pas supprimer votre propre compte.")
        return redirect('liste_utilisateurs')

    if request.method == 'POST':
        nom = utilisateur.get_full_name() or utilisateur.username
        utilisateur.delete()
        messages.success(request, f"Utilisateur « {nom} » supprimé.")
        return redirect('liste_utilisateurs')

    return render(request, 'app_utilisateurs/confirmer_suppression.html', {
        'utilisateur': utilisateur,
        'role': 'admin',
    })


# ─── Activer / Désactiver A2F ─────────────────────────────────────────────────

@login_required
def toggle_a2f(request, pk):
    if not _require_admin(request):
        messages.error(request, "Accès réservé aux administrateurs.")
        return redirect('dashboard')

    utilisateur = get_object_or_404(User, pk=pk)

    if request.method == 'POST':
        try:
            from app_authentification.models import ProfilA2F
            profil_a2f, created = ProfilA2F.objects.get_or_create(user=utilisateur)
            if profil_a2f.a2f_active:
                profil_a2f.a2f_active    = False
                profil_a2f.setup_complet = False
                profil_a2f.secret        = ''
                profil_a2f.save()
                messages.success(request, f"A2F désactivée pour {utilisateur.username}.")
            else:
                messages.info(request, f"L'utilisateur doit activer l'A2F lui-même depuis son profil.")
        except Exception as e:
            messages.error(request, f"Erreur : {e}")

    return redirect('liste_utilisateurs')