from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.forms import UserCreationForm
from .models import Incident, PhotoIncident, HistoriqueStatut, Profil, Zone, Intervention


class IncidentForm(forms.ModelForm):
    latitude = forms.FloatField(
        widget=forms.HiddenInput(),
        error_messages={'required': 'Veuillez placer l\'incident sur la carte.'}
    )
    longitude = forms.FloatField(
        widget=forms.HiddenInput(),
        error_messages={'required': 'Veuillez placer l\'incident sur la carte.'}
    )

    class Meta:
        model = Incident
        fields = ['titre', 'categorie', 'type_incident', 'priorite', 'description', 'adresse', 'latitude', 'longitude', 'zone']
        widgets = {
            'titre': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ex. : ordinateur portable qui ne démarre plus'}),
            'categorie': forms.Select(attrs={'class': 'form-select', 'id': 'id_categorie'}),
            'type_incident': forms.Select(attrs={'class': 'form-select', 'id': 'id_type_incident'}),
            'priorite': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Décrivez l\'anomalie constatée...'}),
            'adresse': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Adresse ou repère (facultatif)'}),
            'zone': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['zone'].queryset = Zone.objects.all()
        self.fields['zone'].empty_label = "— Sélectionner une zone —"
        self.fields['zone'].required = False
        for f in ['titre', 'categorie', 'type_incident', 'description']:
            self.fields[f].required = True

    def clean_latitude(self):
        lat = self.cleaned_data.get('latitude')
        if lat is None:
            raise forms.ValidationError("Veuillez localiser l'incident sur la carte.")
        # Bounding box Maroc (validation serveur)
        if not (27.0 <= lat <= 36.0):
            raise forms.ValidationError("Coordonnée latitude invalide pour le Maroc.")
        return lat

    def clean_longitude(self):
        lng = self.cleaned_data.get('longitude')
        if lng is None:
            raise forms.ValidationError("Veuillez localiser l'incident sur la carte.")
        if not (-14.0 <= lng <= -1.0):
            raise forms.ValidationError("Coordonnée longitude invalide pour le Maroc.")
        return lng


class PhotoForm(forms.ModelForm):
    class Meta:
        model = PhotoIncident
        fields = ['image', 'legende']
        widgets = {
            'image': forms.FileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
            'legende': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Description de la photo'}),
        }


class StatutForm(forms.ModelForm):
    commentaire = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Commentaire (facultatif)'}),
        required=False
    )

    class Meta:
        model = Incident
        fields = ['statut']
        widgets = {'statut': forms.Select(attrs={'class': 'form-select'})}


class AffectationForm(forms.ModelForm):
    class Meta:
        model = Incident
        fields = ['technicien_assigne']
        widgets = {'technicien_assigne': forms.Select(attrs={'class': 'form-select'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        techs = User.objects.filter(profil__role='technicien', profil__disponible=True).select_related('profil')
        self.fields['technicien_assigne'].queryset = techs
        self.fields['technicien_assigne'].label = "Technicien"
        self.fields['technicien_assigne'].empty_label = "— Choisir un technicien —"


class InterventionForm(forms.ModelForm):
    class Meta:
        model = Intervention
        fields = ['actions_realisees', 'materiel_utilise', 'observations']
        widgets = {
            'actions_realisees': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'materiel_utilise': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'observations': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
        }


class ProfilForm(forms.ModelForm):
    class Meta:
        model = Profil
        fields = ['telephone', 'specialite', 'zone', 'disponible', 'photo']
        widgets = {
            'telephone': forms.TextInput(attrs={'class': 'form-control'}),
            'specialite': forms.Select(attrs={'class': 'form-select'}),
            'zone': forms.Select(attrs={'class': 'form-select'}),
            'disponible': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'photo': forms.FileInput(attrs={'class': 'form-control'}),
        }


class FiltreIncidentForm(forms.Form):
    statut = forms.ChoiceField(choices=[('', 'Tous les statuts')] + Incident.STATUT_CHOICES, required=False,
                               widget=forms.Select(attrs={'class': 'form-select form-select-sm'}))
    priorite = forms.ChoiceField(choices=[('', 'Toutes priorités')] + Incident.PRIORITE_CHOICES, required=False,
                                 widget=forms.Select(attrs={'class': 'form-select form-select-sm'}))
    categorie = forms.ChoiceField(choices=[('', 'Toutes catégories')] + Incident.CATEGORIE_CHOICES, required=False,
                                  widget=forms.Select(attrs={'class': 'form-select form-select-sm'}))
    q = forms.CharField(required=False, widget=forms.TextInput(attrs={'class': 'form-control form-control-sm', 'placeholder': 'Rechercher...'}))
