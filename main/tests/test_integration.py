import unittest
import numpy as np
import pandas as pd
from math import exp, factorial


class TestScorelineMatrixToOutcomePipeline(unittest.TestCase):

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

    def _build_matrix(self, lam, mu, rho):
        matrix = np.zeros((11, 11))
        for x in range(11):
            for y in range(11):
                px = (lam ** x) * exp(-lam) / factorial(x)
                py = (mu ** y) * exp(-mu) / factorial(y)
                matrix[x, y] = self._tau(x, y, lam, mu, rho) * px * py
        return matrix / matrix.sum()

    def _aggregate(self, matrix):
        h = sum(matrix[i, j] for i in range(11) for j in range(11) if i > j)
        d = sum(matrix[i, i] for i in range(11))
        a = sum(matrix[i, j] for i in range(11) for j in range(11) if i < j)
        return h, d, a

    def test_outcome_probs_sum_to_one(self):
        matrix = self._build_matrix(lam=1.8, mu=1.1, rho=-0.1)
        h, d, a = self._aggregate(matrix)
        self.assertAlmostEqual(h + d + a, 1.0, places=8)

    def test_strong_home_team_favoured(self):
        matrix = self._build_matrix(lam=2.5, mu=0.6, rho=-0.1)
        h, _, a = self._aggregate(matrix)
        self.assertGreater(h, a)

    def test_strong_away_team_favoured(self):
        matrix = self._build_matrix(lam=0.6, mu=2.5, rho=-0.1)
        h, _, a = self._aggregate(matrix)
        self.assertGreater(a, h)

    def test_matrix_shape_is_correct(self):
        matrix = self._build_matrix(lam=1.5, mu=1.2, rho=-0.1)
        self.assertEqual(matrix.shape, (11, 11))

    def test_all_matrix_cells_positive(self):
        matrix = self._build_matrix(lam=1.5, mu=1.2, rho=-0.1)
        self.assertTrue(np.all(matrix >= 0))


class TestCalibrationLayerIntegration(unittest.TestCase):

    def _blend(self, dc, lr, rf):
        blended = 0.5 * np.array(dc) + 0.3 * np.array(lr) + 0.2 * np.array(rf)
        return blended / blended.sum()

    def _apply_correction(self, probs, lr_draw, dc_draw, threshold=0.13, factor=0.05):
        if (lr_draw - dc_draw) > threshold:
            boost = (lr_draw - dc_draw) * factor
            probs = probs.copy()
            probs[1] += boost
            probs[0] -= boost / 2
            probs[2] -= boost / 2
        return probs / probs.sum()

    def test_full_calibration_pipeline_sums_to_one(self):
        dc = [0.50, 0.22, 0.28]
        lr = [0.44, 0.38, 0.18]
        rf = [0.56, 0.08, 0.36]
        blended = self._blend(dc, lr, rf)
        corrected = self._apply_correction(blended, lr_draw=0.38, dc_draw=0.22)
        self.assertAlmostEqual(sum(corrected), 1.0, places=8)

    def test_draw_probability_increases_after_correction(self):
        dc = [0.50, 0.20, 0.30]
        lr = [0.44, 0.38, 0.18]
        rf = [0.56, 0.08, 0.36]
        blended = self._blend(dc, lr, rf)
        corrected = self._apply_correction(blended, lr_draw=0.38, dc_draw=0.20)
        self.assertGreater(corrected[1], blended[1])

    def test_no_correction_when_gap_small(self):
        dc = [0.50, 0.25, 0.25]
        lr = [0.48, 0.27, 0.25]
        rf = [0.52, 0.12, 0.36]
        blended = self._blend(dc, lr, rf)
        corrected = self._apply_correction(blended, lr_draw=0.27, dc_draw=0.25)
        np.testing.assert_array_almost_equal(blended, corrected)

    def test_all_corrected_probs_positive(self):
        dc = [0.50, 0.20, 0.30]
        lr = [0.44, 0.38, 0.18]
        rf = [0.56, 0.08, 0.36]
        blended = self._blend(dc, lr, rf)
        corrected = self._apply_correction(blended, lr_draw=0.38, dc_draw=0.20)
        self.assertTrue(np.all(corrected >= 0))


class TestDataServiceLayerIntegration(unittest.TestCase):

    def _mock_match_data(self):
        return pd.DataFrame({
            'season': ['2024-25'] * 5,
            'home_team': ['Liverpool', 'Arsenal', 'Man City', 'Chelsea', 'Tottenham'],
            'away_team': ['Arsenal', 'Man City', 'Chelsea', 'Tottenham', 'Liverpool'],
            'home_goals': [2, 1, 3, 0, 1],
            'away_goals': [1, 1, 1, 2, 1],
            'date': pd.to_datetime(['2024-08-17', '2024-08-17', '2024-08-17',
                                    '2024-08-17', '2024-08-17'])
        })

    def test_dataframe_has_required_columns(self):
        df = self._mock_match_data()
        required = {'season', 'home_team', 'away_team', 'home_goals', 'away_goals', 'date'}
        self.assertTrue(required.issubset(set(df.columns)))

    def test_goal_columns_are_numeric(self):
        df = self._mock_match_data()
        self.assertTrue(pd.api.types.is_numeric_dtype(df['home_goals']))
        self.assertTrue(pd.api.types.is_numeric_dtype(df['away_goals']))

    def test_date_column_is_datetime(self):
        df = self._mock_match_data()
        self.assertTrue(pd.api.types.is_datetime64_any_dtype(df['date']))

    def test_no_null_values_in_core_columns(self):
        df = self._mock_match_data()
        for col in ['home_team', 'away_team', 'home_goals', 'away_goals']:
            self.assertEqual(df[col].isnull().sum(), 0)


class TestStandingsServiceIntegration(unittest.TestCase):

    def _compute_standings(self, matches):
        standings = {}
        for m in matches:
            for team in [m['home'], m['away']]:
                if team not in standings:
                    standings[team] = {'points': 0, 'gf': 0, 'ga': 0, 'gd': 0,
                                       'wins': 0, 'draws': 0, 'losses': 0}
            hg, ag = m['hg'], m['ag']
            standings[m['home']]['gf'] += hg
            standings[m['home']]['ga'] += ag
            standings[m['away']]['gf'] += ag
            standings[m['away']]['ga'] += hg
            if hg > ag:
                standings[m['home']]['points'] += 3
                standings[m['home']]['wins'] += 1
                standings[m['away']]['losses'] += 1
            elif hg == ag:
                standings[m['home']]['points'] += 1
                standings[m['away']]['points'] += 1
                standings[m['home']]['draws'] += 1
                standings[m['away']]['draws'] += 1
            else:
                standings[m['away']]['points'] += 3
                standings[m['away']]['wins'] += 1
                standings[m['home']]['losses'] += 1
        for team in standings:
            standings[team]['gd'] = standings[team]['gf'] - standings[team]['ga']
        return standings

    def test_standings_contains_required_keys(self):
        matches = [{'home': 'Liverpool', 'away': 'Arsenal', 'hg': 2, 'ag': 1}]
        standings = self._compute_standings(matches)
        required = {'points', 'gf', 'ga', 'gd', 'wins', 'draws', 'losses'}
        for team in standings:
            self.assertTrue(required.issubset(set(standings[team].keys())))

    def test_home_win_awards_three_points(self):
        matches = [{'home': 'Liverpool', 'away': 'Arsenal', 'hg': 2, 'ag': 1}]
        standings = self._compute_standings(matches)
        self.assertEqual(standings['Liverpool']['points'], 3)
        self.assertEqual(standings['Arsenal']['points'], 0)

    def test_draw_awards_one_point_each(self):
        matches = [{'home': 'Liverpool', 'away': 'Arsenal', 'hg': 1, 'ag': 1}]
        standings = self._compute_standings(matches)
        self.assertEqual(standings['Liverpool']['points'], 1)
        self.assertEqual(standings['Arsenal']['points'], 1)

    def test_goal_difference_computed_correctly(self):
        matches = [{'home': 'Liverpool', 'away': 'Arsenal', 'hg': 3, 'ag': 1}]
        standings = self._compute_standings(matches)
        self.assertEqual(standings['Liverpool']['gd'], 2)
        self.assertEqual(standings['Arsenal']['gd'], -2)

    def test_away_win_awards_three_points(self):
        matches = [{'home': 'Liverpool', 'away': 'Arsenal', 'hg': 0, 'ag': 2}]
        standings = self._compute_standings(matches)
        self.assertEqual(standings['Arsenal']['points'], 3)
        self.assertEqual(standings['Liverpool']['points'], 0)


if __name__ == '__main__':
    unittest.main()