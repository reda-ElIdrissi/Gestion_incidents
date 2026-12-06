from django.contrib import admin
from .models import Incident, Zone, Profil, PhotoIncident, HistoriqueStatut, Intervention

@admin.register(Zone)
class ZoneAdmin(admin.ModelAdmin):
    list_display = ['nom', 'arrondissement', 'responsable']

@admin.register(Profil)
class ProfilAdmin(admin.ModelAdmin):
    list_display = ['user', 'role', 'specialite', 'zone', 'disponible']
    list_filter = ['role', 'specialite', 'disponible']

@admin.register(Incident)
class IncidentAdmin(admin.ModelAdmin):
    list_display = ['titre', 'priorite', 'statut', 'categorie', 'zone', 'declarant', 'cree_le']
    list_filter = ['priorite', 'statut', 'categorie']
    search_fields = ['titre', 'adresse', 'description']

admin.site.register(PhotoIncident)
admin.site.register(HistoriqueStatut)
admin.site.register(Intervention)
