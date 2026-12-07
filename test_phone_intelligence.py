import unittest
from unittest import mock

import requests

import phone_intelligence as pi


def fake_response(status, payload=None):
    response = mock.Mock(status_code=status)
    response.json.return_value = payload
    return response


@mock.patch.dict("os.environ", {pi.API_KEY_ENV: "test-key"})
class TestPhoneIntelligence(unittest.TestCase):
    def test_success_maps_fields_and_keeps_missing_as_none(self):
        session = mock.Mock()
        session.get.return_value = fake_response(200, {
            "phone_number": "14152007986",
            "phone_format": {"international": "+14152007986"},
            "phone_carrier": {"name": "T-Mobile", "line_type": "mobile"},
            "phone_validation": {"is_valid": True, "is_voip": False},
        })
        result = pi.lookup("+1 (415) 200-7986", session=session)
        self.assertEqual(result["carrier"], "T-Mobile")
        self.assertIs(result["is_valid"], True)
        self.assertIs(result["is_voip"], False)
        self.assertIsNone(result["country_code"])
        self.assertIsNone(result["risk_level"])
        _, kwargs = session.get.call_args
        self.assertEqual(kwargs["params"], {"phone": "+14152007986"})
        self.assertEqual(kwargs["timeout"], 10)
        self.assertNotIn("test-key", str(kwargs["params"]))

    def test_invalid_input_makes_no_request(self):
        session = mock.Mock()
        for bad in ["", "abc", "+0123456", "12345", "1" * 16, None]:
            with self.assertRaises(pi.InvalidPhoneError):
                pi.lookup(bad, session=session)
        session.get.assert_not_called()

    def test_missing_key(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(pi.AuthenticationError):
                pi.lookup("+14152007986", session=mock.Mock())

    def test_status_errors(self):
        cases = {400: pi.InvalidPhoneError, 401: pi.AuthenticationError,
                 422: pi.RateLimitError, 429: pi.RateLimitError,
                 500: pi.PhoneIntelligenceError, 503: pi.PhoneIntelligenceError}
        for status, error in cases.items():
            session = mock.Mock()
            session.get.return_value = fake_response(status, {})
            with self.assertRaises(error):
                pi.lookup("+14152007986", session=session)

    def test_timeout_and_bad_json(self):
        session = mock.Mock()
        session.get.side_effect = requests.Timeout()
        with self.assertRaises(pi.PhoneIntelligenceError):
            pi.lookup("+14152007986", session=session)
        session = mock.Mock()
        session.get.return_value = fake_response(200)
        session.get.return_value.json.side_effect = ValueError()
        with self.assertRaises(pi.PhoneIntelligenceError):
            pi.lookup("+14152007986", session=session)


if __name__ == "__main__":
    unittest.main()
