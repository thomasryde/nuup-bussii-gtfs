#!/usr/bin/env python3
"""Extract timetable data from Nuup Bussii PDF files into JSON.

The PDF headers use angled text which pdfplumber can't read reliably,
so stop sequences are defined manually from the PDF visual inspection.
"""

import json
import os
import re
import pdfplumber

SOURCE_DIR = os.path.join(os.path.dirname(__file__), '..', 'source-pdfs')
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), '..', 'data', 'timetables')

TIME_RE = re.compile(r'^\d{2}:\d{2}:\d{2}$')

# Stop sequences from visual PDF inspection (left to right in each timetable)
# Route 1 weekday (Ataas-Tall Ulluinnarni / Hverdage)
ROUTE1_STOPS = [
    "Akurnerit", "Eqalugalinnguit", "Nalutatfik Malik", "Maligiaq",
    "Tikusaaq", "Atuarfik Hans Lynge", "Suloraq", "Unaaq Kitaaq",
    "Igimaq", "Unaaq", "Asiarpak", "Pukuffik", "Qattaaq", "Paarnat",
    "Eqalugalinnguit Tasiat", "400-ralik", "Rede etagehuse", "Tuujuk",
    "Kommuneqarfik", "Nuuk Center", "Narsarsuaq"
]

# Route 1 weekend (Akunnerup Naanerani Nalliuttuni / Weekender & Helligdage)
ROUTE1_WEEKEND_STOPS = [
    "Akurnerit", "Eqalugalinnguit", "Nalutatfik Malik", "Maligiaq",
    "Tikusaaq", "Atuarfik Hans Lynge", "Suloraq", "Unaaq Kitaaq",
    "Igimaq", "Unaaq", "Asiarpak", "Pukuffik", "Qattaaq", "Paarnat",
    "Eqalugalinnguit Tasiat", "400-ralik", "Rede etagehuse", "Tuujuk",
    "Kommuneqarfik", "Nuuk Center", "Narsarsuaq"
]

# Route 2 weekday
ROUTE2_STOPS = [
    "Sarfaannguit", "Akurnerit", "Eqalugalinnguit", "Qajaasaat",
    "Atertaq", "Ilimmarfik", "Manguaraq", "Nukalloq", "Nunggarut",
    "Narsarviaq", "Illorput", "Nigerleq", "Sangoriaq", "Nuniafik",
    "Qajaasaat", "Paarnat", "Eqalugalinnguit Tasiat", "H.J.Rinksvej",
    "Rasmusseqarq", "Kuussuaq", "Nuup Qeqqa", "Katesortatfik", "N.I.",
    "Qatserisut"
]

# Route 2 weekend
ROUTE2_WEEKEND_STOPS = [
    "Sarfaannguit", "Akurnerit", "Eqalugalinnguit", "Qajaasaat",
    "Atertaq", "Ilimmarfik", "Manguaraq", "Nukalloq", "Nunggarut",
    "Narsarviaq", "Illorput", "Nigerleq", "Sangoriaq", "Nuniafik",
    "Qajaasaat", "Paarnat", "Eqalugalinnguit Tasiat", "H.J.Rinksvej",
    "Rasmusseqarq", "Kuussuaq", "Nuup Qeqqa", "Katesortatfik", "N.I.",
    "Qatserisut"
]

# Route 3 weekday
ROUTE3_STOPS = [
    "H.J.Rinksvej", "Rasmusseqarq", "Kuussuaq", "Nuup Qeqqa",
    "Katersortarfik", "Qatserisut", "Sarfaannguit", "Akurnerit",
    "Eqalugalinnguit", "Nunggarut", "Narsankaaq", "Illorput",
    "Nigerleq", "Sangoriaq", "Nuniafik", "Atertaq", "Ilimmarfik",
    "Nukappikuluk", "Isertsivik", "Naparsillaq", "Air Greenland adm.",
    "Mittarfik/Lufthavn", "Pukufik", "Qattaaq", "Paarnat",
    "Qernertunnguit", "Eqalugalinnguit Tasiat"
]

# Route 3 weekend
ROUTE3_WEEKEND_STOPS = [
    "H.J.Rinksvej", "Rasmusseqarq", "Kuussuaq", "Nuup Qeqqa",
    "Katersortarfik", "Qatserisut", "Sarfaannguit", "Akurnerit",
    "Eqalugalinnguit", "Nunggarut", "Narsankaaq", "Illorput",
    "Nigerleq", "Sangoriaq", "Nuniafik", "Atertaq", "Ilimmarfik",
    "Nukappikuluk", "Isertsivik", "Naparsillaq", "Air Greenland adm.",
    "Mittarfik/Lufthavn", "Pukufik", "Qattaaq", "Paarnat",
    "Qernertunnguit", "Eqalugalinnguit Tasiat"
]

# Route X2 weekday
ROUTEX2_STOPS = [
    "Sarfaannguit", "Akurnerit", "Eqalugalinnguit", "Nunggarut",
    "Narsarviaq", "Illorput", "Nigerleq", "Sangoriaq", "Nuniafik",
    "Paarnat", "Eqalugalinnguit Tasiat", "H.J.Rinksvej",
    "Rasmusseqarq", "Kuussuaq", "Nuup Qeqqa", "Katesortatfik",
    "N.I.", "Qatserisut"
]

# Route X3 weekday
ROUTEX3_STOPS = [
    "Rede etagehuse", "Tuujuk", "Kommuneqarfik", "Nuuk Center",
    "Narsarsuaq", "Akurnerit", "Eqalugalinnguit", "Nalutatfik Malik",
    "Maligiaq", "Qernertunnguit stop 1", "Qernertunnguit stop 2",
    "Qernertunnguit stop 3", "Nigerleq", "Sangoriaq", "Nuniafik",
    "Nalutatfik Malik (2)", "Qattaaq", "Ilimmarfik", "Nukappikuluk",
    "Isertsivik", "Naparsillaq", "Air Greenland adm.",
    "Mittarfik/Lufthavn", "Pukufik", "Qattaaq (2)", "Paarnat",
    "Qernertunnguit", "Eqalugalinnguit Tasiat"
]

PDF_CONFIG = {
    'Rute-1-05052025-weekdays.pdf': {
        'route': '1', 'service': 'weekday', 'valid_from': '2025-05-05',
        'stops': ROUTE1_STOPS, 'expected_trips': 64,
    },
    'Rute-1-05052025-weekends.pdf': {
        'route': '1', 'service': 'weekend', 'valid_from': '2025-05-05',
        'stops': ROUTE1_WEEKEND_STOPS, 'expected_trips': 44,
    },
    'Rute-2-05052025-weekdays.pdf': {
        'route': '2', 'service': 'weekday', 'valid_from': '2025-05-05',
        'stops': ROUTE2_STOPS, 'expected_trips': 48,
    },
    'Rute-2-05052025-weekends.pdf': {
        'route': '2', 'service': 'weekend', 'valid_from': '2025-05-05',
        'stops': ROUTE2_WEEKEND_STOPS, 'expected_trips': 44,
    },
    'Rute-3-09032026-grafisk.pdf': {
        'route': '3', 'service': 'weekday', 'valid_from': '2026-03-21',
        'stops': ROUTE3_STOPS, 'expected_trips': 9,
    },
    'Rute-3-09032026-weekender-grafisk.pdf': {
        'route': '3', 'service': 'weekend', 'valid_from': '2026-03-21',
        'stops': ROUTE3_WEEKEND_STOPS, 'expected_trips': 6,
    },
    'Rute-X2-05052025-weekdays.pdf': {
        'route': 'X2', 'service': 'weekday', 'valid_from': '2025-05-05',
        'stops': ROUTEX2_STOPS, 'expected_trips': 24,
    },
    'Rute-X3-05052025-weekdays.pdf': {
        'route': 'X3', 'service': 'weekday', 'valid_from': '2025-05-05',
        'stops': ROUTEX3_STOPS, 'expected_trips': 2,
    },
}


def extract_times_from_table(table, num_stops):
    """Extract time values from the raw table, ignoring header rows."""
    trips = []
    for row in table:
        if not row:
            continue
        # Extract all time values from the row
        times = []
        for cell in row:
            if cell and TIME_RE.match(cell.strip()):
                times.append(cell.strip())
            elif cell and cell.strip():
                # Could be a trip number or other text - skip
                pass

        # A valid trip row should have roughly num_stops time values
        # (some may be missing for express routes)
        if len(times) >= max(2, num_stops // 2):
            trips.append(times)

    return trips


def extract_pdf(pdf_path, config):
    """Extract timetable data from a single PDF using predefined stop names."""
    stops = config['stops']
    num_stops = len(stops)

    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[0]
        table = page.extract_table()

    if not table:
        print(f"  WARNING: No table found")
        return None

    # Extract all rows that contain time data
    trips_data = extract_times_from_table(table, num_stops)

    # Build trip objects
    trips = []
    for times in trips_data:
        if len(times) != num_stops:
            # Try to match - if we have exactly num_stops times, great
            # If not, there may be a trip number column included
            if len(times) == num_stops + 1:
                # First value might be a trip number formatted as time-like
                # Check if removing the first one fixes alignment
                times = times[1:]
            elif len(times) > num_stops:
                # Take only the first num_stops values
                times = times[:num_stops]
            else:
                print(f"  WARNING: Trip has {len(times)} times, expected {num_stops}")
                # Pad with None
                times = times + [None] * (num_stops - len(times))

        trip = {}
        for stop_name, time_val in zip(stops, times):
            if time_val:
                trip[stop_name] = time_val
        if trip:
            trips.append(trip)

    return {
        'stops': stops,
        'trips': trips,
        'num_trips': len(trips),
        'num_stops': num_stops,
    }


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    for pdf_name, config in PDF_CONFIG.items():
        pdf_path = os.path.join(SOURCE_DIR, pdf_name)
        if not os.path.exists(pdf_path):
            print(f"SKIP: {pdf_name} not found")
            continue

        print(f"\nExtracting {pdf_name}...")
        result = extract_pdf(pdf_path, config)

        if result:
            result['route'] = config['route']
            result['service'] = config['service']
            result['valid_from'] = config['valid_from']
            result['source_pdf'] = pdf_name

            expected = config['expected_trips']
            actual = result['num_trips']
            status = "OK" if actual == expected else f"MISMATCH (expected {expected})"
            print(f"  Trips: {actual} {status}")
            print(f"  Stops: {result['num_stops']}")

            # Sanity check first trip
            if result['trips']:
                first = result['trips'][0]
                stop_names = list(first.keys())
                print(f"  First trip: {stop_names[0]} {first[stop_names[0]]} -> {stop_names[-1]} {first[stop_names[-1]]}")

            out_name = f"route{config['route'].lower()}_{config['service']}.json"
            out_path = os.path.join(OUTPUT_DIR, out_name)
            with open(out_path, 'w') as f:
                json.dump(result, f, indent=2, ensure_ascii=False)
            print(f"  Saved: {out_name}")
        else:
            print(f"  FAILED")


if __name__ == '__main__':
    main()
