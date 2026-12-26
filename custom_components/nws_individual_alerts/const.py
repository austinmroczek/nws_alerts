"""Constants for NWS Individual Alerts."""

from datetime import timedelta

from homeassistant.const import Platform

DOMAIN = "nws_individual_alerts"
PLATFORMS = [Platform.SENSOR]
ATTRIBUTION = "Data provided by Weather.gov"

# API
API_ENDPOINT = "https://api.weather.gov"
USER_AGENT = "github.com/austinmroczek/nws_alerts"

# Config entry data
CONF_ZONE_ID = "zone_id"
CONF_GPS_LOC = "gps_loc"
CONF_TRACKER = "tracker"

# Config entry options
CONF_INTERVAL = "interval"  # minutes
CONF_TIMEOUT = "timeout"  # seconds

# Defaults and limits
DEFAULT_NAME = "NWS Individual Alerts"
DEFAULT_INTERVAL = 1
MIN_INTERVAL = 1
MAX_INTERVAL = 1440
DEFAULT_TIMEOUT = 120
MIN_TIMEOUT = 5
MAX_TIMEOUT = 300

# How long to keep showing the last known alerts while the API is unreachable
STALE_DATA_LIMIT = timedelta(minutes=10)
