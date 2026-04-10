import os
import pickle
from django.core.management.base import BaseCommand
from main.services.data_service import load_match_data, FEATURE_CACHE_DIR, FEATURE_CACHE_PATH
from main.services.feature_engineering import build_features


class Command(BaseCommand):
    help = 'builds and caches the full feature dataframe to disk'

    def handle(self, *args, **options):
        self.stdout.write('loading match data...')
        df = load_match_data()

        if df.empty:
            self.stderr.write('no match data found. aborting.')
            return

        self.stdout.write('building features (this may take a few minutes)...')
        df_feat, _ = build_features(df)

        os.makedirs(FEATURE_CACHE_DIR, exist_ok=True)

        with open(FEATURE_CACHE_PATH, 'wb') as f:
            pickle.dump(df_feat, f)

        self.stdout.write(self.style.SUCCESS(
            f'feature cache saved to {FEATURE_CACHE_PATH} ({len(df_feat)} rows)'
        ))