"""Tests for the NWS API client."""

import pytest
from aiohttp import ClientError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.nws_individual_alerts.api import (
    NWSClient,
    NWSError,
    NWSInvalidLocationError,
)
from tests.conftest import POINT_URL, ZONE_URL

ZONES = "AZZ540,AZC013"


@pytest.fixture
async def client(hass, aioclient_mock):
    """Return an API client."""
    return NWSClient(async_get_clientsession(hass), "test-agent", 10)


async def test_alerts_by_zone(client, mock_api):
    """Alerts can be fetched by zone, with the expected headers."""
    assert len(await client.async_get_alerts(zone_id=ZONES)) == 2
    method, url, _, headers = mock_api.mock_calls[0]
    assert (method, str(url)) == ("GET", ZONE_URL)
    assert headers["User-Agent"] == "test-agent"


async def test_alerts_by_point(client, mock_api):
    """Alerts can be fetched by point."""
    assert len(await client.async_get_alerts(point="33.45,-112.07")) == 2
    assert str(mock_api.mock_calls[0][1]) == POINT_URL


async def test_no_alerts(client, mock_api_empty):
    """An empty feature list means there are no alerts."""
    assert await client.async_get_alerts(zone_id=ZONES) == []


@pytest.mark.parametrize(
    ("reply", "error"),
    [
        ({"status": 400}, NWSInvalidLocationError),
        ({"status": 503}, NWSError),
        ({"exc": TimeoutError()}, NWSError),
        ({"exc": ClientError()}, NWSError),
        ({"text": "not json"}, NWSError),
        ({"text": "[]"}, NWSError),
        ({"text": "{}"}, NWSError),
        ({"text": '{"features": [{"id": "x", "properties": {}}]}'}, NWSError),
    ],
)
async def test_errors(client, aioclient_mock, reply, error):
    """Every failure is an error, never an empty list of alerts."""
    aioclient_mock.get(ZONE_URL, **reply)
    with pytest.raises(error) as exc_info:
        await client.async_get_alerts(zone_id=ZONES)
    assert exc_info.type is error
