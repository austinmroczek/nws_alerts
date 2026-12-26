"""Tests for the config, reconfigure and options flows."""

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType, InvalidData

from custom_components.nws_individual_alerts.const import DOMAIN
from tests.conftest import POINT_URL, ZONE_URL, load_fixture, setup_entry
from tests.const import CONFIG_DATA, CONFIG_DATA_GPS, CONFIG_DATA_TRACKER, OPTIONS

ZONES_URL = "https://api.weather.gov/zones?point=32.87336,-117.22743"
SETTINGS = {"interval": 5, "timeout": 60}


@pytest.fixture(autouse=True)
def mock_home_zones(aioclient_mock):
    """Mock the lookup of the zones around the Home Assistant location."""
    aioclient_mock.get(
        ZONES_URL,
        text='{"features": [{"properties": {"id": "CAC073"}}, {"properties": {"id": "CAZ043"}}]}',
    )


async def _open(hass, *steps):
    """Start a user flow and walk through its menus."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    for step in steps:
        assert result["type"] is FlowResultType.MENU
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"next_step_id": step}
        )
    assert result["type"] is FlowResultType.FORM
    return result


async def _submit(hass, result, user_input):
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input
    )
    await hass.async_block_till_done()
    return result


@pytest.mark.parametrize(
    ("steps", "entered", "stored"),
    [
        (["zone"], {"zone_id": "azz540, AZC013"}, {"zone_id": "AZZ540,AZC013"}),
        (
            ["gps", "gps_loc"],
            {"gps_loc": "33.45, -112.07"},
            {"gps_loc": "33.45,-112.07"},
        ),
        (["gps", "gps_tracker"], {"tracker": "device_tracker.phone"}, None),
    ],
)
async def test_user_flow(hass, mock_api, steps, entered, stored):
    """Every lookup method creates a working entry."""
    hass.states.async_set(
        "device_tracker.phone", "home", {"latitude": 33.45, "longitude": -112.07}
    )
    result = await _open(hass, *steps)
    result = await _submit(hass, result, {"name": "Home", **entered, **SETTINGS})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Home"
    assert result["data"] == {"name": "Home", **(stored or entered)}
    assert result["options"] == SETTINGS
    assert result["result"].state is ConfigEntryState.LOADED


async def test_zone_form_suggests_home_zones(hass):
    """The zones around home are suggested."""
    result = await _open(hass, "zone")
    key = next(key for key in result["data_schema"].schema if key == "zone_id")
    assert key.description["suggested_value"] == "CAC073,CAZ043"
    assert result["description_placeholders"]["zones_url"].startswith("https://")


async def test_zone_form_works_without_suggestion(hass, aioclient_mock):
    """The form still opens when the zone lookup fails."""
    aioclient_mock.clear_requests()
    aioclient_mock.get(ZONES_URL, exc=TimeoutError())
    await _open(hass, "zone")


@pytest.mark.parametrize(
    ("status", "errors"),
    [(400, {"zone_id": "invalid_location"}), (503, {"base": "cannot_connect"})],
)
async def test_errors_are_recoverable(hass, aioclient_mock, status, errors):
    """The user can correct a rejected location."""
    aioclient_mock.get(ZONE_URL, status=status)
    user_input = {**CONFIG_DATA, **SETTINGS}
    result = await _submit(hass, await _open(hass, "zone"), user_input)
    assert result["errors"] == errors

    aioclient_mock.clear_requests()
    aioclient_mock.get(ZONE_URL, text=load_fixture("api.json"))
    result = await _submit(hass, result, user_input)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_blank_location_is_rejected(hass):
    """Whitespace is not a location."""
    result = await _open(hass, "zone")
    result = await _submit(hass, result, {"name": "Home", "zone_id": " ", **SETTINGS})
    assert result["errors"] == {"zone_id": "invalid_location"}


async def test_tracker_needs_coordinates(hass):
    """Trackers without coordinates are rejected."""
    hass.states.async_set("device_tracker.phone", "home", {"source_type": "router"})
    result = await _open(hass, "gps", "gps_tracker")
    result = await _submit(hass, result, {**CONFIG_DATA_TRACKER, **SETTINGS})
    assert result["errors"] == {"tracker": "no_coordinates"}


async def test_interval_has_a_minimum(hass):
    """The API cannot be polled continuously."""
    result = await _open(hass, "zone")
    with pytest.raises(InvalidData):
        await _submit(hass, result, {**CONFIG_DATA, "interval": 0, "timeout": 60})


async def test_duplicate_is_rejected(hass, mock_api):
    """The same location cannot be added twice."""
    await setup_entry(hass, CONFIG_DATA)
    result = await _submit(hass, await _open(hass, "zone"), {**CONFIG_DATA, **SETTINGS})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize("data", [CONFIG_DATA, {}])
async def test_reconfigure(hass, mock_api, data):
    """The lookup method can be changed, also to repair an erased entry."""
    entry = await setup_entry(hass, data)
    result = await entry.start_reconfigure_flow(hass)
    result = await _submit(hass, result, {"next_step_id": "gps_loc"})
    assert list(result["data_schema"].schema) == ["gps_loc"]
    result = await _submit(hass, result, {"gps_loc": "33.45,-112.07"})
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == CONFIG_DATA_GPS
    assert entry.options == OPTIONS
    assert entry.state is ConfigEntryState.LOADED
    assert str(mock_api.mock_calls[-1][1]) == POINT_URL


async def test_options_reload_entry(hass, mock_api):
    """New options are applied immediately."""
    entry = await setup_entry(hass, CONFIG_DATA)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], SETTINGS
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == SETTINGS
    assert entry.data == CONFIG_DATA
    assert entry.runtime_data.update_interval.total_seconds() == 300
