import unittest
import pandas as pd
from app.cyber_detection import detect_authentication_risks

class AuthenticationDetectionTests(unittest.TestCase):
    def test_flags_failed_login_burst_and_success_after_failures(self):
        frame = pd.read_csv('authentication_sample.csv')
        findings = detect_authentication_risks(frame)
        types = {item['type'] for item in findings}
        self.assertIn('repeated_failed_logins', types)
        self.assertIn('success_after_repeated_failures', types)

    def test_rejects_missing_required_columns(self):
        with self.assertRaises(ValueError):
            detect_authentication_risks(pd.DataFrame({'user_id': ['a']}))

if __name__ == '__main__':
    unittest.main()
