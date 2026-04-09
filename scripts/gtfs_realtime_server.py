#!/usr/bin/env python3
"""GTFS Realtime server for Nuup Bussii.

Polls the Ridango real-time API and serves GTFS-RT VehiclePositions
protobuf over HTTP.

Endpoints:
  GET /vehicle-positions    — GTFS-RT VehiclePositions (protobuf)
  GET /vehicle-positions.json — JSON debug view
  GET /trip-updates         — GTFS-RT TripUpdates (protobuf)
  GET /status               — Server status

Usage: python3 scripts/gtfs_realtime_server.py [--port 8080]
"""

import json
import os
import re
import sys
import threading
import time
import urllib.request
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler

from google.transit import gtfs_realtime_pb2

RIDANGO_URL = "https://pilet.ee/viipe/ajax/gotlandpublicrealtime?org_id=968"
POLL_INTERVAL = 15  # seconds
PORT = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[1] == '--port' else 8080

# Load GTFS timetable data for trip matching
DATA_DIR = os.path.join(os.path.dirname(__file__), '..', 'data', 'timetables')


def load_trip_index():
    """Build an index of trips by (route, departure_time, service_type).

    Keyed as (route, dep_time, service) so weekday/weekend are separate.
    """
    import glob
    index = {}
    for f in sorted(glob.glob(os.path.join(DATA_DIR, '*.json'))):
        with open(f) as fh:
            tt = json.load(fh)
        route = tt['route']
        service = tt['service']
        stops = tt['stops']

        for trip_idx, trip in enumerate(tt['trips']):
            trip_id = f"R{route}_{service}_{trip_idx + 1:03d}"
            # Get first stop time as departure time
            if isinstance(trip, dict):
                for s in stops:
                    if s in trip and trip[s] is not None:
                        dep_time = trip[s]
                        break
                else:
                    continue
            elif isinstance(trip, list):
                for i, s in enumerate(stops):
                    if i < len(trip) and trip[i] is not None:
                        dep_time = trip[i]
                        break
                else:
                    continue

            key = (route, dep_time, service)
            index[key] = {
                'trip_id': trip_id,
                'route_id': route,
                'service': service,
            }
    return index


class RealtimeData:
    """Thread-safe container for the latest Ridango data."""

    def __init__(self):
        self.raw_data = {}
        self.last_update = None
        self.lock = threading.Lock()
        self.trip_index = load_trip_index()
        print(f"Loaded {len(self.trip_index)} trips for matching")

    def update(self, data):
        with self.lock:
            self.raw_data = data
            self.last_update = datetime.now()

    def get_vehicles(self):
        with self.lock:
            return dict(self.raw_data), self.last_update

    def match_trip(self, route, departure_time):
        """Try to match a Ridango bus to a GTFS trip.

        Uses current day of week to pick weekday vs weekend service.
        Mon-Sat = weekday, Sun = weekend.
        """
        dow = datetime.now().weekday()  # 0=Mon, 6=Sun
        service = 'weekend' if dow == 6 else 'weekday'

        # Try preferred service first, then fallback
        match = self.trip_index.get((route, departure_time, service))
        if match:
            return match
        # Fallback to other service
        other = 'weekday' if service == 'weekend' else 'weekend'
        return self.trip_index.get((route, departure_time, other))

    def build_vehicle_positions(self):
        """Build GTFS-RT VehiclePositions feed."""
        feed = gtfs_realtime_pb2.FeedMessage()
        header = feed.header
        header.gtfs_realtime_version = "2.0"
        header.incrementality = gtfs_realtime_pb2.FeedHeader.FULL_DATASET
        header.timestamp = int(time.time())

        vehicles, last_update = self.get_vehicles()
        for bus_id, bus in vehicles.items():
            entity = feed.entity.add()
            entity.id = f"vehicle_{bus_id}"

            vp = entity.vehicle
            vp.vehicle.id = str(bus.get('device_id', bus_id))
            vp.vehicle.label = bus.get('location_id', '')

            # Position
            vp.position.latitude = float(bus['current_gps_latitude'])
            vp.position.longitude = float(bus['current_gps_longitude'])
            vp.position.speed = float(bus.get('current_bus_speed', 0)) / 3.6  # km/h to m/s

            # Try to match trip
            route = bus.get('route_short_name', '')
            dep_time = bus.get('trip_departure_time', '')
            trip_match = self.match_trip(route, dep_time)

            if trip_match:
                vp.trip.trip_id = trip_match['trip_id']
                vp.trip.route_id = trip_match['route_id']
            else:
                vp.trip.route_id = route

            # Current stop
            stop_name = bus.get('stop_name', '')
            if stop_name:
                if bus.get('at_stop') == 'true':
                    vp.current_status = gtfs_realtime_pb2.VehiclePosition.STOPPED_AT
                else:
                    vp.current_status = gtfs_realtime_pb2.VehiclePosition.IN_TRANSIT_TO

            # Timestamp from API
            updated = bus.get('updated_at', '')
            if updated:
                try:
                    from datetime import timezone
                    dt = datetime.fromisoformat(updated)
                    vp.timestamp = int(dt.timestamp())
                except Exception:
                    vp.timestamp = int(time.time())

        return feed

    def build_trip_updates(self):
        """Build GTFS-RT TripUpdates feed with arrival predictions."""
        feed = gtfs_realtime_pb2.FeedMessage()
        header = feed.header
        header.gtfs_realtime_version = "2.0"
        header.incrementality = gtfs_realtime_pb2.FeedHeader.FULL_DATASET
        header.timestamp = int(time.time())

        vehicles, _ = self.get_vehicles()
        for bus_id, bus in vehicles.items():
            route = bus.get('route_short_name', '')
            dep_time = bus.get('trip_departure_time', '')
            trip_match = self.match_trip(route, dep_time)

            if not trip_match:
                continue

            entity = feed.entity.add()
            entity.id = f"trip_{bus_id}"

            tu = entity.trip_update
            tu.trip.trip_id = trip_match['trip_id']
            tu.trip.route_id = trip_match['route_id']
            tu.vehicle.id = str(bus.get('device_id', bus_id))

            # Add stop time update for the current/next stop
            stop_dep = bus.get('stop_departure_time', '')
            stop_name = bus.get('stop_name', '')
            next_stop = bus.get('next_stop_name', '')

            if stop_dep and stop_name:
                stu = tu.stop_time_update.add()
                stu.stop_id = stop_name
                # Parse departure time to timestamp
                try:
                    today = datetime.now().strftime('%Y-%m-%d')
                    dt = datetime.fromisoformat(f"{today}T{stop_dep}")
                    stu.departure.time = int(dt.timestamp())
                except Exception:
                    pass

        return feed

    def to_json(self):
        """JSON debug view."""
        vehicles, last_update = self.get_vehicles()
        result = []
        for bus_id, bus in vehicles.items():
            route = bus.get('route_short_name', '')
            dep_time = bus.get('trip_departure_time', '')
            trip_match = self.match_trip(route, dep_time)

            result.append({
                'bus_id': bus_id,
                'device_id': bus.get('device_id'),
                'vehicle_label': bus.get('location_id', ''),
                'route': route,
                'lat': bus.get('current_gps_latitude'),
                'lon': bus.get('current_gps_longitude'),
                'speed_kmh': bus.get('current_bus_speed'),
                'at_stop': bus.get('at_stop'),
                'stop_name': bus.get('stop_name', ''),
                'next_stop': bus.get('next_stop_name', ''),
                'trip_departure': dep_time,
                'gtfs_trip_id': trip_match['trip_id'] if trip_match else None,
                'updated_at': bus.get('updated_at', ''),
            })

        return {
            'timestamp': datetime.now().isoformat(),
            'last_ridango_update': last_update.isoformat() if last_update else None,
            'vehicles': result,
        }


# Global data store
rt_data = RealtimeData()


class RequestHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/vehicle-positions':
            feed = rt_data.build_vehicle_positions()
            self.send_response(200)
            self.send_header('Content-Type', 'application/x-protobuf')
            self.end_headers()
            self.wfile.write(feed.SerializeToString())

        elif self.path == '/vehicle-positions.json':
            data = rt_data.to_json()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(data, indent=2).encode())

        elif self.path == '/trip-updates':
            feed = rt_data.build_trip_updates()
            self.send_response(200)
            self.send_header('Content-Type', 'application/x-protobuf')
            self.end_headers()
            self.wfile.write(feed.SerializeToString())

        elif self.path == '/status':
            vehicles, last_update = rt_data.get_vehicles()
            status = {
                'status': 'ok',
                'vehicles': len(vehicles),
                'last_update': last_update.isoformat() if last_update else None,
                'trip_index_size': len(rt_data.trip_index),
            }
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(status, indent=2).encode())

        else:
            self.send_response(404)
            self.send_header('Content-Type', 'text/plain')
            self.end_headers()
            self.wfile.write(b"Endpoints: /vehicle-positions, /vehicle-positions.json, /trip-updates, /status\n")

    def log_message(self, format, *args):
        # Quiet logging
        pass


def poll_loop():
    """Background thread that polls the Ridango API."""
    while True:
        try:
            req = urllib.request.Request(RIDANGO_URL, headers={'User-Agent': 'NuupBussiiGTFS/1.0'})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read())
            rt_data.update(data)
        except Exception as e:
            print(f"Poll error: {e}")
        time.sleep(POLL_INTERVAL)


def main():
    # Start polling thread
    poller = threading.Thread(target=poll_loop, daemon=True)
    poller.start()

    # Wait for first data
    print("Waiting for first API poll...")
    for _ in range(30):
        vehicles, _ = rt_data.get_vehicles()
        if vehicles:
            break
        time.sleep(1)

    vehicles, _ = rt_data.get_vehicles()
    print(f"Got {len(vehicles)} vehicles")

    # Start HTTP server
    server = HTTPServer(('0.0.0.0', PORT), RequestHandler)
    print(f"\nGTFS Realtime server running on http://localhost:{PORT}")
    print(f"  GET /vehicle-positions      — GTFS-RT protobuf")
    print(f"  GET /vehicle-positions.json  — JSON debug view")
    print(f"  GET /trip-updates           — GTFS-RT TripUpdates")
    print(f"  GET /status                 — Server status")
    print(f"\nPolling Ridango every {POLL_INTERVAL}s. Ctrl+C to stop.")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.shutdown()


if __name__ == '__main__':
    main()
