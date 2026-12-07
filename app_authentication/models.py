import pyotp
from django.contrib.auth.models import User
from django.db import models


class ProfilA2F(models.Model):
    """Stocke le secret OTP TOTP par utilisateur pour l'A2F."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="a2f")
    secret = models.CharField(max_length=64, blank=True)
    a2f_active = models.BooleanField(default=False)
    setup_complet = models.BooleanField(default=False)
    cree_le = models.DateTimeField(auto_now_add=True)
    mis_a_jour_le = models.DateTimeField(auto_now=True)

    def generer_secret(self):
        """Génère un nouveau secret TOTP."""
        self.secret = pyotp.random_base32()
        self.save(update_fields=["secret"])
        return self.secret

    def get_totp(self):
        """Retourne l'objet TOTP pour vérification."""
        return pyotp.TOTP(self.secret)

    def get_provisioning_uri(self):
        """URI pour le QR code (compatible Google Authenticator, Authy…)."""
        totp = self.get_totp()
        return totp.provisioning_uri(
            name=self.user.email or self.user.username, issuer_name="Majal technologies"
        )

    def verifier_code(self, code):
        """Vérifie le code OTP — accepte ±1 intervalle de 30s."""
        totp = self.get_totp()
        return totp.verify(code, valid_window=1)

    class Meta:
        verbose_name = "Profil A2F"

    def __str__(self):
        return (
            f"A2F — {self.user.username} ({'actif' if self.a2f_active else 'inactif'})"
        )
