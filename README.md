# Nuup Bussii GTFS Feed

GTFS (General Transit Feed Specification) data for [Nuup Bussii](https://bus.gl), the public bus system in Nuuk, Greenland.

## Download

**Latest GTFS feed:** [`output/nuup-bussii-gtfs.zip`](output/nuup-bussii-gtfs.zip)

## Routes

| Route | Name | Service | Trips |
|-------|------|---------|-------|
| 1 | Akunnerit - Narsarsuaq | Weekday + Weekend | 108 |
| 2 | Sarfaannguit - Qatserisut | Weekday + Weekend | 91 |
| 3 | H.J.Rinksvej - 400-ralik | Weekday + Weekend | 15 |
| X2 | Sarfaannguit - Qatserisut (express) | Weekday only | 24 |
| X3 | Rede etagehuse - 400-ralik (express) | Weekday only | 2 |

**Total:** 240 trips, 77 stops, 5322 stop times

## Data Sources

- **Timetables:** Extracted manually from official PDF timetables at [bus.gl](https://bus.gl)
- **Stop coordinates:** OpenStreetMap + verified against [Ridango real-time API](https://pilet.ee/viipe/ajax/gotlandpublicrealtime?org_id=968)
- **Validity:**
  - Routes 1, 2, X2, X3: from 2025-05-05
  - Route 3: from 2026-03-21

## GTFS Realtime

A GTFS-RT server is included that polls the Ridango real-time API and serves vehicle positions:

```bash
pip install gtfs-realtime-bindings
python3 scripts/gtfs_realtime_server.py
```

Endpoints:
- `GET /vehicle-positions` — GTFS-RT VehiclePositions (protobuf)
- `GET /trip-updates` — GTFS-RT TripUpdates (protobuf)
- `GET /vehicle-positions.json` — JSON debug view
- `GET /status` — Server status

## Local Route Planner (OpenTripPlanner)

Run a local multimodal route planner with Docker:

```bash
# Download Greenland OSM data (needed once)
curl -L -o otp/greenland.osm.pbf https://download.geofabrik.de/north-america/greenland-latest.osm.pbf

# Start OpenTripPlanner
docker compose up -d

# Open http://localhost:8090 for the route planner UI
```

## Scripts

| Script | Purpose |
|--------|---------|
| `scripts/build_timetable_data.py` | Generate timetable JSONs from manually extracted data |
| `scripts/build_stops.py` | Match stop names to OSM coordinates |
| `scripts/generate_gtfs.py` | Generate GTFS zip from timetables + stops |
| `scripts/gtfs_realtime_server.py` | GTFS-RT server (live vehicle positions) |
| `scripts/poll_all_stops.py` | Verify stop coordinates against real-time API |

## License

The timetable data is from Nuup Bussii A/S. Stop coordinates are from OpenStreetMap contributors (ODbL).
