#!/usr/bin/env python3
"""Poll Ridango API to find coordinates for uncertain stops.

Watches for buses reporting at_stop=true at any of the uncertain stops
and records their GPS position. Run for a while to collect samples.

Usage: python3 scripts/poll_uncertain_stops.py
"""

import json
import os
import re
import time
import urllib.request
from collections import defaultdict
from datetime import datetime

API_URL = "https://pilet.ee/viipe/ajax/gotlandpublicrealtime?org_id=968"
OUTPUT = os.path.join(os.path.dirname(__file__), '..', 'data', 'uncertain_stop_samples.json')
POLL_INTERVAL = 10  # seconds

# Stop names we're looking for (as they appear in the API, with number prefix)
TARGET_STOPS = {
    'Qernertanut', 'Narsankaaq', 'Napasuliaq', 'Naparsillaq',
    'Isertitsiviit', 'Narsankaaq',
}


def poll():
    try:
        req = urllib.request.Request(API_URL)
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read())
    except Exception as e:
        print(f"  API error: {e}")
        return None


def matches_target(stop_name):
    """Check if a stop name matches any of our targets."""
    # Strip number prefix
    clean = re.sub(r'^\d+[a-z]?\s*[:.]?\s*', '', stop_name.strip())
    for target in TARGET_STOPS:
        if target.lower() in clean.lower():
            return True
    return False


def main():
    samples = defaultdict(list)

    # Load existing samples
    if os.path.exists(OUTPUT):
        with open(OUTPUT) as f:
            existing = json.load(f)
            for k, v in existing.items():
                samples[k] = v

    print("Polling for uncertain stops... Ctrl+C to stop.")
    print(f"Looking for: {', '.join(sorted(TARGET_STOPS))}")
    print()

    try:
        cycle = 0
        while True:
            cycle += 1
            data = poll()
            if not data:
                time.sleep(POLL_INTERVAL)
                continue

            found = 0
            for bus in data.values():
                lat = bus.get('current_gps_latitude')
                lon = bus.get('current_gps_longitude')
                at_stop = bus.get('at_stop') == 'true'
                route = bus.get('route_short_name', '?')

                for field in ['stop_name', 'next_stop_name']:
                    raw = bus.get(field, '')
                    if not raw:
                        continue
                    if matches_target(raw):
                        status = "AT STOP" if (at_stop and field == 'stop_name') else "nearby"
                        print(f"  [{datetime.now().strftime('%H:%M:%S')}] Route {route}: {raw} ({status}) -> {lat}, {lon}")
                        if at_stop and field == 'stop_name':
                            samples[raw].append({
                                'lat': lat, 'lon': lon,
                                'route': route,
                                'time': datetime.now().isoformat(),
                            })
                            found += 1

            if found:
                # Save after each find
                with open(OUTPUT, 'w') as f:
                    json.dump(dict(samples), f, indent=2)
                total = sum(len(v) for v in samples.values())
                print(f"  -> Saved {total} total samples for {len(samples)} stops")

            if cycle % 6 == 0:  # Every minute
                total = sum(len(v) for v in samples.values())
                print(f"[{cycle}] {total} samples collected for {len(samples)} stops")

            time.sleep(POLL_INTERVAL)

    except KeyboardInterrupt:
        total = sum(len(v) for v in samples.values())
        print(f"\nDone. {total} samples for {len(samples)} stops -> {OUTPUT}")
        with open(OUTPUT, 'w') as f:
            json.dump(dict(samples), f, indent=2)


if __name__ == '__main__':
    main()
