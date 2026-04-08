from django.core.management.base import BaseCommand
from main.services.data_service import load_snapshots


SEASONS = [f'{y}/{str(y + 1)[2:]}' for y in range(2003, 2025)]


class Command(BaseCommand):
    help = 'pre-generates and caches dixon-coles parameter snapshots for all seasons'

    def handle(self, *args, **options):
        total = len(SEASONS)

        for i, season in enumerate(SEASONS, 1):
            self.stdout.write(f'[{i}/{total}] Computing {season}...')
            try:
                load_snapshots(season)
                self.stdout.write(self.style.SUCCESS(f'    {season} cached successfully.'))
            except Exception as e:
                self.stdout.write(self.style.ERROR(f'    {season} failed: {e}'))

        self.stdout.write(self.style.SUCCESS('\nAll seasons processed.'))