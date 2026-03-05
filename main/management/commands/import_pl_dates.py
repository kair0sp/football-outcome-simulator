from django.core.management.base import BaseCommand
import pandas as pd
import os
from main.models import Match
from main.services.data_service import ALL_SEASONS_CSV, CSV_DIR, _read_csv_safe


class Command(BaseCommand):
    help = 'Imports match dates from football-data.co.uk CSV files into the Match model'

    def handle(self, *args, **kwargs):
        total_updated = 0
        total_failed = 0
        total_skipped = 0

        for season_name, filename in ALL_SEASONS_CSV.items():
            filepath = os.path.join(CSV_DIR, filename)

            if not os.path.exists(filepath):
                self.stdout.write(f'Warning: CSV not found for {season_name}, skipping.')
                total_skipped += 1
                continue

            raw = _read_csv_safe(filepath)

            if raw is None:
                self.stdout.write(f'Warning: Could not read CSV for {season_name}, skipping.')
                total_skipped += 1
                continue

            required_cols = ['Date', 'HomeTeam', 'AwayTeam']
            missing_cols = [col for col in required_cols if col not in raw.columns]

            if missing_cols:
                self.stdout.write(f'Warning: {season_name} CSV missing columns {missing_cols}, skipping.')
                total_skipped += 1
                continue

            # parse dates and drop rows with missing team names or unparseable dates
            raw['match_date'] = pd.to_datetime(raw['Date'], dayfirst=True, errors='coerce')
            raw = raw.dropna(subset=['match_date', 'HomeTeam', 'AwayTeam'])

            self.stdout.write(f'Processing {season_name}: {len(raw)} rows...')

            for _, row in raw.iterrows():
                try:
                    match = Match.objects.get(
                        season__season_name=season_name,
                        home_team__team_name=row['HomeTeam'],
                        away_team__team_name=row['AwayTeam'],
                    )
                    match.match_date = row['match_date'].date()
                    match.save(update_fields=['match_date'])
                    total_updated += 1
                except Match.DoesNotExist:
                    self.stdout.write(
                        f'  No match found: {season_name} - {row["HomeTeam"]} vs {row["AwayTeam"]}'
                    )
                    total_failed += 1
                except Match.MultipleObjectsReturned:
                    self.stdout.write(
                        f'  Multiple matches found: {season_name} - {row["HomeTeam"]} vs {row["AwayTeam"]}'
                    )
                    total_failed += 1

        self.stdout.write(
            f'\nDone. Updated: {total_updated} | Failed: {total_failed} | Skipped seasons: {total_skipped}'
        )