from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


class Zone(models.Model):
    nom = models.CharField(max_length=100)
    arrondissement = models.CharField(max_length=100)
    responsable = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='zones')

    def __str__(self):
        return f"{self.nom} ({self.arrondissement})"

    class Meta:
        verbose_name = "Zone"
        ordering = ['nom']


class Profil(models.Model):
    ROLE_CHOICES = [
        ('admin', 'Administrateur'),
        ('superviseur', 'Superviseur / Dispatcher'),
        ('technicien', 'Technicien Terrain'),
        ('manager', 'Manager / Direction'),
        ('citoyen', 'Citoyen'),
    ]
    SPECIALITE_CHOICES = [
        ('eau', 'Réseau eau potable'),
        ('elec', 'Réseau électrique'),
        ('poly', 'Polyvalent'),
    ]
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profil')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='citoyen')
    telephone = models.CharField(max_length=20, blank=True)
    specialite = models.CharField(max_length=10, choices=SPECIALITE_CHOICES, blank=True)
    zone = models.ForeignKey(Zone, on_delete=models.SET_NULL, null=True, blank=True, related_name='techniciens')
    disponible = models.BooleanField(default=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    photo = models.ImageField(upload_to='profils/', blank=True, null=True)

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} ({self.get_role_display()})"

    class Meta:
        verbose_name = "Profil"


class Incident(models.Model):
    CATEGORIE_CHOICES = [
        ('eau', 'Eau potable (AEP)'),
        ('elec', 'Électricité'),
        ('voirie', 'Voirie / Infrastructure'),
    ]
    TYPE_CHOICES = [
        ('fuite_mineure', 'Fuite mineure'),
        ('fuite_majeure', 'Fuite majeure'),
        ('rupture', 'Rupture canalisation'),
        ('coupure_aep', 'Coupure AEP'),
        ('baisse_pression', 'Baisse de pression'),
        ('panne_bt', 'Panne électrique BT'),
        ('panne_ht', 'Panne électrique HT'),
        ('court_circuit', 'Court-circuit'),
        ('coupure_quartier', 'Coupure de quartier'),
        ('compteur', 'Problème compteur'),
        ('maintenance', 'Maintenance préventive'),
        ('inspection', 'Inspection planifiée'),
        ('autre', 'Autre'),
    ]
    PRIORITE_CHOICES = [
        ('P1', 'P1 — Urgence'),
        ('P2', 'P2 — Critique'),
        ('P3', 'P3 — Modéré'),
        ('P4', 'P4 — Normal'),
    ]
    STATUT_CHOICES = [
        ('ouvert', 'Ouvert'),
        ('analyse', 'En cours d\'analyse'),
        ('assigne', 'Assigné'),
        ('intervention', 'En intervention'),
        ('resolu', 'Résolu'),
        ('cloture', 'Clôturé'),
    ]

    titre = models.CharField(max_length=200)
    categorie = models.CharField(max_length=10, choices=CATEGORIE_CHOICES)
    type_incident = models.CharField(max_length=30, choices=TYPE_CHOICES)
    priorite = models.CharField(max_length=2, choices=PRIORITE_CHOICES, default='P3')
    statut = models.CharField(max_length=15, choices=STATUT_CHOICES, default='ouvert')
    description = models.TextField()
    latitude = models.FloatField()
    longitude = models.FloatField()
    adresse = models.CharField(max_length=300, blank=True)
    zone = models.ForeignKey(Zone, on_delete=models.SET_NULL, null=True, blank=True, related_name='app_incidents')
    declarant = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='incidents_declares')
    technicien_assigne = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='incidents_assignes')
    cree_le = models.DateTimeField(default=timezone.now)
    mis_a_jour_le = models.DateTimeField(auto_now=True)
    resolu_le = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"[{self.priorite}] {self.titre} — {self.get_statut_display()}"

    @property
    def priorite_color(self):
        return {'P1': '#E24B4A', 'P2': '#EF9F27', 'P3': '#378ADD', 'P4': '#639922'}.get(self.priorite, '#888')

    @property
    def statut_badge(self):
        colors = {
            'ouvert': 'secondary', 'analyse': 'warning', 'assigne': 'info',
            'intervention': 'warning', 'resolu': 'success', 'cloture': 'success',
        }
        return colors.get(self.statut, 'secondary')

    class Meta:
        verbose_name = "Incident"
        ordering = ['-cree_le']


class PhotoIncident(models.Model):
    incident = models.ForeignKey(Incident, on_delete=models.CASCADE, related_name='photos')
    image = models.ImageField(upload_to='app_incidents/')
    legende = models.CharField(max_length=200, blank=True)
    uploadee_le = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Photo #{self.pk} — {self.incident.titre}"


class HistoriqueStatut(models.Model):
    incident = models.ForeignKey(Incident, on_delete=models.CASCADE, related_name='historique')
    ancien_statut = models.CharField(max_length=15, blank=True)
    nouveau_statut = models.CharField(max_length=15)
    commentaire = models.TextField(blank=True)
    modifie_par = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    modifie_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['modifie_le']


class Intervention(models.Model):
    incident = models.ForeignKey(Incident, on_delete=models.CASCADE, related_name='interventions')
    technicien = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='interventions')
    debut = models.DateTimeField(null=True, blank=True)
    fin = models.DateTimeField(null=True, blank=True)
    actions_realisees = models.TextField(blank=True)
    materiel_utilise = models.TextField(blank=True)
    observations = models.TextField(blank=True)

    @property
    def duree_minutes(self):
        if self.debut and self.fin:
            return int((self.fin - self.debut).total_seconds() / 60)
        return None

    def __str__(self):
        return f"Intervention sur {self.incident.titre}"
