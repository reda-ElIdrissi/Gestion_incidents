from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.models import User
from django.contrib import messages
# Import différé des tâches Celery — robuste quel que soit le nom de l app
def _get_task(name):
    """Importer une tâche Celery par son nom court, indépendamment du nom de l app."""
    try:
        from app_incidentsp import tasks as t
        return getattr(t, name, None)
    except ImportError:
        try:
            from app_incidents import tasks as t
            return getattr(t, name, None)
        except ImportError:
            return None
from django.http import JsonResponse
from django.db.models import Q, Count
from django.utils import timezone
from django.views.decorators.http import require_POST
import json

from .models import Incident, Zone, Profil, HistoriqueStatut, Intervention, PhotoIncident
from .forms import (IncidentForm, PhotoForm, StatutForm, AffectationForm,
                    InterventionForm, ProfilForm, FiltreIncidentForm)


def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            return redirect('dashboard')
        messages.error(request, 'Identifiants incorrects.')
    return render(request, 'app_incidents/login.html')


def logout_view(request):
    logout(request)
    return redirect('login')


@login_required
def dashboard(request):
    # Résolution du rôle — robuste contre profil manquant et superuser
    if request.user.is_superuser:
        role = 'admin'
    else:
        try:
            role = request.user.profil.role
        except Exception:
            role = 'citoyen'
    if role == 'technicien':
        incidents = Incident.objects.filter(technicien_assigne=request.user).select_related('zone', 'declarant')
    elif role == 'citoyen':
        incidents = Incident.objects.filter(declarant=request.user).select_related('zone')
    else:
        incidents = Incident.objects.all().select_related('zone', 'declarant', 'technicien_assigne')

    stats = {
        'total': incidents.count(),
        'ouverts': incidents.filter(statut='ouvert').count(),
        'en_cours': incidents.filter(statut__in=['analyse', 'assigne', 'intervention']).count(),
        'resolus': incidents.filter(statut__in=['resolu', 'cloture']).count(),
        'p1': incidents.filter(priorite='P1').count(),
    }
    recents = incidents[:8]
    incidents_json = _incidents_to_json(incidents)
    techniciens = _techniciens_json()
    zones = Zone.objects.all()
    return render(request, 'app_incidents/dashboard.html', {
        'stats': stats, 'recents': recents,
        'incidents_json': incidents_json,
        'techniciens_json': techniciens,
        'zones': zones, 'role': role,
    })


@login_required
def liste_incidents(request):
    # Résolution du rôle — robuste contre profil manquant et superuser
    if request.user.is_superuser:
        role = 'admin'
    else:
        try:
            role = request.user.profil.role
        except Exception:
            role = 'citoyen'
    form = FiltreIncidentForm(request.GET)
    if role == 'technicien':
        qs = Incident.objects.filter(technicien_assigne=request.user)
    elif role == 'citoyen':
        qs = Incident.objects.filter(declarant=request.user)
    else:
        qs = Incident.objects.all()

    if form.is_valid():
        if form.cleaned_data.get('statut'):
            qs = qs.filter(statut=form.cleaned_data['statut'])
        if form.cleaned_data.get('priorite'):
            qs = qs.filter(priorite=form.cleaned_data['priorite'])
        if form.cleaned_data.get('categorie'):
            qs = qs.filter(categorie=form.cleaned_data['categorie'])
        if form.cleaned_data.get('q'):
            q = form.cleaned_data['q']
            qs = qs.filter(Q(titre__icontains=q) | Q(adresse__icontains=q) | Q(description__icontains=q))

    qs = qs.select_related('zone', 'declarant', 'technicien_assigne').order_by('-cree_le')
    return render(request, 'app_incidents/liste.html', {'app_incidents': qs, 'form': form, 'role': role})


@login_required
def creer_incident(request):
    if request.method == 'POST':
        form = IncidentForm(request.POST)
        photo_form = PhotoForm(request.POST, request.FILES)
        if form.is_valid():
            incident = form.save(commit=False)
            incident.declarant = request.user
            incident.save()
            HistoriqueStatut.objects.create(
                incident=incident, nouveau_statut='ouvert',
                commentaire='Incident créé', modifie_par=request.user
            )
            if request.FILES.get('image'):
                photo = PhotoIncident(incident=incident)
                photo.image = request.FILES['image']
                photo.legende = request.POST.get('legende', '')
                photo.save()
            messages.success(request, f'Incident #{incident.pk} créé avec succès.')
            # Notifier tous les clients WebSocket en temps réel
            try:
                task = _get_task('notifier_nouvel_incident')
                if task: task.delay(incident.pk)
            except Exception:
                pass
            return redirect('detail_incident', pk=incident.pk)
    else:
        form = IncidentForm()   # Pas de valeurs par défaut : le JS gère la localisation
        photo_form = PhotoForm()

    zones = Zone.objects.all()
    return render(request, 'app_incidents/creer.html', {'form': form, 'photo_form': photo_form, 'zones': zones})


@login_required
def detail_incident(request, pk):
    incident = get_object_or_404(Incident, pk=pk)
    # Résolution du rôle — robuste contre profil manquant et superuser
    if request.user.is_superuser:
        role = 'admin'
    else:
        try:
            role = request.user.profil.role
        except Exception:
            role = 'citoyen'

    # Citoyen ne voit que ses propres app_incidents
    if role == 'citoyen' and incident.declarant != request.user:
        messages.error(request, 'Accès refusé.')
        return redirect('dashboard')

    statut_form = StatutForm(instance=incident)
    affectation_form = AffectationForm(instance=incident)
    intervention_form = InterventionForm()
    photo_form = PhotoForm()

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'changer_statut' and role in ['admin', 'superviseur', 'technicien']:
            ancien = incident.statut
            statut_form = StatutForm(request.POST, instance=incident)
            if statut_form.is_valid():
                incident = statut_form.save()
                if incident.statut in ['resolu', 'cloture']:
                    incident.resolu_le = timezone.now()
                    incident.save()
                HistoriqueStatut.objects.create(
                    incident=incident, ancien_statut=ancien,
                    nouveau_statut=incident.statut,
                    commentaire=request.POST.get('commentaire', ''),
                    modifie_par=request.user
                )
                messages.success(request, 'Statut mis à jour.')
                try:
                    task = _get_task('notifier_statut')
                    if task: task.delay(incident.pk, incident.statut, incident.get_statut_display())
                except Exception:
                    pass

        elif action == 'affecter' and role in ['admin', 'superviseur']:
            aff_form = AffectationForm(request.POST, instance=incident)
            if aff_form.is_valid():
                ancien = incident.statut
                incident = aff_form.save(commit=False)
                if incident.technicien_assigne and incident.statut == 'ouvert':
                    incident.statut = 'assigne'
                incident.save()
                HistoriqueStatut.objects.create(
                    incident=incident, ancien_statut=ancien,
                    nouveau_statut=incident.statut,
                    commentaire=f"Affecté à {incident.technicien_assigne}",
                    modifie_par=request.user
                )
                messages.success(request, f'Incident affecté à {incident.technicien_assigne}.')

        elif action == 'intervention' and role in ['admin', 'superviseur', 'technicien']:
            int_form = InterventionForm(request.POST)
            if int_form.is_valid():
                interv = int_form.save(commit=False)
                interv.incident = incident
                interv.technicien = request.user
                interv.debut = timezone.now()
                interv.fin = timezone.now()
                interv.save()
                messages.success(request, 'Rapport d\'intervention enregistré.')

        elif action == 'photo':
            pf = PhotoForm(request.POST, request.FILES)
            if pf.is_valid() and request.FILES.get('image'):
                photo = pf.save(commit=False)
                photo.incident = incident
                photo.save()
                messages.success(request, 'Photo ajoutée.')

        elif action == 'maj_coords' and role in ['admin', 'superviseur']:
            try:
                lat = float(request.POST.get('latitude', '').replace(',', '.'))
                lng = float(request.POST.get('longitude', '').replace(',', '.'))
                # Validation bounding box Maroc
                if 27.0 <= lat <= 36.0 and -14.0 <= lng <= -1.0:
                    incident.latitude  = lat
                    incident.longitude = lng
                    adresse = request.POST.get('adresse', '').strip()
                    if adresse:
                        incident.adresse = adresse
                    # Inclure mis_a_jour_le pour que auto_now soit pris en compte
                    incident.save(update_fields=['latitude', 'longitude', 'adresse', 'mis_a_jour_le'])
                    incident.refresh_from_db()  # Recharger depuis DB pour éviter cache ORM
                    HistoriqueStatut.objects.create(
                        incident=incident,
                        ancien_statut=incident.statut,
                        nouveau_statut=incident.statut,
                        commentaire=f'Coordonnées GPS mises à jour : {lat:.5f}, {lng:.5f}',
                        modifie_par=request.user
                    )
                    messages.success(request, f'Coordonnées mises à jour : {lat:.5f}, {lng:.5f}')
                    try:
                        task = _get_task('broadcast_position_tech')
                        if task: task.delay(incident.declarant.profil.pk if hasattr(incident.declarant, 'profil') else 0)
                    except Exception:
                        pass
                    return redirect('detail_incident', pk=pk)
                else:
                    messages.error(request, 'Coordonnées hors du territoire Maroc (lat 27–36, lng -14 à -1).')
            except (ValueError, TypeError):
                messages.error(request, 'Coordonnées invalides. Veuillez cliquer sur la carte.')

        return redirect('detail_incident', pk=pk)

    techniciens = User.objects.filter(profil__role='technicien').select_related('profil')
    return render(request, 'app_incidents/detail.html', {
        'incident': incident, 'role': role,
        'statut_form': statut_form, 'affectation_form': affectation_form,
        'intervention_form': intervention_form, 'photo_form': photo_form,
        'techniciens': techniciens,
    })


@login_required
def carte(request):
    # Résolution du rôle — robuste contre profil manquant et superuser
    if request.user.is_superuser:
        role = 'admin'
    else:
        try:
            role = request.user.profil.role
        except Exception:
            role = 'citoyen'
    if role == 'technicien':
        incidents = Incident.objects.filter(technicien_assigne=request.user)
    elif role == 'citoyen':
        incidents = Incident.objects.filter(declarant=request.user)
    else:
        incidents = Incident.objects.exclude(statut='cloture')

    incidents_json = _incidents_to_json(incidents)
    techniciens_json = _techniciens_json()
    return render(request, 'app_incidents/carte.html', {
        'incidents_json': incidents_json,
        'techniciens_json': techniciens_json,
        'role': role,
    })


@login_required
def stats(request):
    # Résolution du rôle — robuste contre profil manquant et superuser
    if request.user.is_superuser:
        role = 'admin'
    else:
        try:
            role = request.user.profil.role
        except Exception:
            role = 'citoyen'
    if role not in ['admin', 'superviseur', 'manager']:
        return redirect('dashboard')
    all_incidents = Incident.objects.all()
    par_priorite = list(all_incidents.values('priorite').annotate(total=Count('id')))
    par_statut = list(all_incidents.values('statut').annotate(total=Count('id')))
    par_categorie = list(all_incidents.values('categorie').annotate(total=Count('id')))
    par_zone = list(all_incidents.values('zone__nom').annotate(total=Count('id')))
    return render(request, 'app_incidents/stats.html', {
        'par_priorite': json.dumps(par_priorite),
        'par_statut': json.dumps(par_statut),
        'par_categorie': json.dumps(par_categorie),
        'par_zone': json.dumps(par_zone),
        'total': all_incidents.count(),
        'resolus': all_incidents.filter(statut__in=['resolu', 'cloture']).count(),
        'p1_urgents': all_incidents.filter(priorite='P1', statut__in=['ouvert', 'analyse', 'assigne', 'intervention']).count(),
    })


@login_required
def profil_view(request):
    user = request.user
    profil, _ = Profil.objects.get_or_create(user=user)
    if request.method == 'POST':
        form = ProfilForm(request.POST, request.FILES, instance=profil)
        if form.is_valid():
            form.save()
            messages.success(request, 'Profil mis à jour.')
            return redirect('profil')
    else:
        form = ProfilForm(instance=profil)
    return render(request, 'app_incidents/profil.html', {'form': form, 'profil': profil})


# ── API JSON ──────────────────────────────────────────────────────────────────
def api_incidents(request):
    incidents = Incident.objects.exclude(statut='cloture')
    data = _incidents_to_json(incidents)
    return JsonResponse({'app_incidents': json.loads(data)})


def api_techniciens(request):
    data = json.loads(_techniciens_json())
    return JsonResponse({'techniciens': data})


@login_required
def api_maj_position(request):
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'Methode non autorisee'}, status=405)
    try:
        body = json.loads(request.body)
        lat = float(body.get('latitude', 0))
        lng = float(body.get('longitude', 0))
        disponible = bool(body.get('disponible', True))
        if not (27.0 <= lat <= 36.0 and -14.0 <= lng <= -1.0):
            return JsonResponse({'ok': False, 'error': 'Coordonnees hors Maroc'}, status=400)
        profil, _ = Profil.objects.get_or_create(user=request.user)
        profil.latitude   = lat
        profil.longitude  = lng
        profil.disponible = disponible
        profil.save(update_fields=['latitude', 'longitude', 'disponible'])
        # Broadcast temps réel via WebSocket
        try:
            task = _get_task('broadcast_position_tech')
            if task: task.delay(profil.pk)
        except Exception:
            pass
        return JsonResponse({
            'ok': True, 'lat': lat, 'lng': lng,
            'disponible': disponible,
            'nom': request.user.get_full_name() or request.user.username,
        })
    except (ValueError, TypeError, json.JSONDecodeError) as e:
        return JsonResponse({'ok': False, 'error': str(e)}, status=400)


@login_required
def position_techniciens(request):
    try:
        role = request.user.profil.role
    except Exception:
        role = 'citoyen'
    if request.user.is_superuser:
        role = 'admin'

    techniciens = Profil.objects.filter(
        role='technicien'
    ).select_related('user', 'zone').order_by('disponible', 'user__last_name')

    tech_list = []
    for p in techniciens:
        tech_list.append({
            'id': p.user.pk,
            'nom': p.user.get_full_name() or p.user.username,
            'specialite': p.get_specialite_display() if p.specialite else '-',
            'zone': p.zone.nom if p.zone else '-',
            'disponible': p.disponible,
            'lat': p.latitude,
            'lng': p.longitude,
            'has_pos': bool(p.latitude and p.longitude),
        })

    incidents_actifs = Incident.objects.filter(
        statut__in=['ouvert', 'analyse', 'assigne', 'intervention']
    ).select_related('zone', 'technicien_assigne')

    return render(request, 'app_incidents/position_techniciens.html', {
        'techniciens': tech_list,
        'techniciens_json': json.dumps(tech_list),
        'incidents_json': _incidents_to_json(incidents_actifs),
        'nb_dispo': sum(1 for t in tech_list if t['disponible']),
        'nb_total': len(tech_list),
        'nb_avec_pos': sum(1 for t in tech_list if t['has_pos']),
        'role': role,
    })


# ── Helpers ──────────────────────────────────────────────────────────────────
def _incidents_to_json(qs):
    data = []
    for inc in qs.select_related('zone', 'declarant', 'technicien_assigne'):
        data.append({
            'id': inc.pk,
            'titre': inc.titre,
            'categorie': inc.get_categorie_display(),
            'type': inc.get_type_incident_display(),
            'priorite': inc.priorite,
            'statut': inc.get_statut_display(),
            'statut_code': inc.statut,
            'lat': inc.latitude,
            'lng': inc.longitude,
            'adresse': inc.adresse,
            'zone': inc.zone.nom if inc.zone else '',
            'declarant': inc.declarant.get_full_name() or inc.declarant.username if inc.declarant else '',
            'technicien': inc.technicien_assigne.get_full_name() if inc.technicien_assigne else '',
            'color': inc.priorite_color,
            'cree_le': inc.cree_le.strftime('%d/%m/%Y %H:%M'),
        })
    return json.dumps(data)


def _techniciens_json():
    data = []
    for p in Profil.objects.filter(role='technicien').select_related('user', 'zone'):
        if p.latitude and p.longitude:
            data.append({
                'id': p.user.pk,
                'nom': p.user.get_full_name() or p.user.username,
                'specialite': p.get_specialite_display(),
                'disponible': p.disponible,
                'lat': p.latitude,
                'lng': p.longitude,
                'zone': p.zone.nom if p.zone else '',
            })
    return json.dumps(data)