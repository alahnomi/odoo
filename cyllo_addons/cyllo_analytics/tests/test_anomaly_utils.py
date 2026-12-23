# -*- coding: utf-8 -*-
#############################################################################
#
#    Cyllo Pvt. Ltd.
#
#    Copyright (C) 2025-TODAY Cyllo(<https://www.cyllo.com>)
#    Author: Cyllo(<https://www.cyllo.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
"""Pure-Python tests for anomaly_utils.score_series -- no Odoo required.

Run directly, without booting Odoo at all, from any directory::

    python3 /path/to/cyllo_analytics/tests/test_anomaly_utils.py -v
"""
import datetime
import os
import sys
import unittest

# anomaly_utils.py has zero Odoo/ORM dependency (stdlib only), so this test
# imports it straight off disk instead of via odoo.addons.* -- it needs no
# Odoo bootstrap and runs the same whether or not Odoo is even installed.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'models'))
import anomaly_utils  # noqa: E402


class TestAnomalyUtils(unittest.TestCase):

    def test_too_few_points_is_refused(self):
        result = anomaly_utils.score_series([10, 11, 9, 10, 12])
        self.assertFalse(result['ok'])
        self.assertIn('5 data point', result['message'])

    def test_flat_series_flags_nothing(self):
        values = [100, 102, 98, 101, 99, 100, 103, 97, 100, 101, 99, 102]
        result = anomaly_utils.score_series(values)
        self.assertTrue(result['ok'])
        self.assertFalse(any(p['is_anomaly'] for p in result['points']))

    def test_single_spike_is_flagged_and_only_that_point(self):
        values = [100, 102, 98, 101, 99, 100, 103, 97, 100, 101, 99, 100, 102, 500]
        result = anomaly_utils.score_series(values)
        self.assertTrue(result['ok'])
        flagged = [p['index'] for p in result['points'] if p['is_anomaly']]
        self.assertEqual(flagged, [13])
        spike = result['points'][13]
        self.assertEqual(spike['direction'], 'above')
        self.assertGreater(spike['z_score'], anomaly_utils.ROBUST_Z_THRESHOLD)
        self.assertEqual(spike['actual'], 500.0)

    def test_single_drop_is_flagged_as_below(self):
        values = [100, 102, 98, 101, 99, 100, 103, 97, 100, 101, 99, 100, 102, -400]
        result = anomaly_utils.score_series(values)
        flagged = [p for p in result['points'] if p['is_anomaly']]
        self.assertEqual(len(flagged), 1)
        self.assertEqual(flagged[0]['index'], 13)
        self.assertEqual(flagged[0]['direction'], 'below')

    def test_none_values_treated_as_zero(self):
        values = [10, 11, None, 10, 9, 11, 10, 9, 10, 11, 9]
        result = anomaly_utils.score_series(values)
        self.assertTrue(result['ok'])
        self.assertEqual(result['points'][2]['actual'], 0.0)

    def test_expected_low_clamped_to_zero_for_non_negative_series(self):
        values = [1, 2, 1, 2, 1, 2, 1, 2, 1, 2, 1]
        result = anomaly_utils.score_series(values)
        self.assertGreaterEqual(result['points'][0]['expected_low'], 0.0)

    def test_expected_low_not_clamped_when_series_has_negatives(self):
        values = [-5, 3, -2, 4, -1, 2, -3, 1, -4, 2, 0]
        result = anomaly_utils.score_series(values)
        # At least one point's expected_low should be allowed below zero —
        # clamping would be wrong for a measure like profit/variance.
        self.assertTrue(any(p['expected_low'] < 0 for p in result['points']))

    def test_constant_series_does_not_divide_by_zero(self):
        values = [50] * 12
        result = anomaly_utils.score_series(values)
        self.assertTrue(result['ok'])
        self.assertFalse(any(p['is_anomaly'] for p in result['points']))
        for p in result['points']:
            self.assertEqual(p['actual'], 50.0)

    def test_deviation_pct_zero_baseline(self):
        values = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 50]
        result = anomaly_utils.score_series(values)
        last = result['points'][-1]
        self.assertEqual(last['deviation_pct'], 100.0)

    def _weekly_pattern(self, weeks=8, friday_value=250, other_value=100):
        """A Monday-start series where every Friday runs high -- a regular
        weekly pattern, not an anomaly."""
        start = datetime.date(2024, 1, 1)  # a Monday
        dates, values = [], []
        for i in range(weeks * 7):
            d = start + datetime.timedelta(days=i)
            dates.append(d.isoformat())
            values.append(friday_value if d.weekday() == 4 else other_value)
        return dates, values

    def test_without_dates_a_regular_weekly_pattern_is_flagged(self):
        # Baseline: proves the seasonal behavior below is actually doing
        # something, not just "nothing is ever flagged".
        dates, values = self._weekly_pattern()
        result = anomaly_utils.score_series(values)
        flagged = [p for p in result['points'] if p['is_anomaly']]
        self.assertTrue(flagged)
        self.assertTrue(all(p['weekday_z_score'] is None for p in result['points']))

    def test_with_dates_a_regular_weekly_pattern_is_not_flagged(self):
        dates, values = self._weekly_pattern()
        result = anomaly_utils.score_series(values, dates=dates)
        self.assertFalse(any(p['is_anomaly'] for p in result['points']))

    def test_with_dates_a_friday_that_is_unusual_even_for_a_friday_is_flagged(self):
        dates, values = self._weekly_pattern()
        # One Friday (index 4) spikes far above the OTHER Fridays too.
        values[4] = 900
        result = anomaly_utils.score_series(values, dates=dates)
        flagged = [p['index'] for p in result['points'] if p['is_anomaly']]
        self.assertEqual(flagged, [4])
        self.assertIsNotNone(result['points'][4]['weekday_z_score'])

    def test_bad_date_labels_fall_back_to_global_scoring(self):
        values = [100, 102, 98, 101, 99, 100, 103, 97, 100, 101, 99, 100, 102, 500]
        dates = ['not a date'] * len(values)
        result = anomaly_utils.score_series(values, dates=dates)
        flagged = [p['index'] for p in result['points'] if p['is_anomaly']]
        self.assertEqual(flagged, [13])


if __name__ == '__main__':
    unittest.main()
