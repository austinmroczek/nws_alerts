"""DataUpdateCoordinator for NWS Individual Alerts."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_LATITUDE, ATTR_LONGITUDE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

try:
    # Logged at info level instead of error; missing from older Home Assistant.
    from homeassistant.helpers.update_coordinator import UpdateFailedUnreachable
except ImportError:
    UpdateFailedUnreachable = UpdateFailed
from homeassistant.util import dt as dt_util

from .alert_types import KNOWN_ALERT_TYPES
from .api import NWSClient, NWSError, NWSServerError
from .const import (
    CONF_GPS_LOC,
    CONF_INTERVAL,
    CONF_TIMEOUT,
    CONF_TRACKER,
    CONF_ZONE_ID,
    DEFAULT_INTERVAL,
    DEFAULT_TIMEOUT,
    DOMAIN,
    STALE_DATA_LIMIT,
    USER_AGENT,
)

_LOGGER = logging.getLogger(__name__)

type NWSConfigEntry = ConfigEntry[AlertsDataUpdateCoordinator]


@dataclass(frozen=True, slots=True)
class NWSAlertsData:
    """Result of a successful fetch."""

    alerts: list[dict[str, Any]]
    last_updated: datetime


def tracker_point(hass: HomeAssistant, entity_id: str) -> str | None:
    """Return the "lat,lon" position of a device tracker, if it reports one."""
    if (state := hass.states.get(entity_id)) is None:
        return None
    latitude = state.attributes.get(ATTR_LATITUDE)
    longitude = state.attributes.get(ATTR_LONGITUDE)
    if latitude is None or longitude is None:
        return None
    return f"{latitude},{longitude}"


class AlertsDataUpdateCoordinator(DataUpdateCoordinator[NWSAlertsData]):
    """Fetch the active alerts for one config entry."""

    config_entry: NWSConfigEntry

    def __init__(self, hass: HomeAssistant, entry: NWSConfigEntry) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=timedelta(
                minutes=entry.options.get(CONF_INTERVAL, DEFAULT_INTERVAL)
            ),
        )
        self._client = NWSClient(
            async_get_clientsession(hass),
            f"{USER_AGENT} ({entry.entry_id})",
            entry.options.get(CONF_TIMEOUT, DEFAULT_TIMEOUT),
        )
        self._reported_types: set[str] = set()

    async def _async_update_data(self) -> NWSAlertsData:
        """Fetch the active alerts, riding out short outages."""
        try:
            alerts = await self._async_fetch_alerts()
        except (NWSError, UpdateFailed) as err:
            # Never present old alerts as current for long.
            if (
                self.data is not None
                and dt_util.utcnow() - self.data.last_updated < STALE_DATA_LIMIT
            ):
                _LOGGER.debug("Update failed, keeping last known alerts: %s", err)
                return self.data
            if isinstance(err, UpdateFailed):
                raise
            if isinstance(err, NWSServerError):
                raise UpdateFailedUnreachable(
                    translation_domain=DOMAIN,
                    translation_key="server_error",
                    translation_placeholders={"status": str(err.status)},
                ) from err
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err

        self._report_unknown_types(alerts)
        return NWSAlertsData(alerts=alerts, last_updated=dt_util.utcnow())

    async def _async_fetch_alerts(self) -> list[dict[str, Any]]:
        """Fetch alerts for the configured location."""
        data = self.config_entry.data
        if zone_id := data.get(CONF_ZONE_ID):
            return await self._client.async_get_alerts(zone_id=zone_id)
        if tracker := data.get(CONF_TRACKER):
            if (point := tracker_point(self.hass, tracker)) is None:
                raise UpdateFailed(
                    translation_domain=DOMAIN,
                    translation_key="tracker_no_coordinates",
                    translation_placeholders={"tracker": tracker},
                )
            return await self._client.async_get_alerts(point=point)
        return await self._client.async_get_alerts(point=data[CONF_GPS_LOC])

    def _report_unknown_types(self, alerts: list[dict[str, Any]]) -> None:
        """Warn once about each alert type that no sensor covers."""
        unknown = {alert["Event"] for alert in alerts} - KNOWN_ALERT_TYPES
        for event_type in sorted(unknown - self._reported_types):
            _LOGGER.warning(
                "NWS alert type %r is not mapped to any sensor group", event_type
            )
        self._reported_types |= unknown
