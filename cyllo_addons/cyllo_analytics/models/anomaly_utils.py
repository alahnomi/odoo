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
"""Generic statistical outlier scoring for an arbitrary dashboard-sheet chart.

Deliberately data-source-agnostic: a dashboard sheet can plot anything (sales,
stock, headcount, a KPI with no calendar meaning at all), so this does not
assume daily dates or weekly seasonality the way a sales-specific tool might.
It flags a point as unusual with a robust (median / MAD) z-score against the
chart's own series -- no ORM, no SQL, no Odoo import, so it is trivial to
unit-test and to reuse from anywhere.

No third-party package is needed: everything here is the Python standard
library.

``weekday_seasonality`` below is the one exception to "no calendar
assumptions": it is opt-in, used only when explaining a single already-
flagged point (never during scoring itself), and silently returns ``None``
the moment the dimension doesn't look like dates.
"""
import datetime
import functools
import statistics

# Iglewicz & Hoaglin's constant that makes the MAD comparable to a normal
# distribution's standard deviation (same constant used by Twitter's
# Seasonal-Hybrid ESD and by this project's own daily-sales anomaly checks).
MAD_CONSTANT = 0.6745
# Flag a point when its robust z-score magnitude exceeds this.
ROBUST_Z_THRESHOLD = 3.5
# Below this many points, a median/MAD estimate is too noisy to trust.
MIN_POINTS = 10

# Common date spellings a dimension label might use once formatted for display.
_DATE_FORMATS = (
    '%Y-%m-%d', '%Y/%m/%d', '%d-%m-%Y', '%d/%m/%Y', '%m-%d-%Y', '%m/%d/%Y',
    '%b %d, %Y', '%B %d, %Y', '%d %b %Y', '%d %B %Y',
)
WEEKDAY_NAMES = ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')
# Below this many series points, a per-weekday average is too noisy to trust.
MIN_WEEKDAY_SAMPLE = 14
# Below this many OTHER points on the same weekday, score_series() falls back
# to the plain global z-score for that point instead of a seasonal one.
MIN_SAME_WEEKDAY_POINTS = 4


def _parse_date(label):
    """Best-effort date out of a dimension value -- a formatted display
    label (string) or a raw value straight out of a SQL row (``date``/
    ``datetime``), so both scoring (raw rows) and explain (chart labels)
    can share this."""
    if label is None:
        return None
    if isinstance(label, datetime.datetime):
        return label.date()
    if isinstance(label, datetime.date):
        return label
    text = str(label).strip()
    if not text:
        return None
    return _parse_date_text(text)


@functools.lru_cache(maxsize=8192)
def _parse_date_text(text):
    """The string half of ``_parse_date``, cached: a chart repeats its labels across
    scoring, explaining and the evidence lookup, and each miss tries up to eleven
    formats (every failed ``strptime`` raises)."""
    try:
        return datetime.date.fromisoformat(text[:10])
    except ValueError:
        pass
    for fmt in _DATE_FORMATS:
        try:
            return datetime.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def weekday_seasonality(labels, values, target_index, direction=None):
    """Is this flagged point's weekday simply always higher/lower, or is
    this a one-off? Answered using only the chart's own already-aggregated
    series (the same ``labels``/``values`` the chart already draws) -- no
    DB access, no AI, so it's cheap and safe to run on every explain call.

    ``target_index`` is the flagged point's position in ``labels``/
    ``values`` (matches the ``index`` field ``score_series`` already
    returns per point). ``direction`` is that same point's ``'above'`` or
    ``'below'`` (as ``score_series`` already returns it) -- without it, a
    weekday that is naturally LOWER would still be reported as "explaining"
    an upward spike, which is backwards: a pattern only explains a
    deviation when it points the same way.

    Returns ``None`` -- meaning "no opinion", not "no pattern" -- when the
    labels don't look like dates, there's too little history to trust a
    per-weekday average, or ``target_index`` is out of range. Otherwise::

        {
            'target_weekday': str,
            'target_weekday_mean': float,  # mean of OTHER points on this weekday
            'other_weekdays_mean': float,  # mean of all points on other weekdays
            'explains_deviation': bool,    # this weekday runs high/low in the SAME direction as the point
        }
    """
    if not labels or target_index is None or not (0 <= target_index < len(labels)):
        return None
    if len(labels) < MIN_WEEKDAY_SAMPLE:
        return None

    parsed = [_parse_date(label) for label in labels]
    if sum(1 for d in parsed if d is not None) < len(labels) * 0.8:
        return None

    target_date = parsed[target_index]
    if target_date is None:
        return None

    by_weekday = {}
    for i, (d, v) in enumerate(zip(parsed, values)):
        if d is None or i == target_index or v is None:
            continue
        by_weekday.setdefault(d.weekday(), []).append(float(v))

    target_wd = target_date.weekday()
    target_wd_values = by_weekday.get(target_wd) or []
    other_values = [v for wd, vs in by_weekday.items() if wd != target_wd for v in vs]
    if len(target_wd_values) < 2 or not other_values:
        return None

    # Median, not mean: a cluster of duplicate-entry anomalies sharing the
    # SAME weekday as the point being explained would otherwise inflate its
    # own "normal for this weekday" baseline (the mean of 7 other $11,500
    # duplicates is nowhere near typical), making a batch of duplicates look
    # like a seasonal pattern explains itself. The *_mean keys are kept for
    # callers already reading them.
    target_wd_mean = statistics.median(target_wd_values)
    other_mean = statistics.median(other_values)
    ratio = (target_wd_mean / other_mean) if other_mean else None
    if ratio is None:
        explains = False
    elif direction == 'above':
        explains = ratio >= 1.2
    elif direction == 'below':
        explains = ratio <= 0.8
    else:
        explains = ratio >= 1.2 or ratio <= 0.8

    return {
        'target_weekday': WEEKDAY_NAMES[target_wd],
        'target_weekday_mean': round(target_wd_mean, 2),
        'other_weekdays_mean': round(other_mean, 2),
        'explains_deviation': explains,
    }


def score_series(values, threshold=ROBUST_Z_THRESHOLD, dates=None):
    """Score every point in ``values`` for how statistically unusual it is.

    ``values`` is a flat list of numbers (``None`` is treated as 0), in the
    same order as the chart draws them -- the caller's dimension order, not
    necessarily calendar time.

    ``threshold`` is the robust z-score magnitude above which a point is
    flagged (lower = more sensitive, flags more points; higher = stricter).
    Defaults to ``ROBUST_Z_THRESHOLD`` when not given a per-sheet value.

    ``dates`` is optional: the same-length list of dimension values the
    chart plotted ``values`` against (raw ``date``/``datetime`` or a
    formatted label -- see ``_parse_date``). When omitted, scoring is pure
    global median/MAD, same as always. When given and dates can actually be
    parsed from it, a point also needs to be unusual AGAINST ITS OWN
    WEEKDAY'S history to be flagged -- a Friday that is always busy stops
    being flagged just for being busier than Monday, while a Friday that is
    unusual even for a Friday still is. This is still opt-in and silent:
    falls back to pure global scoring the moment dates don't parse or a
    weekday doesn't have enough history of its own (MIN_SAME_WEEKDAY_POINTS).

    Returns ``{'ok': False, 'message': str}`` when there are too few points
    to say anything reliable, otherwise ``{'ok': True, 'points': [...]}``
    with one entry per input value::

        {
            'index': int,
            'actual': float,
            'expected_low': float, 'expected_mid': float, 'expected_high': float,
            'deviation_pct': float,
            'z_score': float,
            'weekday_z_score': float | None,  # None when no seasonal baseline applied
            'is_anomaly': bool,
            'direction': 'above' | 'below',
        }
    """
    n = len(values)
    if n < MIN_POINTS:
        return {
            'ok': False,
            'message': (
                "Only %d data point(s) on this chart; at least %d are "
                "needed to tell a normal point from an unusual one."
            ) % (n, MIN_POINTS),
        }

    series = [float(v) if v is not None else 0.0 for v in values]
    med = statistics.median(series)
    abs_devs = [abs(v - med) for v in series]
    mad = statistics.median(abs_devs)
    # A flat/near-flat series has MAD ~0; floor it so division stays sane
    # instead of flagging every point (or none) off floating-point noise.
    mad_safe = mad if mad > 1e-9 else max(1e-9, abs(med) * 0.01 + 1e-6)

    all_non_negative = all(v >= 0 for v in series)
    half_width = threshold * mad_safe / MAD_CONSTANT
    expected_low = med - half_width
    expected_high = med + half_width
    if all_non_negative:
        expected_low = max(0.0, expected_low)

    # Seasonal (weekday) baseline, opt-in: only built when `dates` parses
    # well enough across the series to trust it.
    weekday_of = [None] * n
    weekday_indexes = {}  # weekday -> positions of the points that fall on it
    if dates is not None and len(dates) == n:
        parsed = [_parse_date(d) for d in dates]
        if sum(1 for d in parsed if d is not None) >= n * 0.8:
            for i, d in enumerate(parsed):
                if d is None:
                    continue
                wd = d.weekday()
                weekday_of[i] = wd
                weekday_indexes.setdefault(wd, []).append(i)

    def weekday_baseline(i, wd):
        """(median, mad_safe) of the OTHER points on point ``i``'s weekday, or None
        when that weekday has too little history of its own.

        Only ever needed for a point the global score already flagged, so it is
        computed on demand. It used to be built up front for every point, which
        made the whole pass quadratic in the number of points per weekday.
        """
        idxs = weekday_indexes.get(wd)
        if not idxs or len(idxs) - 1 < MIN_SAME_WEEKDAY_POINTS:
            return None
        others = [series[j] for j in idxs if j != i]
        wd_med = statistics.median(others)
        wd_mad = statistics.median([abs(v - wd_med) for v in others])
        wd_mad_safe = wd_mad if wd_mad > 1e-9 else max(1e-9, abs(wd_med) * 0.01 + 1e-6)
        return wd_med, wd_mad_safe

    points = []
    for i, actual in enumerate(series):
        z = MAD_CONSTANT * (actual - med) / mad_safe
        if med:
            deviation_pct = (actual - med) / med * 100.0
        else:
            deviation_pct = 100.0 if actual else 0.0

        weekday_z = None
        is_anomaly = bool(abs(z) > threshold)
        wd = weekday_of[i]
        per_point_stats = weekday_baseline(i, wd) if is_anomaly and wd is not None else None
        if is_anomaly and per_point_stats:
            wd_med, wd_mad_safe = per_point_stats
            weekday_z = MAD_CONSTANT * (actual - wd_med) / wd_mad_safe
            is_anomaly = abs(weekday_z) > threshold

        points.append({
            'index': i,
            'actual': round(actual, 2),
            'expected_low': round(expected_low, 2),
            'expected_mid': round(med, 2),
            'expected_high': round(expected_high, 2),
            'deviation_pct': round(deviation_pct, 2),
            'z_score': round(z, 2),
            'weekday_z_score': round(weekday_z, 2) if weekday_z is not None else None,
            'is_anomaly': is_anomaly,
            'direction': 'above' if actual >= med else 'below',
        })

    return {'ok': True, 'points': points}
