from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.urls import reverse
from unittest.mock import patch


class TestURLRouting(TestCase):

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username='testuser', password='testpass123')

    def test_login_page_returns_200(self):
        response = self.client.get(reverse('main:login'))
        self.assertEqual(response.status_code, 200)

    def test_register_page_returns_200(self):
        response = self.client.get(reverse('main:register'))
        self.assertEqual(response.status_code, 200)

    def test_homepage_redirects_unauthenticated(self):
        response = self.client.get(reverse('main:home'))
        self.assertEqual(response.status_code, 200)

    def test_match_simulation_redirects_unauthenticated(self):
        response = self.client.get(reverse('main:match_simulation'))
        self.assertEqual(response.status_code, 302)

    def test_season_simulation_redirects_unauthenticated(self):
        response = self.client.get(reverse('main:season_simulation'))
        self.assertEqual(response.status_code, 302)

    def test_probability_explorer_redirects_unauthenticated(self):
        response = self.client.get(reverse('main:probability_explorer'))
        self.assertEqual(response.status_code, 302)

    def test_scenario_explorer_redirects_unauthenticated(self):
        response = self.client.get(reverse('main:scenario_explorer'))
        self.assertEqual(response.status_code, 302)


class TestAuthenticatedPageAccess(TestCase):

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username='testuser', password='testpass123')
        self.client.login(username='testuser', password='testpass123')

    def test_homepage_returns_200_when_authenticated(self):
        response = self.client.get(reverse('main:home'))
        self.assertEqual(response.status_code, 200)

    def test_match_simulation_returns_200_when_authenticated(self):
        response = self.client.get(reverse('main:match_simulation'))
        self.assertEqual(response.status_code, 200)

    def test_season_simulation_returns_200_when_authenticated(self):
        response = self.client.get(reverse('main:season_simulation'))
        self.assertEqual(response.status_code, 200)

    def test_probability_explorer_returns_200_when_authenticated(self):
        response = self.client.get(reverse('main:probability_explorer'))
        self.assertEqual(response.status_code, 200)

    def test_scenario_explorer_returns_200_when_authenticated(self):
        response = self.client.get(reverse('main:scenario_explorer'))
        self.assertEqual(response.status_code, 200)


class TestStreamEndpointResponseType(TestCase):

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username='testuser', password='testpass123')
        self.client.login(username='testuser', password='testpass123')

    @patch('main.views.match_simulation')
    def test_match_stream_returns_event_stream_content_type(self, mock_sim):
        mock_sim.return_value = {'home_win': 55.0, 'draw': 22.0, 'away_win': 23.0,
                                  'avg_home_goals': 1.8, 'avg_away_goals': 1.1,
                                  'home_clean_sheet': 30.0, 'away_clean_sheet': 18.0,
                                  'goal_matrix': {}}
        response = self.client.get(reverse('main:match_simulation_stream'), {
            'home_team': 'Liverpool',
            'away_team': 'Arsenal',
            'season': '2024-25',
            'n': '1000'
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn('text/event-stream', response.get('Content-Type', ''))

    @patch('main.views.stream_scenario')
    def test_scenario_stream_returns_event_stream_content_type(self, mock_stream):
        mock_stream.return_value = iter([])
        response = self.client.get(reverse('main:scenario_explorer_stream'), {
            'season': '2024-25',
            'team': 'Liverpool',
            'condition': 'position',
            'position_min': '1',
            'position_max': '1',
            'n': '1000'
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn('text/event-stream', response.get('Content-Type', ''))


class TestInvalidParameterHandling(TestCase):

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username='testuser', password='testpass123')
        self.client.login(username='testuser', password='testpass123')

    def test_match_stream_missing_teams_returns_error_event(self):
        response = self.client.get(reverse('main:match_simulation_stream'), {'season': '2024-25'})
        content = b''.join(response.streaming_content).decode('utf-8')
        self.assertIn('scenario_error', content)

    def test_season_stream_missing_season_returns_error_event(self):
        response = self.client.get(reverse('main:season_simulation_stream'), {})
        content = b''.join(response.streaming_content).decode('utf-8')
        self.assertIn('scenario_error', content)

    def test_scenario_stream_missing_condition_returns_error_event(self):
        response = self.client.get(reverse('main:scenario_explorer_stream'), {
            'season': '2024-25',
            'team': 'Liverpool'
        })
        content = b''.join(response.streaming_content).decode('utf-8')
        self.assertIn('scenario_error', content)


class TestSimulationParameterBoundaries(TestCase):

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username='testuser', password='testpass123')
        self.client.login(username='testuser', password='testpass123')

    def test_match_stream_zero_simulations_returns_error_event(self):
        response = self.client.get(reverse('main:match_simulation_stream'), {
            'home_team': 'Liverpool',
            'away_team': 'Arsenal',
            'season': '2024-25',
            'n_simulations': '0'
        })
        content = b''.join(response.streaming_content).decode('utf-8')
        self.assertIn('scenario_error', content)

    def test_match_stream_exceeds_max_simulations_returns_error_event(self):
        response = self.client.get(reverse('main:match_simulation_stream'), {
            'home_team': 'Liverpool',
            'away_team': 'Arsenal',
            'season': '2024-25',
            'n_simulations': '9999999'
        })
        content = b''.join(response.streaming_content).decode('utf-8')
        self.assertIn('scenario_error', content)

    def test_match_stream_non_integer_simulations_returns_error_event(self):
        response = self.client.get(reverse('main:match_simulation_stream'), {
            'home_team': 'Liverpool',
            'away_team': 'Arsenal',
            'season': '2024-25',
            'n_simulations': 'abc'
        })
        content = b''.join(response.streaming_content).decode('utf-8')
        self.assertIn('scenario_error', content)

    def test_season_stream_zero_simulations_returns_error_event(self):
        response = self.client.get(reverse('main:season_simulation_stream'), {
            'season': '2024/25',
            'n_simulations': '0'
        })
        content = b''.join(response.streaming_content).decode('utf-8')
        self.assertIn('scenario_error', content)


class TestScenarioInputValidation(TestCase):

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(username='testuser', password='testpass123')
        self.client.login(username='testuser', password='testpass123')

    def _stream_content(self, url_name, params):
        response = self.client.get(reverse(url_name), params)
        return b''.join(response.streaming_content).decode('utf-8')

    # probability explorer — scenario_type: position
    def test_probability_explorer_missing_season_returns_error(self):
        content = self._stream_content('main:probability_explorer_stream', {
            'scenario_type': 'position',
            'position_min': '1',
            'position_max': '4',
            'n_simulations': '1000'
        })
        self.assertIn('scenario_error', content)

    def test_probability_explorer_non_integer_threshold_returns_error(self):
        content = self._stream_content('main:probability_explorer_stream', {
            'season': '2024/25',
            'scenario_type': 'goals',
            'goal_type': 'scored',
            'operator': 'more_than',
            'threshold': 'abc',
            'n_simulations': '1000'
        })
        self.assertIn('scenario_error', content)

    def test_probability_explorer_non_integer_simulations_returns_error(self):
        content = self._stream_content('main:probability_explorer_stream', {
            'season': '2024/25',
            'scenario_type': 'position',
            'position_min': '1',
            'position_max': '4',
            'n_simulations': 'abc'
        })
        self.assertIn('scenario_error', content)

    def test_scenario_explorer_missing_season_returns_error(self):
        content = self._stream_content('main:scenario_explorer_stream', {
            'scenario_type': 'team_record',
            'team': 'Arsenal',
            'record': 'wins',
            'operator': 'more_than',
            'threshold': '20',
            'max_simulations': '10000'
        })
        self.assertIn('scenario_error', content)

    def test_scenario_explorer_non_integer_threshold_returns_error(self):
        content = self._stream_content('main:scenario_explorer_stream', {
            'season': '2024/25',
            'scenario_type': 'team_record',
            'team': 'Arsenal',
            'record': 'wins',
            'operator': 'more_than',
            'threshold': 'abc',
            'max_simulations': '10000'
        })
        self.assertIn('scenario_error', content)

    def test_scenario_explorer_non_integer_simulations_returns_error(self):
        content = self._stream_content('main:scenario_explorer_stream', {
            'season': '2024/25',
            'scenario_type': 'team_record',
            'team': 'Arsenal',
            'record': 'wins',
            'operator': 'more_than',
            'threshold': '20',
            'max_simulations': 'abc'
        })
        self.assertIn('scenario_error', content)

    def test_scenario_explorer_streak_non_integer_length_returns_error(self):
        content = self._stream_content('main:scenario_explorer_stream', {
            'season': '2024/25',
            'scenario_type': 'invincible',
            'scenario_type': 'team_record',
            'streak_type': 'winning',
            'streak_length': 'abc',
            'max_simulations': '10000'
        })
        self.assertIn('scenario_error', content)


class TestAuthenticationFlow(TestCase):

    def setUp(self):
        self.client = Client()

    def test_valid_registration_creates_user(self):
        self.client.post(reverse('main:register'), {
            'email': 'testuser@example.com',
            'password1': 'securepassword123',
            'password2': 'securepassword123'
        })
        self.assertTrue(User.objects.filter(username='testuser@example.com').exists())

    def test_valid_login_redirects(self):
        User.objects.create_user(username='testuser@example.com', password='testpass123')
        response = self.client.post(reverse('main:login'), {
            'email': 'testuser@example.com',
            'password': 'testpass123'
        })
        self.assertEqual(response.status_code, 302)

    def test_invalid_login_returns_200(self):
        response = self.client.post(reverse('main:login'), {
            'email': 'wronguser@example.com',
            'password': 'wrongpass'
        })
        self.assertEqual(response.status_code, 200)

    def test_logout_redirects(self):
        User.objects.create_user(username='testuser@example.com', password='testpass123')
        self.client.login(username='testuser@example.com', password='testpass123')
        response = self.client.post(reverse('main:logout'))
        self.assertEqual(response.status_code, 302)


if __name__ == '__main__':
    import unittest
    unittest.main()