import unittest
from unittest.mock import patch, MagicMock
import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))
from app.strava_calls import (
    ACTIVITY_STREAM_KEYS,
    StravaAPIError,
    fetch_segment_data,
    get_activities,
    get_activity_streams,
    get_power_stream,
)

class TestStravaCalls(unittest.TestCase):

    @patch('app.strava_calls.get_access_token')
    @patch('app.strava_calls.requests.get')
    def test_fetch_segment_data(self, mock_get, mock_get_access_token):
        mock_get_access_token.return_value = 'fake_access_token'
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            'latlng': {'data': [[37.7749, -122.4194], [37.7750, -122.4195]]},
            'altitude': {'data': [10, 20]}
        }
        mock_get.return_value = mock_response

        segment_id = 123456
        result = fetch_segment_data(segment_id, user_id='test-user')
        mock_get_access_token.assert_called_once_with('test-user')
        self.assertIsNotNone(result)
        self.assertIn('latlng', result)
        self.assertIn('altitude', result)
        print("fetch_segment_data result:", result)

    @patch('app.strava_calls.get_access_token')
    @patch('app.strava_calls.requests.get')
    def test_get_activities(self, mock_get, mock_get_access_token):
        mock_get_access_token.return_value = 'fake_access_token'
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = [
            {'id': 1, 'name': 'Activity 1'},
            {'id': 2, 'name': 'Activity 2'}
        ]
        mock_get.return_value = mock_response

        result = get_activities(days=30, user_id='test-user')
        mock_get_access_token.assert_called_once_with('test-user')
        self.assertIsNotNone(result)
        self.assertIsInstance(result, list)
        self.assertGreater(len(result), 0)
        print("get_activities result:", result)

    @patch('app.strava_calls.get_access_token')
    @patch('app.strava_calls.requests.get')
    def test_get_power_stream(self, mock_get, mock_get_access_token):
        mock_get_access_token.return_value = 'fake_access_token'
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            'watts': {'data': [100, 200, 150, None, 250]}
        }
        mock_get.return_value = mock_response

        activity_id = 123456
        result = get_power_stream(activity_id, user_id='test-user')
        mock_get_access_token.assert_called_once_with('test-user')
        self.assertIsNotNone(result)
        self.assertIsInstance(result, list)
        self.assertGreater(len(result), 0)
        self.assertNotIn(None, result)
        print("get_power_stream result:", result)

    @patch('app.strava_calls.get_access_token')
    @patch('app.strava_calls.requests.get')
    def test_get_activity_streams_aligns_optional_data(
            self, mock_get, mock_get_access_token):
        mock_get_access_token.return_value = 'fake_access_token'
        required = {
            'time': [0, 1, 2],
            'distance': [0, 8, 17],
            'altitude': [100, 100.2, 100.5],
            'velocity_smooth': [8, 8, 9],
            'watts': [200, 210, 220],
            'moving': [True, True, True],
            'grade_smooth': [0, 1, 2],
        }
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            key: {'data': values} for key, values in required.items()
        }
        mock_get.return_value = mock_response

        result = get_activity_streams(123456, user_id='test-user')

        self.assertEqual(set(result), set(ACTIVITY_STREAM_KEYS))
        self.assertEqual(result['time'], [0, 1, 2])
        self.assertEqual(result['latlng'], [None, None, None])
        self.assertEqual(result['cadence'], [None, None, None])

    @patch('app.strava_calls.get_access_token')
    @patch('app.strava_calls.requests.get')
    def test_get_activity_streams_rejects_misalignment(
            self, mock_get, mock_get_access_token):
        mock_get_access_token.return_value = 'fake_access_token'
        stream_data = {
            'time': [0, 1, 2],
            'distance': [0, 8],
            'altitude': [100, 100.2, 100.5],
            'velocity_smooth': [8, 8, 9],
            'watts': [200, 210, 220],
            'moving': [True, True, True],
            'grade_smooth': [0, 1, 2],
        }
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            key: {'data': values} for key, values in stream_data.items()
        }
        mock_get.return_value = mock_response

        with self.assertRaisesRegex(StravaAPIError, 'misaligned'):
            get_activity_streams(123456, user_id='test-user')

if __name__ == '__main__':
    unittest.main()