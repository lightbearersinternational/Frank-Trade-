import unittest
import pandas as pd
from research import session_name, next_pivot_target, resample_ohlc

class ResearchTests(unittest.TestCase):
    def test_london_open_dst_aware(self):
        self.assertEqual(session_name(pd.Timestamp("2026-01-12T08:30:00Z")), "london_open")
        self.assertEqual(session_name(pd.Timestamp("2026-07-13T07:30:00Z")), "london_open")

    def test_next_hourly_pivot_target(self):
        row = pd.Series({"P": 1.1000, "R1": 1.1050, "R2": 1.1100, "R3": 1.1150,
                         "S1": 1.0950, "S2": 1.0900, "S3": 1.0850})
        self.assertEqual(next_pivot_target(row, 1, 1.1010), ("R1", 1.1050))
        self.assertEqual(next_pivot_target(row, -1, 1.0990), ("S1", 1.0950))

    def test_m1_open_time_resampling_ends_bar_after_five_minutes(self):
        idx = pd.date_range("2026-01-05T08:00:00Z", periods=10, freq="min")
        bars = pd.DataFrame({
            "open": [1.1] * 10, "high": [1.101] * 10,
            "low": [1.099] * 10, "close": [1.1005] * 10
        }, index=idx)
        m5 = resample_ohlc(bars, "5min", "open")
        self.assertEqual(m5.index[0], pd.Timestamp("2026-01-05T08:05:00Z"))
        self.assertEqual(len(m5), 2)

if __name__ == "__main__":
    unittest.main()
