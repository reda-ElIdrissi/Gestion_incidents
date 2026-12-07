from datetime import timedelta

# Modèles depuis l'app incidents principale
from app_incidents.models import HistoriqueStatut, Incident, Intervention, Profil, Zone
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

# ── Décorateur admin ──────────────────────────────────────────────────────────


def admin_required(view_func):
    """Décorateur : accès réservé au rôle admin ou superuser Django."""

    @login_required
    def wrapper(request, *args, **kwargs):
        is_admin = request.user.is_superuser
        if not is_admin:
            try:
                is_admin = request.user.profil.role == "admin"
            except Exception:
                is_admin = False
        if not is_admin:
            messages.error(request, "Accès réservé aux administrateurs de Majal technologies.")
            return redirect("dashboard")
        return view_func(request, *args, **kwargs)

    return wrapper


# ── Helpers ───────────────────────────────────────────────────────────────────


def _get_stats_globales():
    now = timezone.now()
    return {
        "total_incidents": Incident.objects.count(),
        "en_cours": Incident.objects.filter(
            statut__in=["ouvert", "analyse", "assigne", "intervention"]
        ).count(),
        "resolus": Incident.objects.filter(statut__in=["resolu", "cloture"]).count(),
        "urgences_p1": Incident.objects.filter(
            priorite="P1", statut__in=["ouvert", "analyse", "assigne", "intervention"]
        ).count(),
        "cette_semaine": Incident.objects.filter(
            cree_le__gte=now - timedelta(days=7)
        ).count(),
        "ce_mois": Incident.objects.filter(
            cree_le__gte=now - timedelta(days=30)
        ).count(),
        "total_users": User.objects.count(),
        "users_actifs": User.objects.filter(is_active=True).count(),
        "total_zones": Zone.objects.count(),
        "tech_total": Profil.objects.filter(role="technicien").count(),
        "tech_dispo": Profil.objects.filter(role="technicien", disponible=True).count(),
        "tech_localises": Profil.objects.filter(
            role="technicien", latitude__isnull=False
        ).count(),
    }


# ── Vue d'ensemble ────────────────────────────────────────────────────────────


@admin_required
def index(request):
    stats = _get_stats_globales()

    # Répartition par rôle
    par_role = {
        r: Profil.objects.filter(role=r).count() for r, _ in Profil.ROLE_CHOICES
    }

    # Incidents par priorité
    par_priorite = list(
        Incident.objects.values("priorite")
        .annotate(total=Count("id"))
        .order_by("priorite")
    )

    # Incidents par statut
    par_statut = list(
        Incident.objects.values("statut").annotate(total=Count("id")).order_by("-total")
    )

    # Zones avec stats
    from app_incidents.models import Incident as _Inc
    from django.db.models import OuterRef, Subquery

    zones_qs = Zone.objects.annotate(
        nb_incidents=Count("app_incidents", distinct=True),
        nb_tech=Count("techniciens", distinct=True),
    ).order_by("-nb_incidents")[:8]
    zones = zones_qs

    # Derniers incidents
    derniers = Incident.objects.select_related(
        "declarant", "technicien_assigne", "zone"
    ).order_by("-cree_le")[:10]

    # Activité récente
    activite = HistoriqueStatut.objects.select_related(
        "incident", "modifie_par"
    ).order_by("-modifie_le")[:12]

    # Techniciens
    techniciens = (
        Profil.objects.filter(role="technicien")
        .select_related("user", "zone")
        .annotate(nb_interv=Count("user__interventions"))
        .order_by("-nb_interv")
    )

    return render(
        request,
        "app_administration/index.html",
        {
            "stats": stats,
            "par_role": par_role,
            "par_priorite": par_priorite,
            "par_statut": par_statut,
            "zones": zones,
            "derniers": derniers,
            "activite": activite,
            "techniciens": techniciens,
        },
    )


# ── Gestion des app_utilisateurs ─────────────────────────────────────────────────


@admin_required
def utilisateurs(request):
    q = request.GET.get("q", "").strip()
    role_f = request.GET.get("role", "")

    qs = User.objects.select_related("profil", "profil__zone").order_by(
        "last_name", "first_name"
    )
    if q:
        qs = qs.filter(
            Q(username__icontains=q)
            | Q(first_name__icontains=q)
            | Q(last_name__icontains=q)
            | Q(email__icontains=q)
        )
    if role_f:
        qs = qs.filter(profil__role=role_f)

    compteurs = {
        r: Profil.objects.filter(role=r).count() for r, _ in Profil.ROLE_CHOICES
    }

    return render(
        request,
        "app_administration/utilisateurs.html",
        {
            "app_utilisateurs": qs,
            "q": q,
            "role_f": role_f,
            "role_choices": Profil.ROLE_CHOICES,
            "compteurs": compteurs,
        },
    )


@admin_required
def toggle_user(request, pk):
    """Activer / désactiver un compte utilisateur."""
    if request.method == "POST":
        user = get_object_or_404(User, pk=pk)
        if user == request.user:
            messages.error(
                request, "Vous ne pouvez pas désactiver votre propre compte."
            )
        else:
            user.is_active = not user.is_active
            user.save()
            etat = "activé" if user.is_active else "désactivé"
            messages.success(
                request, f"Compte de {user.get_full_name() or user.username} {etat}."
            )
    return redirect("adm_utilisateurs")


@admin_required
def changer_role(request, pk):
    """Changer le rôle d'un utilisateur."""
    if request.method == "POST":
        user = get_object_or_404(User, pk=pk)
        nouveau_role = request.POST.get("role")
        roles_valides = [r for r, _ in Profil.ROLE_CHOICES]
        if nouveau_role in roles_valides:
            profil, _ = Profil.objects.get_or_create(user=user)
            profil.role = nouveau_role
            profil.save(update_fields=["role"])
            # Sync is_staff avec admin
            user.is_staff = nouveau_role == "admin"
            user.save(update_fields=["is_staff"])
            messages.success(
                request,
                f"Rôle de {user.get_full_name() or user.username} changé en « {profil.get_role_display()} ».",
            )
        else:
            messages.error(request, "Rôle invalide.")
    return redirect("adm_utilisateurs")


# ── Gestion des zones ─────────────────────────────────────────────────────────


@admin_required
def zones(request):
    if request.method == "POST":
        action = request.POST.get("action")
        zone_id = request.POST.get("zone_id")

        if action == "creer":
            nom = request.POST.get("nom", "").strip()
            arr = request.POST.get("arrondissement", "").strip()
            if nom and arr:
                Zone.objects.create(nom=nom, arrondissement=arr)
                messages.success(request, f"Zone « {nom} » créée.")
            else:
                messages.error(request, "Nom et arrondissement sont requis.")

        elif action == "modifier" and zone_id:
            z = get_object_or_404(Zone, pk=zone_id)
            z.nom = request.POST.get("nom", z.nom).strip()
            z.arrondissement = request.POST.get(
                "arrondissement", z.arrondissement
            ).strip()
            z.save()
            messages.success(request, f"Zone « {z.nom} » modifiée.")

        elif action == "supprimer" and zone_id:
            z = get_object_or_404(Zone, pk=zone_id)
            from app_incidents.models import Incident as _IncCheck

            nb_inc = _IncCheck.objects.filter(zone=z).count()
            if nb_inc > 0:
                messages.error(
                    request,
                    f"Impossible : la zone « {z.nom} » contient {nb_inc} incident(s).",
                )
            else:
                nom = z.nom
                z.delete()
                messages.success(request, f"Zone « {nom} » supprimée.")

        return redirect("adm_zones")

    toutes = Zone.objects.annotate(
        nb_incidents=Count("app_incidents", distinct=True),
        nb_tech=Count("techniciens", distinct=True),
    ).order_by("nom")

    return render(
        request,
        "app_administration/zones.html",
        {
            "zones": toutes,
        },
    )


# ── Gestion des incidents ─────────────────────────────────────────────────────


@admin_required
def incidents(request):
    if request.method == "POST":
        action = request.POST.get("action")
        inc_id = request.POST.get("incident_id")
        inc = get_object_or_404(Incident, pk=inc_id)

        if action == "cloturer" and inc.statut != "cloture":
            ancien = inc.statut
            inc.statut = "cloture"
            inc.resolu_le = timezone.now()
            inc.save()
            HistoriqueStatut.objects.create(
                incident=inc,
                ancien_statut=ancien,
                nouveau_statut="cloture",
                commentaire="Clôturé par administrateur",
                modifie_par=request.user,
            )
            messages.success(request, f"Incident #{inc_id} clôturé.")

        elif action == "supprimer":
            titre = inc.titre
            inc.delete()
            messages.success(request, f"Incident « {titre} » supprimé.")

        elif action == "changer_priorite":
            nouvelle = request.POST.get("priorite")
            if nouvelle in ["P1", "P2", "P3", "P4"]:
                inc.priorite = nouvelle
                inc.save(update_fields=["priorite"])
                messages.success(
                    request, f"Priorité de l'incident #{inc_id} changée en {nouvelle}."
                )

        return redirect("adm_incidents")

    q = request.GET.get("q", "")
    statut = request.GET.get("statut", "")
    priorite = request.GET.get("priorite", "")
    zone_id = request.GET.get("zone", "")

    qs = Incident.objects.select_related(
        "declarant", "technicien_assigne", "zone"
    ).order_by("-cree_le")
    if q:
        qs = qs.filter(Q(titre__icontains=q) | Q(adresse__icontains=q))
    if statut:
        qs = qs.filter(statut=statut)
    if priorite:
        qs = qs.filter(priorite=priorite)
    if zone_id:
        qs = qs.filter(zone_id=zone_id)

    return render(
        request,
        "app_administration/incidents.html",
        {
            "incidents": qs[:200],
            "q": q,
            "statut": statut,
            "priorite": priorite,
            "zone_id": zone_id,
            "statut_choices": Incident.STATUT_CHOICES,
            "priorite_choices": Incident.PRIORITE_CHOICES,
            "zones": Zone.objects.all().order_by("nom"),
            "stats": {
                "total": qs.count(),
                "ouverts": qs.filter(statut="ouvert").count(),
                "urgences": qs.filter(priorite="P1").count(),
            },
        },
    )


# ── Journal d'activité ────────────────────────────────────────────────────────


@admin_required
def logs(request):
    q = request.GET.get("q", "")
    user_f = request.GET.get("user", "")

    qs = HistoriqueStatut.objects.select_related("incident", "modifie_par").order_by(
        "-modifie_le"
    )
    if q:
        qs = qs.filter(Q(incident__titre__icontains=q) | Q(commentaire__icontains=q))
    if user_f:
        qs = qs.filter(modifie_par_id=user_f)

    users = User.objects.filter(
        id__in=HistoriqueStatut.objects.values("modifie_par").distinct()
    ).order_by("last_name")

    return render(
        request,
        "app_administration/logs.html",
        {
            "logs": qs[:300],
            "q": q,
            "user_f": user_f,
            "users": users,
            "total": qs.count(),
        },
    )
