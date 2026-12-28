"""Client for the National Weather Service alerts API.

API documentation: https://www.weather.gov/documentation/services-web-api
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import uuid
from http import HTTPStatus
from typing import Any

from aiohttp import ClientError, ClientSession

from .const import API_ENDPOINT

_LOGGER = logging.getLogger(__name__)


class NWSError(Exception):
    """The NWS API could not be reached or returned something unusable."""


class NWSInvalidLocationError(NWSError):
    """The NWS API rejected the requested zone or point."""


class NWSServerError(NWSError):
    """The NWS API had a problem on its end (HTTP 5xx)."""

    def __init__(self, status: int) -> None:
        """Initialize."""
        super().__init__(f"The NWS API returned HTTP {status}")
        self.status = status


# Gateway errors are usually momentary, so they are retried before giving up.
RETRY_STATUSES = frozenset(
    {
        HTTPStatus.BAD_GATEWAY,
        HTTPStatus.SERVICE_UNAVAILABLE,
        HTTPStatus.GATEWAY_TIMEOUT,
    }
)
RETRY_ATTEMPTS = 2
RETRY_DELAY = 2  # seconds


class NWSClient:
    """Minimal client for the NWS API."""

    def __init__(self, session: ClientSession, user_agent: str, timeout: int) -> None:
        """Initialize."""
        self._session = session
        self._headers = {"User-Agent": user_agent, "Accept": "application/geo+json"}
        self._timeout = timeout

    async def async_get_alerts(
        self, *, zone_id: str | None = None, point: str | None = None
    ) -> list[dict[str, Any]]:
        """Return the active alerts for a comma-separated zone list or a "lat,lon" point."""
        query = f"zone={zone_id}" if zone_id else f"point={point}"
        features = await self._async_get_features(f"/alerts/active?{query}")
        try:
            return [_parse_alert(feature) for feature in features]
        except (AttributeError, IndexError, KeyError, TypeError) as err:
            raise NWSError(f"Unexpected alert format: {err!r}") from err

    async def async_get_zones(self, point: str) -> list[str]:
        """Return the IDs of the zones that contain a "lat,lon" point."""
        features = await self._async_get_features(f"/zones?point={point}")
        try:
            return [feature["properties"]["id"] for feature in features]
        except (KeyError, TypeError) as err:
            raise NWSError(f"Unexpected zone format: {err!r}") from err

    async def _async_get_features(self, path: str) -> list[dict[str, Any]]:
        """Return the features of a GeoJSON endpoint, retrying gateway errors."""
        url = f"{API_ENDPOINT}{path}"
        for _ in range(RETRY_ATTEMPTS):
            try:
                return await self._async_get_features_once(url)
            except NWSServerError as err:
                if err.status not in RETRY_STATUSES:
                    raise
                _LOGGER.debug(
                    "NWS API returned HTTP %s, retrying in %s seconds",
                    err.status,
                    RETRY_DELAY,
                )
                await asyncio.sleep(RETRY_DELAY)
        return await self._async_get_features_once(url)

    async def _async_get_features_once(self, url: str) -> list[dict[str, Any]]:
        """Fetch a GeoJSON endpoint once and return its features."""
        _LOGGER.debug("Fetching %s", url)
        try:
            async with (
                asyncio.timeout(self._timeout),
                self._session.get(url, headers=self._headers) as response,
            ):
                if response.status == HTTPStatus.BAD_REQUEST:
                    raise NWSInvalidLocationError("The NWS API rejected the location")
                if response.status >= HTTPStatus.INTERNAL_SERVER_ERROR:
                    raise NWSServerError(response.status)
                if response.status != HTTPStatus.OK:
                    raise NWSError(f"The NWS API returned HTTP {response.status}")
                data = await response.json()
        except TimeoutError as err:
            raise NWSError("Timed out waiting for the NWS API") from err
        except (ClientError, ValueError) as err:
            raise NWSError(f"Error communicating with the NWS API: {err!r}") from err

        # A reply without features is a broken reply, not "no alerts".
        if not isinstance(data, dict) or not isinstance(data.get("features"), list):
            raise NWSError("The NWS API reply has no feature list")
        return data["features"]


def _parse_alert(feature: dict[str, Any]) -> dict[str, Any]:
    """Convert a GeoJSON alert into the format exposed as entity attributes."""
    properties = feature["properties"]
    event = properties["event"]
    headlines = (properties.get("parameters") or {}).get("NWSheadline")
    return {
        "Event": event,
        "ID": generate_id(feature["id"]),
        "URL": feature["id"],
        "Headline": headlines[0] if headlines else event,
        "Type": properties["messageType"],
        "Status": properties["status"],
        "Severity": properties["severity"],
        "Certainty": properties["certainty"],
        "Sent": properties["sent"],
        "Onset": properties["onset"],
        "Expires": properties["expires"],
        "Ends": properties["ends"],
        "AreasAffected": properties["areaDesc"],
        "Description": properties["description"],
        "Instruction": properties["instruction"],
    }


def generate_id(value: str) -> str:
    """Generate a stable UUID from an NWS alert ID."""
    digest = hashlib.md5(value.encode(), usedforsecurity=False).hexdigest()
    return str(uuid.UUID(hex=digest))
