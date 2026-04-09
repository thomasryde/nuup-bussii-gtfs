#!/usr/bin/env python3
"""Build stops.json from OSM data matched to timetable stop names.

Reads the OSM XML dump and the extracted timetable JSONs, matches stops
by ref number and name, and outputs a unified stops.json.
"""

import json
import glob
import os
import re
import xml.etree.ElementTree as ET

OSM_FILE = '/tmp/nuuk_osm.xml'
TIMETABLE_DIR = os.path.join(os.path.dirname(__file__), '..', 'data', 'timetables')
OUTPUT = os.path.join(os.path.dirname(__file__), '..', 'data', 'stops.json')


def parse_osm_stops():
    """Extract bus stops from OSM XML."""
    tree = ET.parse(OSM_FILE)
    root = tree.getroot()
    stops = []
    for node in root.iter('node'):
        tags = {t.attrib['k']: t.attrib['v'] for t in node.iter('tag')}
        if tags.get('highway') == 'bus_stop' or tags.get('public_transport') in ('platform', 'stop_position'):
            stops.append({
                'ref': tags.get('ref', ''),
                'name': tags.get('name', ''),
                'lat': float(node.attrib['lat']),
                'lon': float(node.attrib['lon']),
            })
    return stops


def get_timetable_stops():
    """Get all unique stop names from timetable JSONs."""
    all_stops = set()
    for f in glob.glob(os.path.join(TIMETABLE_DIR, '*.json')):
        with open(f) as fh:
            d = json.load(fh)
        all_stops.update(d['stops'])
    return all_stops


def parse_timetable_stop(raw):
    """Parse timetable stop name into (number, name).
    E.g. '46. Qattaaq' -> ('46', 'Qattaaq')
         'Illorput' -> (None, 'Illorput')
         'B. Nuup Qeqqa' -> ('B', 'Nuup Qeqqa')
    """
    m = re.match(r'^(\d+[a-z]?)\.\s*(.+)$', raw.strip())
    if m:
        return m.group(1), m.group(2).strip()
    m2 = re.match(r'^([A-Z])\.\s*(.+)$', raw.strip())
    if m2:
        return m2.group(1), m2.group(2).strip()
    return None, raw.strip()


def normalize_name(name):
    """Normalize stop name for fuzzy matching."""
    n = name.lower().strip()
    # Common variations
    n = n.replace('ø', 'oe').replace('æ', 'ae').replace('å', 'aa')
    n = n.replace('/', ' ').replace('-', ' ').replace('.', ' ')
    n = re.sub(r'\s+', ' ', n)
    return n


    # Explicit spelling aliases: timetable name -> OSM ref number
SPELLING_ALIASES = {
    'Ilimmarfik': '48',          # OSM: Illimarfik
    'Katersortarfik': '14',      # OSM: Katersortafik
    'Mittarfik / Lufthavn': '66', # OSM: Nuuk Lufthavn
    'Nukappikuluk': '38',        # OSM: Siaqqinneq Nukappiakkuluk
    'Nunggarut': '2',            # OSM: Nunngarut
    'N.I.': '15',               # "5. N.I." on Route 3 is stop ref 15, not ref 5
    'Qernertungaanuit': '35',    # OSM: Qernertunnguanut
    '400-ralik': '52',           # OSM: 400-rtalik
    'Narsankaaq': '59',          # Near Narsarviaq area (same ref area)
    'Napasuliaq': '39',          # OSM: ref 39 (Nuuk Lufthavn area)
    'Qernertanut stop 1': '35',  # Near Qernertunnguanut
    'Qernertanut stop 2': '35',  # Near Qernertunnguanut
    'Qernertanut stop 3': '35',  # Near Qernertunnguanut
}


def match_stops(timetable_stops, osm_stops):
    """Match timetable stops to OSM stops."""
    # Build OSM lookup by ref number
    osm_by_ref = {}
    for s in osm_stops:
        if s['ref']:
            osm_by_ref.setdefault(s['ref'], []).append(s)

    # Build OSM lookup by normalized name
    osm_by_name = {}
    for s in osm_stops:
        key = normalize_name(s['name'])
        osm_by_name.setdefault(key, []).append(s)

    matched = {}
    unmatched = []

    for raw_stop in sorted(timetable_stops):
        ref, name = parse_timetable_stop(raw_stop)

        # Handle special suffixes like "(2)" - same physical stop, different visit
        base_name = re.sub(r'\s*\(\d+\)\s*$', '', name)
        base_ref = ref

        osm_match = None

        # Strategy 0: Check spelling aliases
        if base_name in SPELLING_ALIASES:
            alias_ref = SPELLING_ALIASES[base_name]
            if alias_ref in osm_by_ref:
                candidates = osm_by_ref[alias_ref]
                osm_match = {
                    'ref': alias_ref,
                    'name': candidates[0]['name'],
                    'lat': sum(c['lat'] for c in candidates) / len(candidates),
                    'lon': sum(c['lon'] for c in candidates) / len(candidates),
                }

        # Strategy 1: Match by ref number (most reliable)
        if not osm_match and ref and ref in osm_by_ref:
            candidates = osm_by_ref[ref]
            # Prefer the one with ref tag (official stop)
            osm_match = candidates[0]
            # Average if multiple with same ref
            if len(candidates) > 1:
                osm_match = {
                    'ref': ref,
                    'name': candidates[0]['name'],
                    'lat': sum(c['lat'] for c in candidates) / len(candidates),
                    'lon': sum(c['lon'] for c in candidates) / len(candidates),
                }

        # Strategy 2: Match by normalized name
        if not osm_match:
            norm = normalize_name(base_name)
            if norm in osm_by_name:
                candidates = osm_by_name[norm]
                osm_match = {
                    'ref': candidates[0].get('ref', ''),
                    'name': candidates[0]['name'],
                    'lat': sum(c['lat'] for c in candidates) / len(candidates),
                    'lon': sum(c['lon'] for c in candidates) / len(candidates),
                }

        # Strategy 3: Partial name match
        if not osm_match:
            norm = normalize_name(base_name)
            for key, candidates in osm_by_name.items():
                if norm in key or key in norm:
                    osm_match = {
                        'ref': candidates[0].get('ref', ''),
                        'name': candidates[0]['name'],
                        'lat': sum(c['lat'] for c in candidates) / len(candidates),
                        'lon': sum(c['lon'] for c in candidates) / len(candidates),
                    }
                    break

        if osm_match:
            matched[raw_stop] = {
                'stop_id': ref or raw_stop,
                'stop_name': name,
                'stop_ref': ref,
                'osm_name': osm_match['name'],
                'lat': round(osm_match['lat'], 7),
                'lon': round(osm_match['lon'], 7),
            }
        else:
            unmatched.append(raw_stop)

    return matched, unmatched


def main():
    print("Loading OSM data...")
    osm_stops = parse_osm_stops()
    print(f"  {len(osm_stops)} OSM bus stops")

    print("Loading timetable stops...")
    timetable_stops = get_timetable_stops()
    print(f"  {len(timetable_stops)} unique timetable stops")

    print("\nMatching...")
    matched, unmatched = match_stops(timetable_stops, osm_stops)
    print(f"  Matched: {len(matched)}")
    print(f"  Unmatched: {len(unmatched)}")

    if unmatched:
        print("\n  UNMATCHED STOPS:")
        for s in unmatched:
            print(f"    - {s}")

    # Save
    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    with open(OUTPUT, 'w') as f:
        json.dump(matched, f, indent=2, ensure_ascii=False)
    print(f"\nSaved to {OUTPUT}")


if __name__ == '__main__':
    main()
