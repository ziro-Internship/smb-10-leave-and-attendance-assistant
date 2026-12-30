from datetime import date

import yaml

import app.client_config as client_config


def configure_weekend_rule(tmp_path, monkeypatch, rule):
    config = {
        "client": {"name": "Test Client"},
        "leave": {"balance_year": 2027, "policies": {}},
        "working_days": {
            "days": [
                "Monday", "Tuesday", "Wednesday",
                "Thursday", "Friday", "Saturday",
            ],
            "weekend_rule": rule,
            "holidays_file": "data/holidays.csv",
        },
        "approvals": {},
    }

    config_file = tmp_path / "client.yaml"
    config_file.write_text(yaml.safe_dump(config), encoding="utf-8")

    monkeypatch.setattr(
        client_config, "CLIENT_CONFIG_PATH", config_file
    )
    client_config.load_client_config.cache_clear()


def test_all_saturdays_and_sundays_off(tmp_path, monkeypatch):
    configure_weekend_rule(
        tmp_path, monkeypatch, "all_saturdays_sundays_off"
    )

    weekdays = client_config.get_working_weekdays()

    assert 5 not in weekdays
    assert 6 not in weekdays
    assert not client_config.is_working_day(date(2027, 1, 2))


def test_second_and_fourth_saturdays_off(tmp_path, monkeypatch):
    configure_weekend_rule(
        tmp_path, monkeypatch, "second_fourth_saturdays_off"
    )

    assert client_config.is_working_day(date(2027, 1, 2))
    assert not client_config.is_working_day(date(2027, 1, 9))
    assert client_config.is_working_day(date(2027, 1, 16))
    assert not client_config.is_working_day(date(2027, 1, 23))
    assert client_config.is_working_day(date(2027, 1, 30))


def test_all_saturdays_working(tmp_path, monkeypatch):
    configure_weekend_rule(
        tmp_path, monkeypatch, "all_saturdays_working"
    )

    assert client_config.is_working_day(date(2027, 1, 2))
    assert client_config.is_working_day(date(2027, 1, 9))
    assert not client_config.is_working_day(date(2027, 1, 3))