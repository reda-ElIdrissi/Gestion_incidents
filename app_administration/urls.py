from django.urls import path

from . import views

app_name = "administration"

urlpatterns = [
    path("", views.index, name="index"),
    path("app_utilisateurs/", views.utilisateurs, name="app_utilisateurs"),
    path("app_utilisateurs/<int:pk>/toggle/", views.toggle_user, name="toggle_user"),
    path("app_utilisateurs/<int:pk>/role/", views.changer_role, name="changer_role"),
    path("zones/", views.zones, name="zones"),
    path("incidents/", views.incidents, name="incidents"),
    path("logs/", views.logs, name="logs"),
]
