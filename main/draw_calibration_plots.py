import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'dissertation.settings')
import django
django.setup()

from main.plots import plot_season_points_comparison, plot_draw_rate_progression


raw_table = [
    {'team': 'Man City',        'avg_points': 81.78, 'avg_draws': 7.36},
    {'team': 'Arsenal',         'avg_points': 80.78, 'avg_draws': 7.58},
    {'team': 'Liverpool',       'avg_points': 74.78, 'avg_draws': 8.0},
    {'team': 'Newcastle',       'avg_points': 66.69, 'avg_draws': 8.67},
    {'team': 'Tottenham',       'avg_points': 59.29, 'avg_draws': 8.29},
    {'team': 'Chelsea',         'avg_points': 58.24, 'avg_draws': 9.18},
    {'team': 'Aston Villa',     'avg_points': 57.49, 'avg_draws': 9.06},
    {'team': 'Brighton',        'avg_points': 54.88, 'avg_draws': 9.02},
    {'team': 'Brentford',       'avg_points': 54.13, 'avg_draws': 9.2},
    {'team': 'Man United',      'avg_points': 53.91, 'avg_draws': 9.85},
    {'team': 'Fulham',          'avg_points': 51.07, 'avg_draws': 9.57},
    {'team': 'Crystal Palace',  'avg_points': 48.55, 'avg_draws': 10.12},
    {'team': 'Bournemouth',     'avg_points': 44.45, 'avg_draws': 9.21},
    {'team': 'West Ham',        'avg_points': 44.2,  'avg_draws': 8.95},
    {'team': "Nott'm Forest",   'avg_points': 43.32, 'avg_draws': 9.47},
    {'team': 'Everton',         'avg_points': 41.0,  'avg_draws': 10.51},
    {'team': 'Wolves',          'avg_points': 40.32, 'avg_draws': 9.16},
    {'team': 'Leicester',       'avg_points': 38.35, 'avg_draws': 8.53},
    {'team': 'Ipswich',         'avg_points': 30.84, 'avg_draws': 8.68},
    {'team': 'Southampton',     'avg_points': 26.49, 'avg_draws': 8.46},
]

cal_table = [
    {'team': 'Arsenal',         'avg_points': 73.34, 'avg_draws': 9.31},
    {'team': 'Man City',        'avg_points': 72.08, 'avg_draws': 9.34},
    {'team': 'Liverpool',       'avg_points': 71.73, 'avg_draws': 9.64},
    {'team': 'Newcastle',       'avg_points': 61.76, 'avg_draws': 10.07},
    {'team': 'Chelsea',         'avg_points': 58.36, 'avg_draws': 10.47},
    {'team': 'Aston Villa',     'avg_points': 56.34, 'avg_draws': 10.66},
    {'team': 'Tottenham',       'avg_points': 55.18, 'avg_draws': 9.88},
    {'team': 'Brentford',       'avg_points': 53.86, 'avg_draws': 10.26},
    {'team': 'Brighton',        'avg_points': 53.0,  'avg_draws': 10.39},
    {'team': 'Man United',      'avg_points': 52.4,  'avg_draws': 10.9},
    {'team': 'Crystal Palace',  'avg_points': 51.62, 'avg_draws': 10.83},
    {'team': 'Fulham',          'avg_points': 48.8,  'avg_draws': 10.63},
    {'team': 'Bournemouth',     'avg_points': 47.57, 'avg_draws': 10.29},
    {'team': "Nott'm Forest",   'avg_points': 47.17, 'avg_draws': 10.48},
    {'team': 'Everton',         'avg_points': 44.98, 'avg_draws': 11.25},
    {'team': 'West Ham',        'avg_points': 43.71, 'avg_draws': 10.32},
    {'team': 'Wolves',          'avg_points': 43.04, 'avg_draws': 10.45},
    {'team': 'Leicester',       'avg_points': 38.46, 'avg_draws': 9.88},
    {'team': 'Ipswich',         'avg_points': 34.13, 'avg_draws': 9.8},
    {'team': 'Southampton',     'avg_points': 30.22, 'avg_draws': 9.66},
]

draw_counts = [
    {'label': 'Raw\n(Dixon-Coles)',               'draws': 89.4},
    {'label': 'Boost=0.25\n(Calibrated)',          'draws': 106.0},
    {'label': 'Boost=0.10\n(Calibrated)',          'draws': 103.75},
    {'label': 'Boost=0.05\n(Calibrated)',          'draws': 102.3},
    {'label': 'No Draw Correction\n(Blend only)',  'draws': 102.3},
]

plot_season_points_comparison(raw_table, cal_table)
plot_draw_rate_progression(draw_counts, actual_draws=93)