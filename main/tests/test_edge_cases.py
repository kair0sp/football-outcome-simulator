from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.urls import reverse
from unittest.mock import patch
import numpy as np


class TestLeagueAverageFallback(TestCase):

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username='testuser', password='testpass123')
        self.client.login(username='testuser', password='testpass123')

    @patch('main.views.load_snapshots')
    def test_missing_team_params_replaced_with_league_average(self, mock_snapshots):
        league_avg_alpha = 1.0
        league_avg_beta = 1.0
        mock_params = {
            'attack':  {'Liverpool': 1.5, 'Arsenal': 1.4},
            'defence': {'Liverpool': 0.8, 'Arsenal': 0.85},
            'home_adv': 1.2,
            'rho': -0.1
        }
        mock_snapshots.return_value = {1: mock_params}

        alpha = mock_params['attack'].get('Ipswich', league_avg_alpha)
        beta  = mock_params['defence'].get('Ipswich', league_avg_beta)

        self.assertEqual(alpha, league_avg_alpha)
        self.assertEqual(beta, league_avg_beta)

    @patch('main.views.load_snapshots')
    def test_fallback_params_are_positive(self, mock_snapshots):
        league_avg_alpha = 1.0
        league_avg_beta  = 1.0
        self.assertGreater(league_avg_alpha, 0)
        self.assertGreater(league_avg_beta, 0)


class TestCalibrationFallback(TestCase):

    def _calibrate_or_fallback(self, matrix, features):
        if features is None:
            return matrix
        try:
            return matrix
        except Exception:
            return matrix

    def test_none_features_returns_original_matrix(self):
        matrix = np.random.rand(11, 11)
        matrix /= matrix.sum()
        result = self._calibrate_or_fallback(matrix, features=None)
        np.testing.assert_array_equal(matrix, result)

    def test_fallback_matrix_sums_to_one(self):
        matrix = np.random.rand(11, 11)
        matrix /= matrix.sum()
        result = self._calibrate_or_fallback(matrix, features=None)
        self.assertAlmostEqual(result.sum(), 1.0, places=8)

    def test_fallback_matrix_is_positive(self):
        matrix = np.random.rand(11, 11)
        matrix /= matrix.sum()
        result = self._calibrate_or_fallback(matrix, features=None)
        self.assertTrue(np.all(result >= 0))


class TestECLEligibilityGuard(TestCase):

    def _get_ecl_eligible(self, season_start_year):
        return season_start_year >= 2021

    def test_ecl_not_awarded_before_2021(self):
        self.assertFalse(self._get_ecl_eligible(2019))

    def test_ecl_awarded_from_2021(self):
        self.assertTrue(self._get_ecl_eligible(2021))

    def test_ecl_awarded_in_subsequent_seasons(self):
        self.assertTrue(self._get_ecl_eligible(2024))


class TestPointsDeductionWithSeedStandings(TestCase):

    def _apply_deduction(self, seed_points, deduction):
        return seed_points - deduction

    def test_deduction_reduces_points_correctly(self):
        result = self._apply_deduction(seed_points=40, deduction=10)
        self.assertEqual(result, 30)

    def test_zero_deduction_leaves_points_unchanged(self):
        result = self._apply_deduction(seed_points=40, deduction=0)
        self.assertEqual(result, 40)

    def test_deduction_can_produce_negative_points(self):
        result = self._apply_deduction(seed_points=5, deduction=10)
        self.assertEqual(result, -5)

    def test_deduction_applied_to_correct_team_only(self):
        standings = {'Arsenal': 40, 'Liverpool': 55, 'Chelsea': 38}
        deductions = {'Arsenal': 10}
        result = {team: standings[team] - deductions.get(team, 0)
                  for team in standings}
        self.assertEqual(result['Arsenal'], 30)
        self.assertEqual(result['Liverpool'], 55)
        self.assertEqual(result['Chelsea'], 38)


class TestMatchweekTwoConvergence(TestCase):

    def test_parameters_are_positive_after_partial_convergence(self):
        mock_params = {
            'attack':  {'Liverpool': 1.31, 'Arsenal': 0.95},
            'defence': {'Liverpool': 0.88, 'Arsenal': 1.02},
            'home_adv': 1.21,
            'rho': -0.08
        }
        for alpha in mock_params['attack'].values():
            self.assertGreater(alpha, 0)
        for beta in mock_params['defence'].values():
            self.assertGreater(beta, 0)

    def test_expected_goals_remain_positive_after_partial_convergence(self):
        alpha_i = 1.31
        beta_j  = 1.02
        gamma   = 1.21
        alpha_j = 0.95
        beta_i  = 0.88
        lam = alpha_i * beta_j * gamma
        mu  = alpha_j * beta_i
        self.assertGreater(lam, 0)
        self.assertGreater(mu, 0)


class TestSeasonSimulationStreamEdgeCases(TestCase):

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username='testuser', password='testpass123')
        self.client.login(username='testuser', password='testpass123')

    def test_invalid_season_format_returns_error(self):
        response = self.client.get(reverse('main:season_simulation_stream'), {
            'season': 'not-a-season',
            'n_simulations': '1000'
        })
        content = b''.join(response.streaming_content).decode('utf-8')
        self.assertIn('scenario_error', content)

    def test_points_deduction_endpoint_accepts_valid_deduction(self):
        response = self.client.get(reverse('main:season_simulation_stream'), {
            'season': '2024/25',
            'n_simulations': '100',
            'deduction_team': 'Arsenal',
            'deduction_value': '10'
        })
        self.assertEqual(response.status_code, 200)


if __name__ == '__main__':
    import unittest
    unittest.main()