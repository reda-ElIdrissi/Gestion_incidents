import json
from datetime import timedelta
from django.utils import timezone
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

# Import shared_task de façon robuste — fonctionne quel que soit le nom de l app
try:
    from celery import shared_task
except ImportError:
    # Fallback si Celery n est pas installé : décorateur no-op
    def shared_task(*args, **kwargs):
        def decorator(func):
            func.delay = func
            func.apply_async = lambda *a, **kw: func(*a)
            return func
        return decorator if args and callable(args[0]) else decorator


# ── Helper : broadcaster vers tous les clients WebSocket connectés ────────────

def _broadcast(message: dict):
    """Envoyer un message à tous les clients du groupe incidents_map."""
    try:
        channel_layer = get_channel_layer()
        async_to_sync(channel_layer.group_send)('incidents_map', message)
    except Exception as e:
        print(f'[Celery] Broadcast error: {e}')


# ── Tâche 1 : Broadcast positions + app_incidents toutes les 10s ─────────────────

@shared_task(name='app_incidents.tasks.broadcast_positions')
def broadcast_positions():
    """
    Tâche périodique : récupère toutes les positions techniciens
    et app_incidents actifs, et les diffuse via WebSocket.
    """
    from app_incidents.models import Incident, Profil

    incidents = []
    for inc in Incident.objects.exclude(statut='cloture').select_related('zone', 'technicien_assigne'):
        incidents.append({
            'id':       inc.pk,
            'titre':    inc.titre,
            'priorite': inc.priorite,
            'statut':   inc.statut,
            'statut_display': inc.get_statut_display(),
            'lat':      inc.latitude,
            'lng':      inc.longitude,
            'adresse':  inc.adresse,
            'color':    inc.priorite_color,
            'cree_le':  inc.cree_le.strftime('%d/%m/%Y %H:%M'),
            'technicien': inc.technicien_assigne.get_full_name() if inc.technicien_assigne else '',
        })

    techniciens = []
    for p in Profil.objects.filter(role='technicien').select_related('user', 'zone'):
        if p.latitude and p.longitude:
            techniciens.append({
                'id':         p.user.pk,
                'nom':        p.user.get_full_name() or p.user.username,
                'specialite': p.get_specialite_display() if p.specialite else '',
                'zone':       p.zone.nom if p.zone else '',
                'disponible': p.disponible,
                'lat':        p.latitude,
                'lng':        p.longitude,
            })

    _broadcast({
        'type':        'incidents_update',
        'app_incidents':   incidents,
        'techniciens': techniciens,
        'timestamp':   timezone.now().strftime('%H:%M:%S'),
    })
    return f'{len(incidents)} app_incidents, {len(techniciens)} techniciens broadcastés'


# ── Tâche 2 : Notifier création d'un nouvel incident ─────────────────────────

@shared_task(name='app_incidents.tasks.notifier_nouvel_incident')
def notifier_nouvel_incident(incident_id: int):
    """Appelée depuis la vue creer_incident après save()."""
    from app_incidents.models import Incident
    try:
        inc = Incident.objects.select_related('zone', 'declarant').get(pk=incident_id)
        _broadcast({
            'type': 'incident_nouveau',
            'incident': {
                'id':       inc.pk,
                'titre':    inc.titre,
                'priorite': inc.priorite,
                'statut':   inc.statut,
                'statut_display': inc.get_statut_display(),
                'lat':      inc.latitude,
                'lng':      inc.longitude,
                'adresse':  inc.adresse,
                'color':    inc.priorite_color,
                'cree_le':  inc.cree_le.strftime('%d/%m/%Y %H:%M'),
                'declarant': inc.declarant.get_full_name() if inc.declarant else '',
            }
        })
    except Incident.DoesNotExist:
        pass


# ── Tâche 3 : Notifier changement de statut ──────────────────────────────────

@shared_task(name='app_incidents.tasks.notifier_statut')
def notifier_statut(incident_id: int, statut: str, statut_display: str):
    """Appelée depuis detail_incident après changement de statut."""
    _broadcast({
        'type':          'incident_statut',
        'id':            incident_id,
        'statut':        statut,
        'statut_display': statut_display,
    })


# ── Tâche 4 : Broadcast position d'un technicien ─────────────────────────────

@shared_task(name='app_incidents.tasks.broadcast_position_tech')
def broadcast_position_tech(profil_id: int):
    """Appelée depuis api_maj_position après save()."""
    from app_incidents.models import Profil
    try:
        p = Profil.objects.select_related('user', 'zone').get(pk=profil_id)
        _broadcast({
            'type': 'position_update',
            'technicien': {
                'id':         p.user.pk,
                'nom':        p.user.get_full_name() or p.user.username,
                'specialite': p.get_specialite_display() if p.specialite else '',
                'zone':       p.zone.nom if p.zone else '',
                'disponible': p.disponible,
                'lat':        p.latitude,
                'lng':        p.longitude,
            }
        })
    except Profil.DoesNotExist:
        pass


# ── Tâche 5 : Vérification SLA ───────────────────────────────────────────────

@shared_task(name='app_incidents.tasks.verifier_sla')
def verifier_sla():
    """Vérifier les app_incidents qui dépassent leur SLA et alerter."""
    from app_incidents.models import Incident

    SLA_HEURES = {'P1': 4, 'P2': 8, 'P3': 24, 'P4': 72}
    now = timezone.now()
    alertes = []

    for inc in Incident.objects.filter(
        statut__in=['ouvert', 'analyse', 'assigne', 'intervention']
    ):
        sla_h = SLA_HEURES.get(inc.priorite, 24)
        limite = inc.cree_le + timedelta(hours=sla_h)
        restant = (limite - now).total_seconds() / 3600

        if restant < 0:
            alertes.append({'id': inc.pk, 'titre': inc.titre, 'depassement': True,
                           'heures': abs(round(restant, 1))})
        elif restant < 1:
            alertes.append({'id': inc.pk, 'titre': inc.titre, 'depassement': False,
                           'heures': round(restant, 1)})

    if alertes:
        _broadcast({'type': 'sla_alerte', 'alertes': alertes})

    return f'{len(alertes)} alerte(s) SLA'