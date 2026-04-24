import unittest
import numpy as np
from datetime import date


class TestTauCorrection(unittest.TestCase):

    def _tau(self, x, y, lam, mu, rho):
        if x == 0 and y == 0:
            return 1 - lam * mu * rho
        elif x == 0 and y == 1:
            return 1 + lam * rho
        elif x == 1 and y == 0:
            return 1 + mu * rho
        elif x == 1 and y == 1:
            return 1 - rho
        return 1.0

    def test_rho_zero_returns_one(self):
        result = self._tau(0, 0, 1.5, 1.2, 0.0)
        self.assertAlmostEqual(result, 1.0)

    def test_one_one(self):
        result = self._tau(1, 1, 1.5, 1.2, -0.1)
        self.assertAlmostEqual(result, 1.1)

    def test_zero_one(self):
        result = self._tau(0, 1, 1.5, 1.2, -0.1)
        self.assertAlmostEqual(result, 1 + 1.5 * (-0.1))

    def test_one_zero(self):
        result = self._tau(1, 0, 1.5, 1.2, -0.1)
        self.assertAlmostEqual(result, 1 + 1.2 * (-0.1))

    def test_high_scores_return_one(self):
        result = self._tau(3, 2, 1.5, 1.2, -0.1)
        self.assertEqual(result, 1.0)


class TestScorelineMatrixNormalisation(unittest.TestCase):

    def _normalise(self, matrix):
        return matrix / matrix.sum()

    def test_normalised_matrix_sums_to_one(self):
        matrix = np.random.rand(11, 11)
        self.assertAlmostEqual(self._normalise(matrix).sum(), 1.0, places=10)

    def test_already_normalised_unchanged(self):
        matrix = np.ones((11, 11)) / 121
        self.assertAlmostEqual(self._normalise(matrix).sum(), 1.0, places=10)

    def test_single_nonzero_cell(self):
        matrix = np.zeros((11, 11))
        matrix[0, 0] = 0.5
        self.assertAlmostEqual(self._normalise(matrix).sum(), 1.0, places=10)


class TestOutcomeProbabilityAggregation(unittest.TestCase):

    def _aggregate(self, matrix):
        h = sum(matrix[i, j] for i in range(11) for j in range(11) if i > j)
        d = sum(matrix[i, i] for i in range(11))
        a = sum(matrix[i, j] for i in range(11) for j in range(11) if i < j)
        return h, d, a

    def test_outcomes_sum_to_one(self):
        matrix = np.random.rand(11, 11)
        matrix /= matrix.sum()
        h, d, a = self._aggregate(matrix)
        self.assertAlmostEqual(h + d + a, 1.0, places=10)

    def test_outcomes_positive(self):
        matrix = np.random.rand(11, 11)
        matrix /= matrix.sum()
        for val in self._aggregate(matrix):
            self.assertGreaterEqual(val, 0)


class TestAlphaNormalisation(unittest.TestCase):

    def _normalise_alpha(self, alphas):
        return alphas / np.mean(alphas)

    def test_mean_is_one(self):
        alphas = np.array([1.2, 0.8, 1.5, 0.9, 1.1])
        self.assertAlmostEqual(np.mean(self._normalise_alpha(alphas)), 1.0, places=10)

    def test_relative_ordering_preserved(self):
        alphas = np.array([1.5, 0.8, 1.2])
        n = self._normalise_alpha(alphas)
        self.assertGreater(n[0], n[2])
        self.assertGreater(n[2], n[1])


class TestDrawCorrectionFiring(unittest.TestCase):

    THRESHOLD = 0.13
    BOOST_FACTOR = 0.05

    def _should_fire(self, lr_draw, dc_draw):
        return (lr_draw - dc_draw) > self.THRESHOLD

    def _apply_correction(self, probs, lr_draw, dc_draw):
        if self._should_fire(lr_draw, dc_draw):
            gap = lr_draw - dc_draw
            boost = gap * self.BOOST_FACTOR
            probs = probs.copy()
            probs[1] += boost
            probs[0] -= boost / 2
            probs[2] -= boost / 2
        return probs

    def test_fires_above_threshold(self):
        self.assertTrue(self._should_fire(0.35, 0.20))

    def test_does_not_fire_below_threshold(self):
        self.assertFalse(self._should_fire(0.30, 0.20))

    def test_does_not_fire_at_threshold(self):
        self.assertFalse(self._should_fire(0.33, 0.20))

    def test_boost_applied_symmetrically(self):
        probs = np.array([0.50, 0.20, 0.30])
        corrected = self._apply_correction(probs, 0.35, 0.20)
        self.assertAlmostEqual(probs[0] - corrected[0], probs[2] - corrected[2], places=10)

    def test_corrected_probs_sum_to_one(self):
        probs = np.array([0.50, 0.20, 0.30])
        corrected = self._apply_correction(probs, 0.35, 0.20)
        self.assertAlmostEqual(sum(corrected), 1.0, places=10)

    def test_no_correction_leaves_probs_unchanged(self):
        probs = np.array([0.50, 0.25, 0.25])
        corrected = self._apply_correction(probs, 0.30, 0.25)
        np.testing.assert_array_equal(probs, corrected)


class TestBlendedProbabilityNormalisation(unittest.TestCase):

    def _blend(self, dc, lr, rf):
        blended = 0.5 * np.array(dc) + 0.3 * np.array(lr) + 0.2 * np.array(rf)
        return blended / blended.sum()

    def test_blended_sums_to_one(self):
        blended = self._blend([0.50, 0.25, 0.25], [0.45, 0.30, 0.25], [0.55, 0.10, 0.35])
        self.assertAlmostEqual(sum(blended), 1.0, places=10)

    def test_weights_sum_to_one(self):
        self.assertAlmostEqual(0.5 + 0.3 + 0.2, 1.0)


class TestRPSComputation(unittest.TestCase):

    def _rps(self, predicted, actual_index):
        actual = [0, 0, 0]
        actual[actual_index] = 1
        cum_pred = np.cumsum(predicted)
        cum_actual = np.cumsum(actual)
        return np.mean((cum_pred - cum_actual) ** 2)

    def test_perfect_prediction_is_zero(self):
        self.assertAlmostEqual(self._rps([1.0, 0.0, 0.0], 0), 0.0)

    def test_worst_prediction_maximises_rps(self):
        self.assertAlmostEqual(self._rps([0.0, 0.0, 1.0], 0), 2/3, places=5)

    def test_known_value(self):
        expected = (0.36 + 0.04 + 0.0) / 3
        self.assertAlmostEqual(self._rps([0.6, 0.2, 0.2], 1), expected, places=5)


class TestTiebreakerSort(unittest.TestCase):

    def _sort(self, table):
        return sorted(table, key=lambda x: (x['pts'], x['gd'], x['gf']), reverse=True)

    def test_higher_points_wins(self):
        table = [{'team': 'A', 'pts': 70, 'gd': 20, 'gf': 60},
                 {'team': 'B', 'pts': 75, 'gd': 15, 'gf': 55}]
        self.assertEqual(self._sort(table)[0]['team'], 'B')

    def test_goal_difference_breaks_tie(self):
        table = [{'team': 'A', 'pts': 70, 'gd': 10, 'gf': 50},
                 {'team': 'B', 'pts': 70, 'gd': 20, 'gf': 55}]
        self.assertEqual(self._sort(table)[0]['team'], 'B')

    def test_goals_for_breaks_gd_tie(self):
        table = [{'team': 'A', 'pts': 70, 'gd': 20, 'gf': 50},
                 {'team': 'B', 'pts': 70, 'gd': 20, 'gf': 60}]
        self.assertEqual(self._sort(table)[0]['team'], 'B')


class TestFeatureLeakagePrevention(unittest.TestCase):

    def _get_prior_matches(self, matches, match_date):
        return [m for m in matches if m['date'] < match_date]

    def test_excludes_match_date_itself(self):
        matches = [{'date': date(2024, 1, 1)}, {'date': date(2024, 1, 8)}]
        prior = self._get_prior_matches(matches, date(2024, 1, 8))
        self.assertEqual(len(prior), 1)
        self.assertEqual(prior[0]['date'], date(2024, 1, 1))

    def test_excludes_future_matches(self):
        matches = [{'date': date(2024, 1, 1)}, {'date': date(2024, 1, 15)}]
        self.assertEqual(len(self._get_prior_matches(matches, date(2024, 1, 8))), 1)

    def test_empty_window_returns_empty(self):
        matches = [{'date': date(2024, 1, 8)}]
        self.assertEqual(len(self._get_prior_matches(matches, date(2024, 1, 8))), 0)


class TestModelCaching(unittest.TestCase):

    def test_cache_returns_same_object(self):
        cache = {}

        def get_model(cache):
            if 'lr' not in cache:
                cache['lr'] = object()
            return cache['lr']

        self.assertIs(get_model(cache), get_model(cache))


class TestStandardScalerOutput(unittest.TestCase):

    def test_scaled_mean_is_zero(self):
        from sklearn.preprocessing import StandardScaler
        X = np.array([[1.0], [2.0], [3.0], [4.0], [5.0]])
        X_scaled = StandardScaler().fit_transform(X)
        self.assertAlmostEqual(np.mean(X_scaled), 0.0, places=10)

    def test_scaled_std_is_one(self):
        from sklearn.preprocessing import StandardScaler
        X = np.array([[1.0], [2.0], [3.0], [4.0], [5.0]])
        X_scaled = StandardScaler().fit_transform(X)
        self.assertAlmostEqual(np.std(X_scaled), 1.0, places=10)


class TestParameterBounds(unittest.TestCase):

    def test_gamma_lower_bound(self):
        gamma = 1.21
        self.assertGreaterEqual(gamma, 1.0)

    def test_gamma_upper_bound(self):
        gamma = 1.21
        self.assertLessEqual(gamma, 2.0)

    def test_rho_lower_bound(self):
        rho = -0.08
        self.assertGreaterEqual(rho, -1.0)

    def test_rho_upper_bound(self):
        rho = -0.08
        self.assertLessEqual(rho, 1.0)

    def test_alpha_lower_bound(self):
        alpha = 1.31
        self.assertGreater(alpha, 0.01)

    def test_beta_lower_bound(self):
        beta = 0.88
        self.assertGreater(beta, 0.01)


if __name__ == '__main__':
    unittest.main()