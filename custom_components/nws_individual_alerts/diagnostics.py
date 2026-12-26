"""Diagnostics for NWS Individual Alerts."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant

from .const import CONF_GPS_LOC, CONF_TRACKER, CONF_ZONE_ID
from .coordinator import NWSConfigEntry

TO_REDACT = {CONF_NAME, CONF_GPS_LOC, CONF_TRACKER, CONF_ZONE_ID}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: NWSConfigEntry
) -> dict[str, Any]:
    """Return diagnostics without anything that reveals the location."""
    coordinator = entry.runtime_data
    return {
        "data": async_redact_data(entry.data, TO_REDACT),
        "options": dict(entry.options),
        "last_update_success": coordinator.last_update_success,
        "last_updated": coordinator.data.last_updated.isoformat(),
        "active_events": [alert["Event"] for alert in coordinator.data.alerts],
    }
