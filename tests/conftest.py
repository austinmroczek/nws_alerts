"""Fixtures for tests."""

import os
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntry
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nws_individual_alerts.const import DOMAIN
from tests.const import OPTIONS

pytest_plugins = "pytest_homeassistant_custom_component"

API_URL = "https://api.weather.gov"
ZONE_URL = "https://api.weather.gov/alerts/active?zone=AZZ540,AZC013"
POINT_URL = "https://api.weather.gov/alerts/active?point=33.45,-112.07"


# This fixture enables loading custom integrations in all tests.
@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable custom integration tests."""
    yield


# Prevent HomeAssistant from attempting to create/dismiss persistent notifications.
@pytest.fixture(name="skip_notifications", autouse=True)
def skip_notifications_fixture():
    """Skip notification calls."""
    with (
        patch("homeassistant.components.persistent_notification.async_create"),
        patch("homeassistant.components.persistent_notification.async_dismiss"),
    ):
        yield


def load_fixture(filename):
    """Load a fixture file as a string."""
    path = os.path.join(os.path.dirname(__file__), "fixtures", filename)
    with open(path, encoding="utf-8") as fptr:
        return fptr.read()


def _mock_alerts(aioclient_mock, **kwargs):
    """Mock the zone and point alert endpoints with the same response."""
    aioclient_mock.get(ZONE_URL, **kwargs)
    aioclient_mock.get(POINT_URL, **kwargs)
    return aioclient_mock


@pytest.fixture
def mock_api(aioclient_mock):
    """Mock the NWS API with two active alerts (Excessive Heat Warning + Air Quality Alert)."""
    return _mock_alerts(aioclient_mock, text=load_fixture("api.json"))


@pytest.fixture
def mock_api_empty(aioclient_mock):
    """Mock the NWS API with no active alerts."""
    return _mock_alerts(aioclient_mock, text=load_fixture("empty_api.json"))


@pytest.fixture
def mock_api_tornado(aioclient_mock):
    """Mock the NWS API with a Tornado Warning and a Flood Watch."""
    return _mock_alerts(aioclient_mock, text=load_fixture("tornado_warning_api.json"))


@pytest.fixture
def mock_api_unknown_event(aioclient_mock):
    """Mock the NWS API with an alert type not in any sensor group."""
    return _mock_alerts(aioclient_mock, text=load_fixture("unknown_event_api.json"))


@pytest.fixture
def mock_api_error(aioclient_mock):
    """Mock the NWS API returning HTTP 500."""
    return _mock_alerts(aioclient_mock, status=500)


async def setup_entry(hass, data, *, version=3, options=OPTIONS) -> ConfigEntry:
    """Add a config entry and set it up."""
    entry = MockConfigEntry(
        domain=DOMAIN, title="NWS Alerts", version=version, data=data, options=options
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
