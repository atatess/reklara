import unittest

from uyum.client import parse_verdict


class ParseVerdictTest(unittest.TestCase):
    def test_routes_by_probability(self):
        for probability, expected in [(0.05, "pass"), (0.5, "lawyer"), (0.95, "fail")]:
            reply = f'```json\n{{"violation_probability": {probability}}}\n```'
            self.assertEqual(parse_verdict(reply)["route"], expected)

    def test_rejects_bad_replies(self):
        for reply in ["no json here", '{"violation_probability": 7}']:
            with self.assertRaises(ValueError):
                parse_verdict(reply)


if __name__ == "__main__":
    unittest.main()
