#!/usr/bin/env python3
"""Poll Ridango API to collect GPS coordinates for ALL stops.

Records bus positions when at_stop=true. After collecting enough samples,
compares against OSM-based stops.json to flag discrepancies.

Usage: python3 scripts/poll_all_stops.py [--duration MINUTES]
"""

import json
import os
import re
import sys
import time
import urllib.request
from collections import defaultdict
from datetime import datetime

API_URL = "https://pilet.ee/viipe/ajax/gotlandpublicrealtime?org_id=968"
DATA_DIR = os.path.join(os.path.dirname(__file__), '..', 'data')
SAMPLES_FILE = os.path.join(DATA_DIR, 'stop_samples.json')
STOPS_FILE = os.path.join(DATA_DIR, 'stops.json')
POLL_INTERVAL = 10  # seconds

# How long to poll (minutes), default 10
DURATION = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[1] == '--duration' else 10


def poll():
    try:
        req = urllib.request.Request(API_URL, headers={'User-Agent': 'NuupBussiiGTFS/1.0'})
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read())
    except Exception as e:
        print(f"  API error: {e}")
        return None


def haversine(lat1, lon1, lat2, lon2):
    """Distance in meters between two points."""
    import math
    R = 6371000
    p = math.pi / 180
    a = 0.5 - math.cos((lat2-lat1)*p)/2 + math.cos(lat1*p)*math.cos(lat2*p)*(1-math.cos((lon2-lon1)*p))/2
    return 2 * R * math.asin(math.sqrt(a))


def compare_with_osm(samples):
    """Compare collected samples against stops.json."""
    if not os.path.exists(STOPS_FILE):
        print("No stops.json to compare against.")
        return

    with open(STOPS_FILE) as f:
        osm_stops = json.load(f)

    print("\n" + "="*80)
    print("COMPARISON: Real-time API positions vs OSM coordinates")
    print("="*80)

    # Build lookup by normalized stop name
    def norm(s):
        return re.sub(r'^\d+[a-z]?\s*[:.]?\s*', '', s.strip()).strip()

    osm_by_name = {}
    for key, data in osm_stops.items():
        n = norm(key)
        osm_by_name[n.lower()] = (key, data)

    discrepancies = []
    confirmed = []
    not_in_osm = []

    for api_stop_name, stop_samples in sorted(samples.items()):
        n = norm(api_stop_name).lower()
        avg_lat = sum(s['lat'] for s in stop_samples) / len(stop_samples)
        avg_lon = sum(s['lon'] for s in stop_samples) / len(stop_samples)

        if n in osm_by_name:
            osm_key, osm_data = osm_by_name[n]
            dist = haversine(avg_lat, avg_lon, osm_data['lat'], osm_data['lon'])
            entry = {
                'api_name': api_stop_name,
                'osm_key': osm_key,
                'api_lat': round(avg_lat, 7),
                'api_lon': round(avg_lon, 7),
                'osm_lat': osm_data['lat'],
                'osm_lon': osm_data['lon'],
                'distance_m': round(dist, 1),
                'samples': len(stop_samples),
            }
            if dist > 100:
                discrepancies.append(entry)
            else:
                confirmed.append(entry)
        else:
            not_in_osm.append({
                'api_name': api_stop_name,
                'avg_lat': round(avg_lat, 7),
                'avg_lon': round(avg_lon, 7),
                'samples': len(stop_samples),
            })

    print(f"\nConfirmed (within 100m): {len(confirmed)} stops")
    for c in confirmed:
        print(f"  OK  {c['osm_key']:40s} {c['distance_m']:6.1f}m ({c['samples']} samples)")

    if discrepancies:
        print(f"\nDISCREPANCIES (>100m off): {len(discrepancies)} stops")
        for d in discrepancies:
            print(f"  !!  {d['osm_key']:40s} {d['distance_m']:6.1f}m off")
            print(f"      API: {d['api_lat']}, {d['api_lon']}")
            print(f"      OSM: {d['osm_lat']}, {d['osm_lon']}")
            print(f"      https://www.google.com/maps?q={d['api_lat']},{d['api_lon']}")

    if not_in_osm:
        print(f"\nNot matched to OSM: {len(not_in_osm)} stops")
        for s in not_in_osm:
            print(f"  ??  {s['api_name']:40s} {s['avg_lat']}, {s['avg_lon']} ({s['samples']} samples)")
            print(f"      https://www.google.com/maps?q={s['avg_lat']},{s['avg_lon']}")

    return discrepancies


def main():
    samples = defaultdict(list)

    # Load existing samples
    if os.path.exists(SAMPLES_FILE):
        with open(SAMPLES_FILE) as f:
            existing = json.load(f)
            for k, v in existing.items():
                samples[k] = v
        print(f"Loaded {sum(len(v) for v in samples.values())} existing samples for {len(samples)} stops")

    end_time = time.time() + DURATION * 60
    print(f"Polling for {DURATION} minutes... (until {datetime.fromtimestamp(end_time).strftime('%H:%M:%S')})")
    print()

    try:
        cycle = 0
        while time.time() < end_time:
            cycle += 1
            data = poll()
            if not data:
                time.sleep(POLL_INTERVAL)
                continue

            new = 0
            for bus in data.values():
                if bus.get('at_stop') != 'true':
                    continue
                raw = bus.get('stop_name', '').strip()
                if not raw:
                    continue
                lat = bus['current_gps_latitude']
                lon = bus['current_gps_longitude']
                route = bus.get('route_short_name', '?')

                samples[raw].append({
                    'lat': lat, 'lon': lon,
                    'route': route,
                    'time': datetime.now().isoformat(),
                })
                new += 1

            if new:
                with open(SAMPLES_FILE, 'w') as f:
                    json.dump(dict(samples), f, indent=2)

            total = sum(len(v) for v in samples.values())
            unique = len(samples)
            if cycle % 6 == 0:
                print(f"[{cycle}] {total} samples, {unique} unique stops")

            time.sleep(POLL_INTERVAL)

    except KeyboardInterrupt:
        print("\nStopped early.")

    total = sum(len(v) for v in samples.values())
    print(f"\nCollected {total} samples for {len(samples)} unique stops")

    with open(SAMPLES_FILE, 'w') as f:
        json.dump(dict(samples), f, indent=2)

    compare_with_osm(samples)


if __name__ == '__main__':
    main()
