"""NWS Individual Alerts."""

from __future__ import annotations

import logging

from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError

from .const import (
    CONF_GPS_LOC,
    CONF_INTERVAL,
    CONF_TIMEOUT,
    CONF_TRACKER,
    CONF_ZONE_ID,
    DEFAULT_INTERVAL,
    DEFAULT_TIMEOUT,
    DOMAIN,
    MAX_INTERVAL,
    MAX_TIMEOUT,
    MIN_INTERVAL,
    MIN_TIMEOUT,
    PLATFORMS,
)
from .coordinator import AlertsDataUpdateCoordinator, NWSConfigEntry

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: NWSConfigEntry) -> bool:
    """Set up NWS Individual Alerts from a config entry."""
    if not any(
        entry.data.get(key) for key in (CONF_ZONE_ID, CONF_GPS_LOC, CONF_TRACKER)
    ):
        # Versions before 2026.12.0 could erase the configuration when renaming an entry.
        raise ConfigEntryError(
            translation_domain=DOMAIN, translation_key="missing_location"
        )

    coordinator = AlertsDataUpdateCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: NWSConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_migrate_entry(hass: HomeAssistant, entry: NWSConfigEntry) -> bool:
    """Migrate an old config entry."""
    if entry.version > 3:
        # Downgraded from a future version
        return False

    if entry.version < 3:
        # 1 -> 2 added the interval and timeout.
        # 2 -> 3 moved them to the options, leaving only the name and location in data.
        _LOGGER.debug("Migrating entry from version %s to 3", entry.version)
        data = dict(entry.data)
        interval = data.pop(CONF_INTERVAL, DEFAULT_INTERVAL)
        timeout = data.pop(CONF_TIMEOUT, DEFAULT_TIMEOUT)
        data.setdefault(CONF_NAME, entry.title)
        for key in (CONF_GPS_LOC, CONF_ZONE_ID):
            if key in data:
                data[key] = data[key].replace(" ", "")

        hass.config_entries.async_update_entry(
            entry,
            data=data,
            options={
                CONF_INTERVAL: min(max(interval, MIN_INTERVAL), MAX_INTERVAL),
                CONF_TIMEOUT: min(max(timeout, MIN_TIMEOUT), MAX_TIMEOUT),
            },
            version=3,
        )

    return True
