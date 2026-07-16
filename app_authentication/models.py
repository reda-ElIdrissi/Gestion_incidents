from django.contrib.auth.models import User
from django.db import models
import pyotp
from django.db.models.signals import post_save
from django.dispatch import receiver


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)

    otp_secret = models.CharField(max_length=32, blank=True)

    otp_enabled = models.BooleanField(default=False)

    def generate_secret(self):
        self.otp_secret = pyotp.random_base32()
        self.save()

    def __str__(self):
        return self.user.username


@receiver(post_save, sender=User)
def create_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.create(user=instance)


@receiver(post_save, sender=User)
def save_profile(sender, instance, **kwargs):
    instance.userprofile.save()
