"""Tests for setup, unloading, migration and diagnostics."""

import pytest
from homeassistant.components.sensor import DOMAIN as SENSOR_DOMAIN
from homeassistant.config_entries import ConfigEntryState

from custom_components.nws_individual_alerts.alert_types import ALERT_GROUPS
from custom_components.nws_individual_alerts.diagnostics import (
    async_get_config_entry_diagnostics,
)
from tests.conftest import setup_entry
from tests.const import CONFIG_DATA, CONFIG_DATA_GPS, OPTIONS

# Alert count + last updated + one per alert group
EXPECTED_SENSOR_COUNT = 2 + len(ALERT_GROUPS)


@pytest.mark.parametrize("data", [CONFIG_DATA, CONFIG_DATA_GPS])
async def test_setup_and_unload(hass, mock_api, data):
    """An entry creates all sensors and removes them again."""
    entry = await setup_entry(hass, data)
    assert entry.state is ConfigEntryState.LOADED
    assert len(hass.states.async_entity_ids(SENSOR_DOMAIN)) == EXPECTED_SENSOR_COUNT

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED

    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert len(hass.states.async_entity_ids(SENSOR_DOMAIN)) == 0


async def test_rename_keeps_configuration(hass, mock_api):
    """Renaming an entry must not erase its configuration."""
    entry = await setup_entry(hass, CONFIG_DATA)
    hass.config_entries.async_update_entry(entry, title="Renamed")
    await hass.async_block_till_done()
    assert entry.data == CONFIG_DATA
    assert entry.state is ConfigEntryState.LOADED


V2_DATA = {**CONFIG_DATA, "zone_id": "AZZ540, AZC013", "interval": 5, "timeout": 60}


@pytest.mark.parametrize(
    ("version", "data", "options", "expected_options"),
    [
        (1, CONFIG_DATA, {}, OPTIONS),
        (2, V2_DATA, {}, {"interval": 5, "timeout": 60}),
        # Earlier versions stored a full copy of the data in the options
        (2, V2_DATA, V2_DATA, {"interval": 5, "timeout": 60}),
        (
            2,
            {**V2_DATA, "interval": 0, "timeout": 900},
            {},
            {"interval": 1, "timeout": 300},
        ),
    ],
)
async def test_migration(hass, mock_api, version, data, options, expected_options):
    """Old entries are converted to version 3 and still load."""
    entry = await setup_entry(hass, data, version=version, options=options)
    assert entry.version == 3
    assert entry.data == CONFIG_DATA
    assert entry.options == expected_options
    assert entry.state is ConfigEntryState.LOADED


async def test_future_version_is_rejected(hass):
    """Entries from a newer version are not touched."""
    entry = await setup_entry(hass, CONFIG_DATA, version=4)
    assert entry.state is ConfigEntryState.MIGRATION_ERROR


async def test_erased_entry_reports_missing_location(hass):
    """Entries erased by the old rename bug explain how to recover."""
    entry = await setup_entry(hass, {}, version=2, options={})
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert "Reconfigure" in entry.reason


async def test_diagnostics_hide_location(hass, mock_api):
    """Diagnostics include the state but not the location."""
    entry = await setup_entry(hass, CONFIG_DATA)
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["options"] == OPTIONS
    assert len(result["active_events"]) == 2
    assert "AZZ540" not in str(result)
