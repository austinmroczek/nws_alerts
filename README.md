# NWS Individual Alerts

A Home Assistant custom integration that retrieves active weather alerts from the US National Weather Service API and exposes them as sensors for use in automation and dashboards.

- Polls the NWS API every minute (configurable)
- Creates a main sensor with the count of active alerts and full alert details as attributes
- Creates one sensor per alert category reporting the highest active severity level (`none`, `advisory`, `watch`, or `warning`)
- Supports lookup by NWS Zone ID, GPS coordinates, or a Home Assistant device tracker

<!-- ha-marketplace:exclude-start -->
## Installation

Requires Home Assistant 2026.3 or later.

### Home Assistant Marketplace (Recommended)

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=austinmroczek&repository=nws_alerts&category=integration)

Select the button above, or add the repository yourself:

1. Go to **Settings → Marketplace** and select **Add from link** in the upper-right corner. If you have not connected GitHub yet, the Marketplace asks you to do so first
2. Enter `https://github.com/austinmroczek/nws_alerts` and select **Add**
3. Open **NWS Individual Alerts** and install it

The Marketplace replaced HACS in Home Assistant 2026.11. On 2026.3 to 2026.10, add the same URL in **HACS → ⋮ → Custom repositories** with the category **Integration**, install it, and restart Home Assistant.

### Manual Installation

1. Copy the `custom_components/nws_individual_alerts/` directory into your Home Assistant `config/custom_components/` folder
2. Restart Home Assistant

Then configure the integration using the instructions in the following section.
<!-- ha-marketplace:exclude-end -->

## Configuration

Go to **Settings → Devices & Services**, click **+ Add Integration**, search for **NWS Individual Alerts**, and follow the prompts.

### Lookup methods

**GPS Coordinates (recommended)** — Uses your Home Assistant latitude/longitude to query alerts for your precise location. The NWS API finds all zones that contain that point and returns only the alerts that affect you. This is the most accurate option for most users.

**Device Tracker** — Uses the GPS coordinates reported by a Home Assistant device tracker entity. The integration queries the NWS API using wherever the device is currently located. Use this if you want alerts that follow a person or vehicle.

**Zone ID** — Enter one or more NWS zone or county codes (e.g. `OHC049` or `OHZ033,OHZ034`). Zones cover a broader geographic area than a single point, so this method may include alerts that don't affect your exact location. Useful if GPS isn't available or you intentionally want broader coverage.

To find your zone code: go to [alerts.weather.gov](https://alerts.weather.gov/), click "Land areas with zones", scroll to your state, then click "public zones" or "county zones". Your code is listed above the location name. Separate multiple zones with commas.

Each location can only be added once, and is checked with the NWS API before it is saved.

### Settings

| Setting         | Default     | Description                                            |
| --------------- | ----------- | ------------------------------------------------------ |
| Update Interval | 1 minute    | How often to poll the NWS API (1 to 1440 minutes)      |
| Update Timeout  | 120 seconds | How long to wait for a reply (5 to 300 seconds)        |

To change these later, open the integration and select **Configure**. To change the location or lookup method, select **Reconfigure** from the entry's ⋮ menu; your entities are kept. To change the name, rename the entry.

After saving, the integration creates sensors under the name you entered as the Friendly Name during setup.

## Main Sensor

The main sensor's state is the **count of currently active alerts**. It is named after the Friendly Name you entered during setup (e.g. if you named it "Home", the sensor is `sensor.home_alert_count`).

It exposes one attribute:

**`Alerts`** — a list of all active alerts, each with the following fields:


| Field           | Description                                                             |
| ----------------- | ------------------------------------------------------------------------- |
| `Event`         | NWS event type name (e.g.`Tornado Warning`)                             |
| `Headline`      | Short headline for the alert                                            |
| `ID`            | Stable UUID derived from the NWS alert ID                               |
| `URL`           | Direct URL to the alert on api.weather.gov                              |
| `Type`          | Message type (`Alert`, `Update`, or `Cancel`)                           |
| `Status`        | Alert status (`Actual`, `Test`, etc.)                                   |
| `Severity`      | NWS severity (`Extreme`, `Severe`, `Moderate`, `Minor`, `Unknown`)      |
| `Certainty`     | NWS certainty (`Observed`, `Likely`, `Possible`, `Unlikely`, `Unknown`) |
| `Sent`          | ISO timestamp when the alert was issued                                 |
| `Onset`         | ISO timestamp when the hazard is expected to begin                      |
| `Expires`       | ISO timestamp when the alert expires                                    |
| `Ends`          | ISO timestamp when the hazard is expected to end (may be null)          |
| `AreasAffected` | Free-text description of the affected areas                             |
| `Description`   | Full alert text                                                         |
| `Instruction`   | Recommended safety actions (may be null)                                |

A second sensor named `<friendly_name> Last Updated` reports the timestamp of the most recent successful API fetch.

## Alert Category Sensors

In addition to the main alert count sensor, the integration creates one **ENUM sensor per alert category**. Each sensor's state is the highest active severity level among alerts in that category:


| State      | Meaning                                                               |
| ------------ | ----------------------------------------------------------------------- |
| `none`     | No active alerts in this category                                     |
| `advisory` | An advisory, statement, outlook, or similar low-level alert is active |
| `watch`    | A watch is active — conditions are favorable for the hazard          |
| `warning`  | A warning is active — the hazard is imminent or occurring            |

Each sensor always exposes two attributes (empty lists when no alerts are active):

- `active_alerts` — list of alert event names currently active in that category
- `alerts` — full detail list (same structure as the main sensor's `Alerts` attribute)

The categories and the NWS event types they cover:


| Sensor             | Advisory                                                                                                                                                                         | Watch                                                                               | Warning                                                                                                                                                                         |
| -------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Flood**          | Coastal Flood Advisory, Coastal Flood Statement, Flash Flood Statement, Flood Advisory, Flood Statement, Hydrologic Outlook, Lakeshore Flood Advisory, Lakeshore Flood Statement | Coastal Flood Watch, Flash Flood Watch, Flood Watch, Lakeshore Flood Watch          | Coastal Flood Warning, Flash Flood Warning, Flood Warning, Lakeshore Flood Warning                                                                                              |
| **Tsunami**        | Tsunami Advisory                                                                                                                                                                 | Tsunami Watch                                                                       | Tsunami Warning                                                                                                                                                                 |
| **Tornado**        | —                                                                                                                                                                               | Tornado Watch                                                                       | Tornado Warning                                                                                                                                                                 |
| **Hurricane**      | Tropical Cyclone Local Statement                                                                                                                                                 | Hurricane Watch, Storm Surge Watch, Tropical Storm Watch, Typhoon Watch             | Hurricane Warning, Storm Surge Warning, Tropical Storm Warning, Typhoon Warning                                                                                                 |
| **Thunderstorms**  | —                                                                                                                                                                               | Severe Thunderstorm Watch, Storm Watch                                              | Severe Thunderstorm Warning, Storm Warning                                                                                                                                      |
| **Wind**           | Brisk Wind Advisory, Lake Wind Advisory, Wind Advisory                                                                                                                           | Gale Watch, High Wind Watch, Hurricane Force Wind Watch                             | Extreme Wind Warning, Gale Warning, High Wind Warning, Hurricane Force Wind Warning                                                                                             |
| **Dust**           | Blowing Dust Advisory, Dust Advisory                                                                                                                                             | —                                                                                  | Blowing Dust Warning, Dust Storm Warning                                                                                                                                        |
| **Fog**            | Dense Fog Advisory, Freezing Fog Advisory, Ice Fog Advisory                                                                                                                      | —                                                                                  | —                                                                                                                                                                              |
| **Winter Weather** | Avalanche Advisory, Freezing Spray Advisory, Winter Weather Advisory                                                                                                             | Avalanche Watch, Extreme Cold Watch, Heavy Freezing Spray Watch, Winter Storm Watch | Avalanche Warning, Blizzard Warning, Extreme Cold Warning, Heavy Freezing Spray Warning, Ice Storm Warning, Lake Effect Snow Warning, Snow Squall Warning, Winter Storm Warning |
| **Heat**           | Heat Advisory                                                                                                                                                                    | Excessive Heat Watch, Extreme Heat Watch                                            | Excessive Heat Warning, Extreme Heat Warning                                                                                                                                    |
| **Wildfire**       | Ashfall Advisory, Extreme Fire Danger                                                                                                                                            | Fire Weather Watch                                                                  | Ashfall Warning, Fire Warning, Red Flag Warning                                                                                                                                 |
| **Volcano**        | —                                                                                                                                                                               | —                                                                                  | Volcano Warning                                                                                                                                                                 |
| **Beach Hazards**  | Beach Hazards Statement, High Surf Advisory, Rip Current Statement                                                                                                               | —                                                                                  | High Surf Warning                                                                                                                                                               |
| **Marine**         | Low Water Advisory, Marine Weather Statement, Small Craft Advisory                                                                                                               | Hazardous Seas Watch                                                                | Hazardous Seas Warning, Special Marine Warning                                                                                                                                  |
| **Air Quality**    | Air Quality Alert, Air Stagnation Advisory, Dense Smoke Advisory                                                                                                                 | —                                                                                  | —                                                                                                                                                                              |
| **Cold**           | Cold Weather Advisory, Frost Advisory                                                                                                                                            | Freeze Watch                                                                        | Freeze Warning                                                                                                                                                                  |
| **Weather**        | Hazardous Weather Outlook, Severe Weather Statement, Special Weather Statement                                                                                                   | —                                                                                  | —                                                                                                                                                                              |
| **Earthquake**     | —                                                                                                                                                                               | —                                                                                  | Earthquake Warning                                                                                                                                                              |
| **Other Hazards**  | 911 Telephone Outage, Blue Alert, Child Abduction Emergency, Civil Emergency Message, Local Area Emergency                                                 | —                                                                                  | Civil Danger Warning, Evacuation Immediate, Hazardous Materials Warning, Law Enforcement Warning, Nuclear Power Plant Warning, Radiological Hazard Warning, Shelter In Place Warning                  |

The following NWS alert types are intentionally ignored and will never appear in any sensor: `Administrative Message`, `Short Term Forecast`, `Test`.

The full list of NWS alert event types is available at: [https://api.weather.gov/alerts/types](https://api.weather.gov/alerts/types)

## Automation Examples

Sensors become `unavailable` during a long NWS outage. A `to: "warning"` trigger fires again when they recover with a warning still active; add `not_from: "unavailable"` if you don't want that, but then a warning issued during the outage is not announced either.

Trigger a notification when a Tornado Warning is issued:

```yaml
automation:
  - alias: "Notify on Tornado Warning"
    triggers:
      - trigger: state
        entity_id: sensor.home_tornado
        to: "warning"
    actions:
      - action: notify.mobile_app
        data:
          title: "Tornado Warning"
          message: >
            {{ state_attr('sensor.home_tornado', 'active_alerts') | join(', ') }}
```

Trigger on any warning-level alert across all categories:

```yaml
automation:
  - alias: "Notify on any Warning"
    triggers:
      - trigger: state
        entity_id:
          - sensor.home_tornado
          - sensor.home_flood
          - sensor.home_winter_weather
          - sensor.home_thunderstorms
        to: "warning"
    actions:
      - action: notify.mobile_app
        data:
          title: "Weather Warning"
          message: "{{ trigger.to_state.name }}: {{ state_attr(trigger.entity_id, 'active_alerts') | join(', ') }}"
```

Replace `home` in the entity IDs with the slug form of your Friendly Name (lowercase, spaces replaced with underscores).

## Data Updates and Outages

The integration polls `api.weather.gov` at the configured interval. If an update fails, the last known alerts are kept for up to 10 minutes after the last successful update. After that the sensors become `unavailable`, so that `none` always means the NWS reported no alerts.

## Known Limitations

- The NWS only covers the United States, its territories and adjacent coastal waters.
- Alerts are polled, so they can arrive up to one update interval late. Do not rely on this integration as your only source of life-safety warnings.
- Full alert details (`Alerts` and `alerts` attributes) are not stored in the recorder history because of their size. States and `active_alerts` are.

## Troubleshooting

- **"does not recognize this location"** — check the zone codes, or that the coordinates are `latitude,longitude` within the US.
- **"does not report GPS coordinates"** — the device tracker is missing, or is router- or Bluetooth-based. Choose one that reports a position.
- **"This entry has no location"** — releases before 2026.12.0 could erase the configuration when an entry was renamed. Select **Reconfigure** to set the location again.
- For other problems, [open an issue](https://github.com/austinmroczek/nws_alerts/issues) and attach the diagnostics file from the entry's ⋮ menu. Your location is removed from it.

## Removal

1. Go to **Settings → Devices & Services → NWS Individual Alerts** and select **Delete** from the entry's ⋮ menu
2. Uninstall it in the Marketplace (or HACS before Home Assistant 2026.11), or delete `config/custom_components/nws_individual_alerts/`
3. Restart Home Assistant

## Upgrading to 2026.12.0

- Existing entries are converted automatically and entity IDs do not change. Back up first: you cannot go back to an earlier release without a backup.
- Sensors now become `unavailable` after 10 minutes without a successful update, instead of showing old alerts. Templates that read `trigger.from_state.attributes.Alerts` need a default, for example `trigger.from_state.attributes.get('Alerts', [])`.
- `Evacuation Immediate` is now reported as `warning` instead of `advisory`.

## Testing

If there are currently no active alerts for your location but you want to do testing you can use any manually configured location ID that has an active alert.

To find those locations go to: https://api.weather.gov/alerts/active/count you will see a list of all areas with active alerts and how many alerts are active for each area.

You can use the given code(s) in your config to get the alerts for the selected zones in the integration.

## Credit

Based on the original work by [@eracknaphobia](https://github.com/eracknaphobia/nws_custom_component) and [@finity69x2](https://github.com/finity69x2/nws_alerts).

## License

[MIT](LICENSE)
