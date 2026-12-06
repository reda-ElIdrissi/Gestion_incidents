from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from app_incidents.models import Profil

class Command(BaseCommand):
    help = 'Crée ou corrige les profils manquants/sans rôle pour tous les app_utilisateurs'

    def handle(self, *args, **options):
        created_count = 0
        fixed_count = 0

        for user in User.objects.all():
            if user.is_superuser:
                profil, created = Profil.objects.get_or_create(user=user)
                if profil.role != 'admin':
                    profil.role = 'admin'
                    profil.save(update_fields=['role'])
                    fixed_count += 1
                    self.stdout.write(f'  ✓ {user.username} → admin (superuser)')
                if created:
                    created_count += 1
                continue

            profil, created = Profil.objects.get_or_create(user=user)
            if created:
                created_count += 1

            if not profil.role:
                default = 'superviseur' if user.is_staff else 'citoyen'
                profil.role = default
                profil.save(update_fields=['role'])
                fixed_count += 1
                self.stdout.write(
                    self.style.WARNING(f'  ⚠ {user.username} → {default} (rôle manquant, défaut appliqué)')
                )
            else:
                self.stdout.write(f'  ✓ {user.username} → {profil.role}')

        self.stdout.write(self.style.SUCCESS(
            f'\nTerminé : {created_count} profil(s) créé(s), {fixed_count} rôle(s) corrigé(s).'
        ))
        self.stdout.write(
            self.style.WARNING('\n⚠ Vérifiez les rôles "citoyen" et corrigez-les via /app_utilisateurs/ si nécessaire.')
        )