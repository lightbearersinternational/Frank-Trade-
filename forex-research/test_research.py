import unittest
import pandas as pd
from research import session_name, next_pivot_target

class ResearchTests(unittest.TestCase):
    def test_london_open_dst_aware(self):
        # 08:30 London local in winter = 08:30 UTC.
        self.assertEqual(session_name(pd.Timestamp("2026-01-12T08:30:00Z")), "london_open")
        # 08:30 London local in summer = 07:30 UTC.
        self.assertEqual(session_name(pd.Timestamp("2026-07-13T07:30:00Z")), "london_open")

    def test_next_hourly_pivot_target(self):
        row = pd.Series({"P": 1.1000, "R1": 1.1050, "R2": 1.1100, "R3": 1.1150,
                         "S1": 1.0950, "S2": 1.0900, "S3": 1.0850})
        self.assertEqual(next_pivot_target(row, 1, 1.1010), ("R1", 1.1050))
        self.assertEqual(next_pivot_target(row, -1, 1.0990), ("P", 1.1))

if __name__ == "__main__":
    unittest.main()
