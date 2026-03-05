import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'dissertation.settings')
django.setup()

from main.models import Match
from django.db.models import Count


duplicates = Match.objects.values(
    'season__season_name', 'home_team__team_name', 'away_team__team_name'
).annotate(count=Count('match_id')).filter(count__gt=1)

print(f'Duplicate combinations found: {duplicates.count()}')

deleted_total = 0

for dup in duplicates:
    matches = Match.objects.filter(
        season__season_name=dup['season__season_name'],
        home_team__team_name=dup['home_team__team_name'],
        away_team__team_name=dup['away_team__team_name'],
    ).order_by('match_id')

    ids_to_delete = list(matches.values_list('match_id', flat=True)[1:])
    deleted, _ = Match.objects.filter(match_id__in=ids_to_delete).delete()
    deleted_total += deleted

print(f'Done. Deleted {deleted_total} duplicate records.')