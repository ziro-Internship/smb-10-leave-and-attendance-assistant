"""Load client-specific settings from config/client.yaml."""

from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml


PROJECT_DIR = Path(__file__).resolve().parents[1]
CLIENT_CONFIG_PATH = PROJECT_DIR / "config" / "client.yaml"


@lru_cache(maxsize=1)
def load_client_config() -> dict:
    """Load and validate the active client's YAML configuration."""
    if not CLIENT_CONFIG_PATH.exists():
        raise FileNotFoundError(
            f"Client configuration not found: {CLIENT_CONFIG_PATH}"
        )

    with CLIENT_CONFIG_PATH.open("r", encoding="utf-8") as file:
        config = yaml.safe_load(file) or {}

    required_sections = ("client", "leave", "working_days", "approvals")

    for section in required_sections:
        if section not in config:
            raise ValueError(
                f"Missing '{section}' section in client.yaml"
            )

    return config


def get_balance_year() -> int:
    return int(load_client_config()["leave"]["balance_year"])


def get_working_weekdays() -> set[int]:
    """Return working weekdays based on the client's weekend rule."""
    weekday_numbers = {
        "monday": 0,
        "tuesday": 1,
        "wednesday": 2,
        "thursday": 3,
        "friday": 4,
        "saturday": 5,
        "sunday": 6,
    }

    settings = load_client_config()["working_days"]
    days = settings["days"]

    try:
        working_days = {
            weekday_numbers[day.strip().lower()]
            for day in days
        }
    except KeyError as exc:
        raise ValueError(f"Invalid working day: {exc.args[0]}") from exc

    weekend_rule = settings.get("weekend_rule", "").strip().lower()

    if weekend_rule == "all_saturdays_sundays_off":
        working_days.discard(5)
        working_days.discard(6)

    elif weekend_rule == "second_fourth_saturdays_off":
        working_days.add(5)
        working_days.discard(6)

    elif weekend_rule == "all_saturdays_working":
        working_days.add(5)
        working_days.discard(6)

    elif weekend_rule:
        raise ValueError(f"Invalid weekend rule: {weekend_rule}")

    return working_days

def get_policy_settings(leave_type: str) -> dict:
    """Return the configured settings for a leave type."""
    policies = load_client_config()["leave"]["policies"]

    for name, settings in policies.items():
        if name.strip().casefold() == leave_type.strip().casefold():
            return settings

    raise ValueError(f"Unknown leave type: {leave_type}")


def get_holidays_file() -> Path:
    """Return the configured holiday CSV path."""
    relative_path = load_client_config()["working_days"]["holidays_file"]
    return PROJECT_DIR / relative_path

def get_approval_settings() -> dict:
    """Return the active client's approval-routing settings."""
    return load_client_config()["approvals"]

def is_working_day(day: date) -> bool:
    """Check whether a date is a configured working day."""
    settings = load_client_config()["working_days"]
    working_weekdays = get_working_weekdays()

    if day.weekday() not in working_weekdays:
        return False

    weekend_rule = settings.get("weekend_rule", "").strip().lower()

    if weekend_rule == "second_fourth_saturdays_off" and day.weekday() == 5:
        occurrence = (day.day - 1) // 7 + 1
        return occurrence not in {2, 4}

    return True

def get_client_data_dir() -> Path:
    """Return the active client's data directory."""
    relative_path = load_client_config()["client"].get(
        "data_dir", "data"
    )
    return PROJECT_DIR / relative_path