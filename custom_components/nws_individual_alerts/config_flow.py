"""Config flow for NWS Individual Alerts."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.device_tracker import DOMAIN as DEVICE_TRACKER_DOMAIN
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_NAME, UnitOfTime
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
)

from .api import NWSClient, NWSError, NWSInvalidLocationError
from .const import (
    API_ENDPOINT,
    CONF_GPS_LOC,
    CONF_INTERVAL,
    CONF_TIMEOUT,
    CONF_TRACKER,
    CONF_ZONE_ID,
    DEFAULT_INTERVAL,
    DEFAULT_NAME,
    DEFAULT_TIMEOUT,
    DOMAIN,
    MAX_INTERVAL,
    MAX_TIMEOUT,
    MIN_INTERVAL,
    MIN_TIMEOUT,
    USER_AGENT,
)
from .coordinator import NWSConfigEntry, tracker_point

# Keep the form responsive even when the API is not
VALIDATION_TIMEOUT = 20

ZONES_URL = f"{API_ENDPOINT}/zones?point=LAT,LON"


def _number(minimum: int, maximum: int, unit: str) -> vol.All:
    """Return a validator for a whole number in a range."""
    return vol.All(
        NumberSelector(
            NumberSelectorConfig(
                min=minimum,
                max=maximum,
                step=1,
                unit_of_measurement=unit,
                mode=NumberSelectorMode.BOX,
            )
        ),
        vol.Coerce(int),
    )


OPTIONS_SCHEMA = {
    vol.Required(CONF_INTERVAL, default=DEFAULT_INTERVAL): _number(
        MIN_INTERVAL, MAX_INTERVAL, UnitOfTime.MINUTES
    ),
    vol.Required(CONF_TIMEOUT, default=DEFAULT_TIMEOUT): _number(
        MIN_TIMEOUT, MAX_TIMEOUT, UnitOfTime.SECONDS
    ),
}


class NWSAlertsFlowHandler(ConfigFlow, domain=DOMAIN):
    """Config flow for NWS Individual Alerts."""

    VERSION = 3

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user choose a lookup method."""
        return self.async_show_menu(step_id="user", menu_options=["gps", "zone"])

    async def async_step_gps(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user choose a GPS method."""
        return self.async_show_menu(
            step_id="gps", menu_options=["gps_loc", "gps_tracker"]
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user change the location of an existing entry."""
        return self.async_show_menu(
            step_id="reconfigure", menu_options=["gps_loc", "gps_tracker", "zone"]
        )

    async def async_step_gps_loc(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a fixed GPS location."""
        home = f"{self.hass.config.latitude},{self.hass.config.longitude}"
        return await self._async_step_location(
            "gps_loc", CONF_GPS_LOC, TextSelector(), user_input, home
        )

    async def async_step_gps_tracker(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a device tracker."""
        selector = EntitySelector(EntitySelectorConfig(domain=DEVICE_TRACKER_DOMAIN))
        return await self._async_step_location(
            "gps_tracker", CONF_TRACKER, selector, user_input
        )

    async def async_step_zone(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle a list of zones."""
        suggested = None
        if user_input is None:
            suggested = await self._async_home_zones()
        return await self._async_step_location(
            "zone", CONF_ZONE_ID, TextSelector(), user_input, suggested
        )

    async def _async_step_location(
        self,
        step_id: str,
        key: str,
        selector: TextSelector | EntitySelector,
        user_input: dict[str, Any] | None,
        suggested: str | None = None,
    ) -> ConfigFlowResult:
        """Show, validate and save the form of one lookup method."""
        reconfiguring = self.source == SOURCE_RECONFIGURE
        errors: dict[str, str] = {}

        if user_input is not None:
            location = user_input[key]
            if key != CONF_TRACKER:
                location = "".join(location.split())
            if key == CONF_ZONE_ID:
                location = location.upper()

            self._async_abort_entries_match({key: location})
            if error := await self._async_validate(key, location):
                errors[key if error != "cannot_connect" else "base"] = error
            elif reconfiguring:
                entry = self._get_reconfigure_entry()
                # The name is part of the unique IDs, so it must not change
                return self.async_update_reload_and_abort(
                    entry,
                    data={
                        CONF_NAME: entry.data.get(CONF_NAME, entry.title),
                        key: location,
                    },
                )
            else:
                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data={CONF_NAME: user_input[CONF_NAME], key: location},
                    options={
                        CONF_INTERVAL: user_input[CONF_INTERVAL],
                        CONF_TIMEOUT: user_input[CONF_TIMEOUT],
                    },
                )

        schema: dict[vol.Marker, Any] = {vol.Required(key): selector}
        if not reconfiguring:
            schema = {
                vol.Required(CONF_NAME, default=DEFAULT_NAME): TextSelector(),
                **schema,
                **OPTIONS_SCHEMA,
            }
        elif current := self._get_reconfigure_entry().data.get(key):
            suggested = current

        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(schema), user_input or {key: suggested}
            ),
            errors=errors,
            description_placeholders={"zones_url": ZONES_URL},
        )

    async def _async_validate(self, key: str, location: str) -> str | None:
        """Return an error key if alerts cannot be fetched for a location."""
        if key == CONF_ZONE_ID:
            query = {"zone_id": location}
        elif key == CONF_TRACKER:
            if (point := tracker_point(self.hass, location)) is None:
                return "no_coordinates"
            query = {"point": point}
        else:
            query = {"point": location}

        if not location:
            return "invalid_location"
        try:
            await self._client.async_get_alerts(**query)
        except NWSInvalidLocationError:
            return "invalid_location"
        except NWSError:
            return "cannot_connect"
        return None

    async def _async_home_zones(self) -> str | None:
        """Return the zones that contain the Home Assistant location."""
        config = self.hass.config
        try:
            zones = await self._client.async_get_zones(
                f"{config.latitude},{config.longitude}"
            )
        except NWSError:
            return None
        return ",".join(zones)

    @property
    def _client(self) -> NWSClient:
        """Return an API client."""
        return NWSClient(
            async_get_clientsession(self.hass), USER_AGENT, VALIDATION_TIMEOUT
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: NWSConfigEntry) -> NWSAlertsOptionsFlow:
        """Return the options flow."""
        return NWSAlertsOptionsFlow()


class NWSAlertsOptionsFlow(OptionsFlowWithReload):
    """Options flow for NWS Individual Alerts."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the polling options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(OPTIONS_SCHEMA), self.config_entry.options
            ),
        )
