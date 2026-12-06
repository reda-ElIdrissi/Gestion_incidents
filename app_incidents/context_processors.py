def user_role(request):
    """
    Injecte user_role et user_role_display dans tous les templates.
    - Cherche dans request.user.profil.role
    - Fallback sur is_superuser → admin
    - Fallback sur is_staff → superviseur
    - Crée le profil manquant automatiquement si l'utilisateur est authentifié
    """
    role = ''
    role_display = 'Utilisateur'

    ROLE_LABELS = {
        'admin':       'Administrateur',
        'superviseur': 'Superviseur',
        'technicien':  'Technicien',
        'manager':     'Manager',
        'citoyen':     'Citoyen',
    }

    if not request.user.is_authenticated:
        return {'user_role': role, 'user_role_display': role_display}

    # 1. Superuser Django → toujours admin
    if request.user.is_superuser:
        role = 'admin'

    else:
        # 2. Chercher le profil existant
        try:
            profil = request.user.profil
            role = profil.role or ''
        except Exception:
            profil = None
            role = ''

        # 3. Profil introuvable ou rôle vide → créer/corriger automatiquement
        if not role:
            try:
                from app_incidents.models import Profil
                profil, created = Profil.objects.get_or_create(user=request.user)
                if not profil.role:
                    # Fallback is_staff → superviseur, sinon citoyen
                    default_role = 'superviseur' if request.user.is_staff else 'citoyen'
                    profil.role = default_role
                    profil.save(update_fields=['role'])
                role = profil.role
            except Exception:
                role = 'citoyen'

    role_display = ROLE_LABELS.get(role, 'Utilisateur')
    return {'user_role': role, 'user_role_display': role_display}