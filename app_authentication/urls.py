from django.urls import path
from . import views


urlpatterns = [

    path('inscription/', views.inscription, name='inscription'),
    path("", views.login_view, name="connexion"),
    path("setup-2fa/", views.setup_2fa, name="setup_2fa"),
    path("verify-otp/", views.verify_otp, name="verify_otp"),
    path('deconnexion/', views.deconnexion, name='deconnexion'),
    path('profil-user/', views.profil_user, name='profil_user'),
]
