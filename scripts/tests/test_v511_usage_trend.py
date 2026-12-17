from datetime import date
try:
    from shared.lib import model_usage_api as usage
except ModuleNotFoundError:
    from lib import model_usage_api as usage


def test_unpriced_requests_and_mixed_currencies_are_not_zero():
    today = date(2026, 12, 16)
    rows = [dict(created_at=today, total_tokens=10, currency="CNY", cost=None),
            dict(created_at=today, total_tokens=5, currency="CNY", cost="1.2"),
            dict(created_at="2026-12-15", total_tokens=3, currency="USD", cost="0.1"),
            dict(created_at="2026-12-15", total_tokens=8, currency="CNY", cost="2"),
            dict(created_at="2026-12-14", total_tokens=None, currency="CNY", cost=0),
            dict(created_at="invalid", cost=55)]
    trend, malformed = usage._wallboard_trend(rows, today)
    assert malformed and len(trend) == 14
    assert trend[-1]["cost"] is None and trend[-1]["tokens"] == 15
    assert trend[-2]["cost"] is None and trend[-2]["currency"] == "MIXED"
    assert trend[-3]["cost"] == 0 and trend[-3]["tokens"] is None
    assert trend[-4]["cost"] is None and trend[-4]["requests"] == 0


def test_window_and_truncation_preserve_real_zero_and_omit_unknown():
    today = date(2026, 12, 16)
    first = dict(created_at="2026-12-03", total_tokens=0, cost=0, currency="USD")
    prior = dict(first, created_at="2026-12-02", total_tokens=999)
    rows = [first, prior] + [dict(first, created_at=today, total_tokens=1)] * 1998
    trend, source = usage._bounded_trend(rows, today)
    assert source["status"] == "CURRENT" and trend[0]["tokens"] == 0
    assert trend[-1]["tokens"] == 1998
    trend, source = usage._bounded_trend(rows + [dict(first, total_tokens=1000)], today)
    assert source["truncated"] and source["status"] == "PARTIAL"
    assert trend[0]["tokens"] == 0 and trend[0]["cost"] == 0
    assert trend[1]["requests"] == 0 and trend[1]["cost"] is None
