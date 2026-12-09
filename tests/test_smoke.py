from streaming_analytics.config import load_settings


def test_load_settings_has_modes():
    s = load_settings()
    assert s["n_users"]["demo"] == 20000
    assert s["n_users"]["full"] == 150000
    assert s["start_date"] == "2024-01-01"
