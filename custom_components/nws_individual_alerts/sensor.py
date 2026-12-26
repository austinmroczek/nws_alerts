"""Sensors for NWS Individual Alerts."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import CONF_NAME, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from .alert_types import ALERT_GROUPS, LEVELS, event_level
from .const import ATTRIBUTION, DOMAIN
from .coordinator import AlertsDataUpdateCoordinator, NWSAlertsData, NWSConfigEntry

# The coordinator does all polling
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class NWSSensorEntityDescription(SensorEntityDescription):
    """Describes a summary sensor."""

    value_fn: Callable[[NWSAlertsData], int | datetime]
    attributes_fn: Callable[[NWSAlertsData], dict[str, Any]] | None = None


SENSOR_TYPES: tuple[NWSSensorEntityDescription, ...] = (
    NWSSensorEntityDescription(
        key="alert_count",
        translation_key="alert_count",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: len(data.alerts),
        attributes_fn=lambda data: {"Alerts": data.alerts},
    ),
    NWSSensorEntityDescription(
        key="last_updated",
        translation_key="last_updated",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.last_updated,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NWSConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensor platform."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            *(NWSAlertSensor(coordinator, description) for description in SENSOR_TYPES),
            *(
                NWSAlertGroupSensor(coordinator, name, alert_types)
                for name, alert_types in ALERT_GROUPS.items()
            ),
        ]
    )


class NWSEntity(CoordinatorEntity[AlertsDataUpdateCoordinator], SensorEntity):
    """Base class for all sensors of a config entry."""

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION
    # The full alert texts are far too large to store with every state change
    _unrecorded_attributes = frozenset({"Alerts", "alerts"})

    def __init__(self, coordinator: AlertsDataUpdateCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_device_info = DeviceInfo(
            entry_type=DeviceEntryType.SERVICE,
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer="NWS",
            name=entry.title,
        )


class NWSAlertSensor(NWSEntity):
    """Sensor that summarizes all active alerts."""

    entity_description: NWSSensorEntityDescription

    def __init__(
        self,
        coordinator: AlertsDataUpdateCoordinator,
        description: NWSSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        # The configured name is part of the ID for backwards compatibility
        entry = coordinator.config_entry
        self._attr_unique_id = (
            f"{slugify(f'{entry.data[CONF_NAME]} {description.key}')}_{entry.entry_id}"
        )

    @property
    def native_value(self) -> int | datetime:
        """Return the state of the sensor."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the state attributes."""
        if self.entity_description.attributes_fn is None:
            return None
        return self.entity_description.attributes_fn(self.coordinator.data)


class NWSAlertGroupSensor(NWSEntity):
    """Sensor that reports the highest active severity level for one alert topic."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = LEVELS

    def __init__(
        self,
        coordinator: AlertsDataUpdateCoordinator,
        name: str,
        alert_types: frozenset[str],
    ) -> None:
        """Initialize the group sensor."""
        super().__init__(coordinator)
        self._alert_types = alert_types
        self._attr_translation_key = slugify(name)
        self._attr_unique_id = f"{slugify(name)}_{coordinator.config_entry.entry_id}"

    @property
    def _active(self) -> list[dict[str, Any]]:
        """Return the active alerts that belong to this group."""
        return [
            alert
            for alert in self.coordinator.data.alerts
            if alert["Event"] in self._alert_types
        ]

    @property
    def native_value(self) -> str:
        """Return the highest active severity level."""
        return max(
            (event_level(alert["Event"]) for alert in self._active),
            key=LEVELS.index,
            default="none",
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the active alerts. Always present for template consistency."""
        active = self._active
        return {
            "active_alerts": [alert["Event"] for alert in active],
            "alerts": active,
        }
