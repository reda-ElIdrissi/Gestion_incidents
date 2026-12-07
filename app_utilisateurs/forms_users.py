from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm
from app_incidents.models import Profil, Zone


class UserCreerForm(UserCreationForm):
    """Formulaire de création d'un nouvel utilisateur + profil."""
    first_name = forms.CharField(
        max_length=50, label="Prénom",
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Prénom'}),
    )
    last_name = forms.CharField(
        max_length=50, label="Nom",
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Nom de famille'}),
    )
    email = forms.EmailField(
        required=False, label="Email",
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'prenom.nom@example.com'}),
    )

    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email', 'password1', 'password2']
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Identifiant de connexion'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password1'].widget = forms.PasswordInput(
            attrs={'class': 'form-control', 'placeholder': 'Mot de passe'}
        )
        self.fields['password2'].widget = forms.PasswordInput(
            attrs={'class': 'form-control', 'placeholder': 'Confirmer le mot de passe'}
        )
        self.fields['password1'].label = "Mot de passe"
        self.fields['password2'].label = "Confirmation"
        # Messages d'aide simplifiés
        self.fields['username'].help_text = "Lettres, chiffres et @/./+/-/_ uniquement."
        self.fields['password1'].help_text = "8 caractères minimum."
        self.fields['password2'].help_text = ""


class UserModifierForm(forms.ModelForm):
    """Formulaire de modification des infos de base d'un utilisateur."""
    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email', 'is_active']
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name':  forms.TextInput(attrs={'class': 'form-control'}),
            'email':      forms.EmailInput(attrs={'class': 'form-control'}),
            'is_active':  forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
        labels = {
            'first_name': 'Prénom',
            'last_name':  'Nom',
            'email':      'Email',
            'is_active':  'Compte actif',
        }


class ProfilRoleForm(forms.ModelForm):
    """Formulaire de gestion du rôle, spécialité et zone d'un profil."""
    class Meta:
        model = Profil
        fields = ['role', 'telephone', 'specialite', 'zone', 'disponible']
        widgets = {
            'role':       forms.Select(attrs={'class': 'form-select'}),
            'telephone':  forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+212 6XX XXX XXX'}),
            'specialite': forms.Select(attrs={'class': 'form-select'}),
            'zone':       forms.Select(attrs={'class': 'form-select'}),
            'disponible': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
        labels = {
            'role':       'Rôle / Permission',
            'telephone':  'Téléphone',
            'specialite': 'Spécialité technique',
            'zone':       'Zone d\'intervention',
            'disponible': 'Disponible pour intervention',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['zone'].queryset = Zone.objects.all().order_by('nom')
        self.fields['zone'].empty_label = "— Toutes zones —"
        self.fields['zone'].required = False
        self.fields['specialite'].required = False


class MotDePasseResetForm(forms.Form):
    """Formulaire de réinitialisation du mot de passe par l'admin."""
    password1 = forms.CharField(
        label="Nouveau mot de passe",
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
        min_length=8,
    )
    password2 = forms.CharField(
        label="Confirmer le mot de passe",
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
    )

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get('password1')
        p2 = cleaned.get('password2')
        if p1 and p2 and p1 != p2:
            raise forms.ValidationError("Les deux mots de passe ne correspondent pas.")
        return cleaned