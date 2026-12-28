"""Management command: python manage.py seed_shop"""

from django.core.management.base import BaseCommand

from makerspace.seed_shop import seed


class Command(BaseCommand):
    help = "Seed the makerspace catalog deterministically (seed=419229)."

    def handle(self, *args, **options):
        counts = seed()
        self.stdout.write(self.style.SUCCESS(f"Seeded: {counts}"))
