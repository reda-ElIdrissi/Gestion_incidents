from django.urls import path
from . import views

urlpatterns = [
    path('login/',             views.login_view,     name='login'),
    path('logout/',            views.logout_view,    name='logout'),
    path('a2f/verifier/',      views.a2f_verify,     name='a2f_verify'),
    path('a2f/configurer/',    views.a2f_setup,      name='a2f_setup'),
    path('a2f/desactiver/',    views.a2f_desactiver, name='a2f_desactiver'),
    path('a2f/statut/',        views.a2f_status,     name='a2f_status'),
]