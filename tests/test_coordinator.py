"""Tests for the data update coordinator."""

from datetime import timedelta

import pytest
from homeassistant.config_entries import ConfigEntryState

from tests.conftest import ZONE_URL, load_fixture, setup_entry
from tests.const import CONFIG_DATA, CONFIG_DATA_TRACKER

HEAT_SENSOR = "sensor.nws_alerts_heat"


async def test_outage_keeps_then_drops_alerts(hass, mock_api, freezer):
    """A short outage keeps the last alerts; a long one makes sensors unavailable."""
    entry = await setup_entry(hass, CONFIG_DATA)

    async def refresh(**reply):
        mock_api.clear_requests()
        mock_api.get(ZONE_URL, **reply)
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        return hass.states.get(HEAT_SENSOR).state

    freezer.tick(timedelta(minutes=9))
    assert await refresh(status=500) == "warning"
    freezer.tick(timedelta(minutes=2))
    assert await refresh(status=500) == "unavailable"
    assert await refresh(text=load_fixture("api.json")) == "warning"


@pytest.mark.parametrize(
    ("status", "level", "message"),
    [
        (503, "INFO", "problem on their end (HTTP 503)"),
        (404, "ERROR", "Unable to fetch NWS alerts"),
    ],
)
async def test_outage_log_level(
    hass, mock_api, freezer, caplog, status, level, message
):
    """NWS server problems are logged at info level, other failures as errors."""
    entry = await setup_entry(hass, CONFIG_DATA)
    mock_api.clear_requests()
    mock_api.get(ZONE_URL, status=status)
    freezer.tick(timedelta(minutes=11))
    caplog.clear()
    await entry.runtime_data.async_refresh()
    [record] = [r for r in caplog.records if message in r.getMessage()]
    assert record.levelname == level


async def test_first_refresh_failure_is_retried(hass, mock_api_error):
    """Setup is retried when the API is down."""
    entry = await setup_entry(hass, CONFIG_DATA)
    assert entry.state is ConfigEntryState.SETUP_RETRY


@pytest.mark.parametrize("attributes", [None, {"source_type": "router"}])
async def test_tracker_without_coordinates(hass, aioclient_mock, attributes):
    """Missing trackers and trackers without coordinates report a clear error."""
    if attributes is not None:
        hass.states.async_set("device_tracker.phone", "home", attributes)
    entry = await setup_entry(hass, CONFIG_DATA_TRACKER)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert "does not report GPS coordinates" in entry.reason
    assert aioclient_mock.call_count == 0


async def test_tracker_follows_position(hass, aioclient_mock):
    """Alerts are fetched for the current position of the tracker."""
    url = "https://api.weather.gov/alerts/active?point="
    aioclient_mock.get(f"{url}45,-90", text='{"features": []}')
    aioclient_mock.get(f"{url}0,-90", text='{"features": []}')
    hass.states.async_set(
        "device_tracker.phone", "x", {"latitude": 45, "longitude": -90}
    )
    entry = await setup_entry(hass, CONFIG_DATA_TRACKER)
    hass.states.async_set(
        "device_tracker.phone", "x", {"latitude": 0, "longitude": -90}
    )
    await entry.runtime_data.async_refresh()
    assert [str(call[1]) for call in aioclient_mock.mock_calls] == [
        f"{url}45,-90",
        f"{url}0,-90",
    ]


async def test_unknown_event_warns_once(hass, mock_api_unknown_event, caplog):
    """Alert types without a sensor are reported once, not on every update."""
    entry = await setup_entry(hass, CONFIG_DATA)
    await entry.runtime_data.async_refresh()
    assert "Completely Unknown Event Warning" in caplog.text
    assert caplog.text.count("not mapped to any sensor group") == 1


async def test_known_events_do_not_warn(hass, mock_api, caplog):
    """Known alert types are not reported."""
    await setup_entry(hass, CONFIG_DATA)
    assert "not mapped to any sensor group" not in caplog.text
