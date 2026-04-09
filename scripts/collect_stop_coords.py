#!/usr/bin/env python3
"""Collect bus stop coordinates by polling the Ridango real-time API.

When a bus reports at_stop=true, we record the GPS position as an
approximation of that stop's location. Over multiple samples we average
the coordinates for better accuracy.

Run this for a few minutes (or longer) to collect data, then Ctrl+C to
stop. Results are saved to data/stops.json.
"""

import json
import os
import time
import urllib.request
import re

API_URL = "https://pilet.ee/viipe/ajax/gotlandpublicrealtime?org_id=968"
OUTPUT = os.path.join(os.path.dirname(__file__), '..', 'data', 'stops.json')
POLL_INTERVAL = 15  # seconds

# Normalize stop name from API (e.g. "46:  Qattaaq" -> ("46", "Qattaaq"))
def parse_stop_name(raw):
    m = re.match(r'^(\d+[a-z]?)\s*[:.]?\s*(.+)$', raw.strip())
    if m:
        return m.group(1), m.group(2).strip()
    # Letter prefix like "B. Nuup Qeqqa"
    m2 = re.match(r'^([A-Z])\s*[:.]?\s*(.+)$', raw.strip())
    if m2:
        return m2.group(1), m2.group(2).strip()
    return None, raw.strip()


def load_existing():
    if os.path.exists(OUTPUT):
        with open(OUTPUT) as f:
            return json.load(f)
    return {}


def save(stops):
    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    with open(OUTPUT, 'w') as f:
        json.dump(stops, f, indent=2, ensure_ascii=False)


def poll_once(stops):
    """Poll API once and update stop data."""
    try:
        req = urllib.request.Request(API_URL, headers={'User-Agent': 'NuupBussiiGTFS/1.0'})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
    except Exception as e:
        print(f"  API error: {e}")
        return 0

    new_samples = 0
    for bus in data.values():
        if bus.get('at_stop') != 'true':
            continue

        for field in ['stop_name', 'next_stop_name']:
            raw = bus.get(field, '')
            if not raw:
                continue
            # Only use stop_name when at_stop (next_stop position is unknown)
            if field == 'next_stop_name':
                continue

            stop_id, stop_name = parse_stop_name(raw)
            lat = bus['current_gps_latitude']
            lon = bus['current_gps_longitude']

            key = raw.strip()
            if key not in stops:
                stops[key] = {
                    'stop_id': stop_id,
                    'stop_name': stop_name,
                    'samples': [],
                }

            stops[key]['samples'].append({'lat': lat, 'lon': lon})
            # Compute average
            samples = stops[key]['samples']
            stops[key]['lat'] = sum(s['lat'] for s in samples) / len(samples)
            stops[key]['lon'] = sum(s['lon'] for s in samples) / len(samples)
            new_samples += 1

    return new_samples


def main():
    stops = load_existing()
    print(f"Loaded {len(stops)} existing stops")
    print(f"Polling every {POLL_INTERVAL}s... Ctrl+C to stop.\n")

    try:
        cycle = 0
        while True:
            cycle += 1
            new = poll_once(stops)
            print(f"[{cycle}] +{new} samples, {len(stops)} unique stops")
            save(stops)
            time.sleep(POLL_INTERVAL)
    except KeyboardInterrupt:
        print(f"\nDone. {len(stops)} stops saved to {OUTPUT}")
        save(stops)


if __name__ == '__main__':
    main()
