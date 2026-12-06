def user_role(request):
    """
    Injecte la variable 'user_role' dans tous les templates.
    Sécurisé même si le profil n'existe pas.
    """
    role = ''
    if request.user.is_authenticated:
        if request.user.is_superuser:
            role = 'admin'
        else:
            try:
                role = request.user.profil.role
            except Exception:
                role = ''
    return {'user_role': role}