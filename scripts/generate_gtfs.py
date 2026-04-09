#!/usr/bin/env python3
"""Generate a GTFS Static feed for Nuup Bussii (Nuuk, Greenland).

Reads extracted timetable JSONs and stops.json, produces the 6 required
GTFS files and packages them into a zip.
"""

import csv
import io
import json
import glob
import os
import zipfile

DATA_DIR = os.path.join(os.path.dirname(__file__), '..', 'data')
TIMETABLE_DIR = os.path.join(DATA_DIR, 'timetables')
STOPS_FILE = os.path.join(DATA_DIR, 'stops.json')
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), '..', 'output')
OUTPUT_ZIP = os.path.join(OUTPUT_DIR, 'nuup-bussii-gtfs.zip')

# Stops with uncertain coordinates — exclude from GTFS until confirmed
UNCERTAIN_STOPS = {
    '69. Qernertanut stop 1',
    '70b. Qernertanut stop 2',
    '70. Qernertanut stop 3',
    'Narsankaaq',
    '39. Napasuliaq',
}

# Route colors (approximate from PDF styling)
ROUTE_COLORS = {
    '1': 'FF0000',   # Red
    '2': '0000FF',   # Blue
    '3': '00AA00',   # Green
    'X2': '0000FF',  # Blue (express)
    'X3': 'FF0000',  # Red (express)
}


def load_stops():
    with open(STOPS_FILE) as f:
        return json.load(f)


def load_timetables():
    timetables = []
    for f in sorted(glob.glob(os.path.join(TIMETABLE_DIR, '*.json'))):
        with open(f) as fh:
            timetables.append(json.load(fh))
    return timetables


def make_csv(rows, fieldnames):
    """Create CSV content from list of dicts."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction='ignore')
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buf.getvalue()


def build_agency():
    return make_csv([{
        'agency_id': 'nuup_bussii',
        'agency_name': 'Nuup Bussii A/S',
        'agency_url': 'https://bus.gl',
        'agency_timezone': 'America/Nuuk',
        'agency_lang': 'kl',
    }], ['agency_id', 'agency_name', 'agency_url', 'agency_timezone', 'agency_lang'])


def build_calendar(timetables):
    """Build calendar.txt with service patterns."""
    # Group by (service, valid_from) to create service IDs
    services = {}
    for tt in timetables:
        key = (tt['service'], tt['valid_from'])
        if key not in services:
            services[key] = key

    rows = []
    for (service_type, valid_from), _ in sorted(services.items()):
        # Create a version suffix from valid_from
        version = valid_from.replace('-', '')
        service_id = f"{service_type}_{version}"

        if service_type == 'weekday':
            # Monday-Saturday
            row = {
                'service_id': service_id,
                'monday': 1, 'tuesday': 1, 'wednesday': 1,
                'thursday': 1, 'friday': 1, 'saturday': 1,
                'sunday': 0,
                'start_date': valid_from.replace('-', ''),
                'end_date': '20261231',
            }
        else:
            # Sunday (+ holidays via calendar_dates if needed)
            row = {
                'service_id': service_id,
                'monday': 0, 'tuesday': 0, 'wednesday': 0,
                'thursday': 0, 'friday': 0, 'saturday': 0,
                'sunday': 1,
                'start_date': valid_from.replace('-', ''),
                'end_date': '20261231',
            }
        rows.append(row)

    fields = ['service_id', 'monday', 'tuesday', 'wednesday', 'thursday',
              'friday', 'saturday', 'sunday', 'start_date', 'end_date']
    return make_csv(rows, fields)


def build_routes(timetables):
    """Build routes.txt."""
    seen = set()
    rows = []
    for tt in timetables:
        route_id = tt['route']
        if route_id in seen:
            continue
        seen.add(route_id)

        # Determine long name from first and last stop
        import re
        def strip_prefix(s):
            return re.sub(r'^[A-Z]?\d*[a-z]?\.\s*', '', s).strip()
        stops = tt['stops']
        first_stop_name = strip_prefix(stops[0])
        last_stop_name = strip_prefix(stops[-1])

        rows.append({
            'route_id': route_id,
            'agency_id': 'nuup_bussii',
            'route_short_name': route_id,
            'route_long_name': f"{first_stop_name} - {last_stop_name}",
            'route_type': 3,  # Bus
            'route_color': ROUTE_COLORS.get(route_id, '000000'),
            'route_text_color': 'FFFFFF',
        })

    fields = ['route_id', 'agency_id', 'route_short_name', 'route_long_name',
              'route_type', 'route_color', 'route_text_color']
    return make_csv(rows, fields)


def build_stops_txt(all_stop_names, stops_data):
    """Build stops.txt from stops.json."""
    seen_ids = set()
    rows = []

    for raw_name in sorted(all_stop_names):
        if raw_name in UNCERTAIN_STOPS:
            continue
        if raw_name not in stops_data:
            print(f"  WARNING: No coordinates for stop '{raw_name}'")
            continue

        stop = stops_data[raw_name]
        # Use the timetable raw name as stop_id to ensure uniqueness
        stop_id = raw_name  # Unique key from timetable
        if stop_id in seen_ids:
            continue
        seen_ids.add(stop_id)

        rows.append({
            'stop_id': stop_id,
            'stop_name': stop['stop_name'],
            'stop_lat': stop['lat'],
            'stop_lon': stop['lon'],
        })

    return make_csv(rows, ['stop_id', 'stop_name', 'stop_lat', 'stop_lon'])


def build_trips_and_stop_times(timetables):
    """Build trips.txt and stop_times.txt."""
    trip_rows = []
    stop_time_rows = []
    trip_counter = 0

    for tt in timetables:
        route_id = tt['route']
        service_type = tt['service']
        valid_from = tt['valid_from']
        service_id = f"{service_type}_{valid_from.replace('-', '')}"
        stops = tt['stops']

        for trip_idx, trip in enumerate(tt['trips']):
            trip_counter += 1
            trip_id = f"R{route_id}_{service_type}_{trip_idx + 1:03d}"

            # Determine headsign from last stop with a time
            headsign = stops[-1]
            if isinstance(trip, dict):
                # Find last stop that has a time
                for s in reversed(stops):
                    if s in trip and trip[s] is not None:
                        headsign = s
                        break
            elif isinstance(trip, list):
                for i in range(len(stops) - 1, -1, -1):
                    if i < len(trip) and trip[i] is not None:
                        headsign = stops[i]
                        break

            # Clean headsign (remove number prefix)
            if '. ' in headsign:
                headsign = headsign.split('. ', 1)[1]

            trip_rows.append({
                'route_id': route_id,
                'service_id': service_id,
                'trip_id': trip_id,
                'trip_headsign': headsign,
                'direction_id': 0,  # One-way loop
            })

            # Stop times
            seq = 0
            if isinstance(trip, dict):
                for stop_name in stops:
                    if stop_name in UNCERTAIN_STOPS:
                        continue
                    time_val = trip.get(stop_name)
                    if time_val is None:
                        continue
                    seq += 1
                    stop_time_rows.append({
                        'trip_id': trip_id,
                        'arrival_time': time_val,
                        'departure_time': time_val,
                        'stop_id': stop_name,
                        'stop_sequence': seq,
                    })
            elif isinstance(trip, list):
                for i, stop_name in enumerate(stops):
                    if stop_name in UNCERTAIN_STOPS:
                        continue
                    if i >= len(trip) or trip[i] is None:
                        continue
                    seq += 1
                    stop_time_rows.append({
                        'trip_id': trip_id,
                        'arrival_time': trip[i],
                        'departure_time': trip[i],
                        'stop_id': stop_name,
                        'stop_sequence': seq,
                    })

    trip_fields = ['route_id', 'service_id', 'trip_id', 'trip_headsign', 'direction_id']
    stop_time_fields = ['trip_id', 'arrival_time', 'departure_time', 'stop_id', 'stop_sequence']

    return (make_csv(trip_rows, trip_fields),
            make_csv(stop_time_rows, stop_time_fields),
            len(trip_rows),
            len(stop_time_rows))


def main():
    print("Loading data...")
    stops_data = load_stops()
    timetables = load_timetables()

    # Collect all unique stop names
    all_stop_names = set()
    for tt in timetables:
        all_stop_names.update(tt['stops'])

    print(f"  {len(timetables)} timetables, {len(all_stop_names)} unique stops")

    print("\nGenerating GTFS files...")

    agency_txt = build_agency()
    print("  agency.txt")

    calendar_txt = build_calendar(timetables)
    print("  calendar.txt")

    routes_txt = build_routes(timetables)
    print("  routes.txt")

    stops_txt = build_stops_txt(all_stop_names, stops_data)
    print("  stops.txt")

    trips_txt, stop_times_txt, n_trips, n_stop_times = build_trips_and_stop_times(timetables)
    print(f"  trips.txt ({n_trips} trips)")
    print(f"  stop_times.txt ({n_stop_times} stop times)")

    # Package into zip
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with zipfile.ZipFile(OUTPUT_ZIP, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('agency.txt', agency_txt)
        zf.writestr('calendar.txt', calendar_txt)
        zf.writestr('routes.txt', routes_txt)
        zf.writestr('stops.txt', stops_txt)
        zf.writestr('trips.txt', trips_txt)
        zf.writestr('stop_times.txt', stop_times_txt)

    size_kb = os.path.getsize(OUTPUT_ZIP) / 1024
    print(f"\nGTFS feed: {OUTPUT_ZIP} ({size_kb:.1f} KB)")
    print(f"  {n_trips} trips, {n_stop_times} stop times, {len(all_stop_names)} stops")


if __name__ == '__main__':
    main()
