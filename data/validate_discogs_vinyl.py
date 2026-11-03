"""Acquire a bounded, real Discogs vinyl subset for CW1 feasibility validation.
Uses public official dump download, not the obsolete S3 URLs (which return 403).
Stops at the requested target; does not download the complete multi-GB archive.
Only standard Python libraries are required. No credentials or images are used.
"""
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
import json
import re
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
import zlib
import time
import argparse
import hashlib

DATA_ROOT = Path(__file__).resolve().parent
SOURCE_URL = 'https://data.discogs.com/?download=data%2F2026%2Fdiscogs_20261001_releases.xml.gz'
USER_AGENT = 'COM661DatasetFeasibility/1.0 (educational local validation)'


def parse_arguments(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--target', type=int, default=300)
    cli.add_argument('--max-per-primary-genre', type=int, default=None)
    cli.add_argument('--output-subdir', default=None)
    cli.add_argument('--max-compressed-mib', type=int, default=8)
    cli.add_argument('--max-seconds', type=int, default=180)
    cli.add_argument('--retain-json', type=Path)
    cli.add_argument('--retain-xml', type=Path)
    args = cli.parse_args(argv)
    if not 1 <= args.target <= 100_000:
        cli.error('--target must be between 1 and 100000')
    if args.max_per_primary_genre is not None and args.max_per_primary_genre < 1:
        cli.error('--max-per-primary-genre must be positive')
    if not 1 <= args.max_compressed_mib <= 512:
        cli.error('--max-compressed-mib must be between 1 and 512')
    if not 1 <= args.max_seconds <= 1800:
        cli.error('--max-seconds must be between 1 and 1800')
    if bool(args.retain_json) != bool(args.retain_xml):
        cli.error('--retain-json and --retain-xml must be supplied together')
    args.output = (DATA_ROOT / (args.output_subdir or '')).resolve()
    if not args.output.is_relative_to(DATA_ROOT):
        cli.error('output subdirectory must remain inside the data directory')
    return args


def retained_subset(json_path, xml_path):
    if json_path is None:
        return [], [], set()
    records = json.loads(json_path.read_text(encoding='utf-8'))
    elements = ET.parse(xml_path).getroot().findall('release')
    if len(records) != len(elements):
        raise ValueError('Retained JSON/XML counts differ')
    seen, raw = set(), []
    for record, element in zip(records, elements):
        if record != normalise(element, Counter()) or record['source']['snapshot'] != '2026-10-01':
            raise ValueError('Retained JSON does not match the original source XML/snapshot')
        rid = record['discogs_release_id']
        if rid in seen or any(track.get('comments') for track in record['tracks']):
            raise ValueError('Invalid retained source IDs/comments')
        seen.add(rid)
        raw.append(ET.tostring(element, encoding='unicode'))
    return records, raw, seen


def text(element, path):
    value = element.findtext(path)
    return value.strip() if value and value.strip() else None


def duration_seconds(value):
    if not value:
        return None
    if re.fullmatch(r'\d+:\d{2}', value):
        minutes, seconds = map(int, value.split(':'))
        return minutes * 60 + seconds if seconds < 60 else None
    if re.fullmatch(r'\d+:\d{2}:\d{2}', value):
        hours, minutes, seconds = map(int, value.split(':'))
        return hours * 3600 + minutes * 60 + seconds if minutes < 60 and seconds < 60 else None
    return None


def normalise(release, exclusions):
    formats = []
    for f in release.findall('./formats/format'):
        quantity = f.get('qty', '')
        formats.append({
            'name': f.get('name'),
            'quantity': int(quantity) if quantity.isdigit() else None,
            'descriptions': [x.text.strip() for x in f.findall('./descriptions/description') if x.text],
            'text': f.get('text') or None,
        })
    # Exclude mixed-media releases: all declared physical formats must be Vinyl.
    if not formats or any(f['name'] != 'Vinyl' for f in formats):
        exclusions['not_exclusively_vinyl'] += 1
        return None
    rid = release.get('id', '')
    title = text(release, 'title')
    artists = []
    for a in release.findall('./artists/artist'):
        aid = text(a, 'id')
        name = text(a, 'name')
        if name:
            artists.append({'discogs_artist_id': int(aid) if aid and aid.isdigit() else None, 'name': name})
    if not rid.isdigit() or not title or not artists:
        exclusions['missing_release_id_title_or_artist'] += 1
        return None
    tracks = []
    for i, tr in enumerate(release.findall('./tracklist/track'), 1):
        position, track_title = text(tr, 'position'), text(tr, 'title')
        if not position or not track_title:
            # Heading / incomplete entries are not automatically treated as playable tracks.
            exclusions['track_entries_without_position_or_title'] += 1
            continue
        dur = text(tr, 'duration')
        tracks.append({
            'track_id': f'discogs:{rid}:track:{i}',
            'position': position,
            'order': i,
            'title': track_title,
            'duration': dur,
            'duration_seconds': duration_seconds(dur),
            'comments': [],
        })
    if not tracks:
        exclusions['no_usable_tracks'] += 1
        return None
    released = text(release, 'released')
    year = int(released[:4]) if released and re.match(r'^[1-9]\d{3}(?:-|$)', released) else None
    labels = [{'name': l.get('name'), 'catalogue_number': l.get('catno')} for l in release.findall('./labels/label')]
    genres = []
    for g in release.findall('./genres/genre'):
        value = (g.text or '').strip()
        if not value:
            continue
        if value.isdigit():
            exclusions['invalid_numeric_genre_value'] += 1
            continue
        if value not in genres:
            genres.append(value)
    if not genres:
        exclusions['no_usable_genres'] += 1
        return None
    return {
        'discogs_release_id': int(rid),
        'title': title,
        'artists': artists,
        'released': released,
        'year': year,
        'country': text(release, 'country'),
        'formats': formats,
        'genres': genres,
        'styles': [s.text.strip() for s in release.findall('./styles/style') if s.text],
        'labels': labels,
        'tracks': tracks,
        'source': {'provider': 'Discogs', 'snapshot': '2026-10-01', 'release_url': f'https://www.discogs.com/release/{rid}'},
    }


def main(argv=None):
    args = parse_arguments(argv)
    OUT, TARGET = args.output, args.target
    JSON_FILENAME = f'discogs_vinyl_{TARGET}.json'
    MAX_COMPRESSED_BYTES = args.max_compressed_mib * 1024 * 1024
    MAX_XML_BYTES = args.max_compressed_mib * 10 * 1024 * 1024
    started = time.monotonic()
    OUT.mkdir(parents=True, exist_ok=True)
    filenames = [JSON_FILENAME, 'discogs_vinyl_source_subset.xml', 'discogs_vinyl_validation.json']
    if any((OUT / name).exists() for name in filenames):
        raise ValueError('Source outputs already exist; choose a NEW output subdirectory, no overwrite allowed')
    records, raw_releases, seen = retained_subset(args.retain_json, args.retain_xml)
    retained_count = len(records)
    if retained_count >= TARGET:
        raise ValueError('Expansion target must exceed the retained source count')
    exclusions = Counter()
    primary_genre_counts = Counter(record['genres'][0] for record in records)
    if args.max_per_primary_genre is not None and any(count > args.max_per_primary_genre for count in primary_genre_counts.values()):
        raise ValueError('Retained source already exceeds the requested genre cap')
    downloaded = expanded = processed = 0
    parser = ET.XMLPullParser(events=['start', 'end'])
    root_element = None
    decompressor = zlib.decompressobj(16 + zlib.MAX_WBITS)
    request = urllib.request.Request(SOURCE_URL, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:
        advertised_size = response.headers.get('Content-Length')
        print('HTTP:', response.status, 'Advertised archive bytes:', advertised_size, flush=True)
        while len(records) < TARGET and downloaded < MAX_COMPRESSED_BYTES:
            chunk = response.read(min(65536, MAX_COMPRESSED_BYTES - downloaded))
            if not chunk:
                break
            downloaded += len(chunk)
            xml = decompressor.decompress(chunk, MAX_XML_BYTES - expanded + 1)
            expanded += len(xml)
            if expanded > MAX_XML_BYTES:
                raise RuntimeError('Uncompressed safety limit exceeded')
            parser.feed(xml)
            for event, element in parser.read_events():
                if event == 'start':
                    if root_element is None:
                        root_element = element
                    continue
                if element.tag != 'release':
                    continue
                processed += 1
                record = normalise(element, exclusions)
                if record:
                    rid = record['discogs_release_id']
                    primary_genre = record['genres'][0] if record['genres'] else 'Unspecified'
                    if rid in seen:
                        exclusions['duplicate_release_id'] += 1
                    elif args.max_per_primary_genre is not None and primary_genre_counts[primary_genre] >= args.max_per_primary_genre:
                        exclusions['primary_genre_sampling_quota'] += 1
                    else:
                        seen.add(rid)
                        primary_genre_counts[primary_genre] += 1
                        records.append(record)
                        raw_releases.append(ET.tostring(element, encoding='unicode'))
                        if len(records) % 50 == 0:
                            print('Accepted vinyl releases:', len(records), '| Scanned:', processed, '| Bytes read:', downloaded, flush=True)
                element.clear()
                if root_element is not None:
                    root_element.clear()  # Bound memory instead of retaining every cleared release node.
                if len(records) >= TARGET:
                    break
            if time.monotonic() - started > args.max_seconds:
                raise RuntimeError('Acquisition did not complete within the configured safety window')
    # Intentionally do not close/validate the incomplete full XML/gzip archive.
    # Each saved release element is complete, parsed source XML.
    tracks = [t for r in records for t in r['tracks']]
    genre_counts = Counter(g for r in records for g in r['genres'])
    missing_positions = [t for t in tracks if not t['position']]
    assert not missing_positions
    assert len(seen) == len(records)
    assert all(r['tracks'] and all(f['name'] == 'Vinyl' for f in r['formats']) for r in records)
    assert len({t['track_id'] for t in tracks}) == len(tracks)
    (OUT/JSON_FILENAME).write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')
    (OUT/'discogs_vinyl_source_subset.xml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n<releases>\n'+'\n'.join(raw_releases)+'\n</releases>\n',encoding='utf-8')
    # Re-open both exported subsets to verify structural validity.
    reloaded = json.loads((OUT/JSON_FILENAME).read_text(encoding='utf-8'))
    raw_root = ET.parse(OUT/'discogs_vinyl_source_subset.xml').getroot()
    assert len(reloaded) == len(raw_root.findall('release')) == len(records)
    report = {
        'verified_at_utc': datetime.now(timezone.utc).isoformat(),
        'source_url': SOURCE_URL,
        'source_index': 'https://data.discogs.com/?prefix=data%2F2026%2F',
        'source_snapshot': '2026-10-01',
        'target_releases': TARGET,
        'accepted_releases': len(records),
        'retained_releases': retained_count,
        'new_releases': len(records) - retained_count,
        'retained_files_sha256': ({str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in [args.retain_json, args.retain_xml]} if retained_count else {}),
        'unique_release_ids': len(seen),
        'track_documents': len(tracks),
        'min_tracks_per_release': min((len(r['tracks']) for r in records),default=0),
        'max_tracks_per_release': max((len(r['tracks']) for r in records),default=0),
        'unique_artists': len({a['name'] for r in records for a in r['artists']}),
        'unique_artist_ids': len({a['discogs_artist_id'] for r in records for a in r['artists'] if a['discogs_artist_id'] is not None}),
        'unique_countries': len({r['country'] for r in records if r['country']}),
        'unique_styles': len({s for r in records for s in r['styles']}),
        'year_range': [min((r['year'] for r in records if r['year']),default=None),max((r['year'] for r in records if r['year']),default=None)],
        'genre_counts': dict(genre_counts),
        'primary_genre_counts': dict(primary_genre_counts),
        'max_per_primary_genre': args.max_per_primary_genre,
        'tracks_with_side_letter_position': sum(bool(re.match(r'^[A-Z]',t['position'])) for t in tracks),
        'tracks_with_parseable_duration': sum(t['duration_seconds'] is not None for t in tracks),
        'tracks_without_duration': sum(not t['duration'] for t in tracks),
        'tracks_with_unparseable_nonempty_duration': sum(bool(t['duration']) and t['duration_seconds'] is None for t in tracks),
        'releases_without_year': sum(r['year'] is None for r in records),
        'releases_without_country': sum(not r['country'] for r in records),
        'releases_without_genres': sum(not r['genres'] for r in records),
        'scanned_source_releases': processed,
        'compressed_bytes_read': downloaded,
        'xml_bytes_processed': expanded,
        'archive_advertised_bytes': int(advertised_size) if advertised_size else None,
        'complete_archive_downloaded': False,
        'complete_archive_checksum_verified': False,
        'elapsed_seconds': round(time.monotonic()-started,2),
        'exclusions': dict(exclusions),
        'sample_selection': (f'Retain {retained_count} original records, append first eligible unseen official records with a primary-genre cap; not a random or representative sample.' if retained_count else (f'First {TARGET} qualifying records in official dump order with a primary-genre cap; not a random or representative sample.' if args.max_per_primary_genre is not None else f'First {TARGET} qualifying records in official dump order, not a random or representative sample.')),
        'comments_status': 'Empty placeholders only. No source or generated listening comments have been created in this validation.',
        'positions_policy': 'Original positions and source order preserved. Do not assume every position uses the exact A1/B1 pattern.',
        'cleaning_policy': 'Numeric-only genre anomalies removed, duplicate genres deduplicated; source XML preserved. Missing/ambiguous durations and missing years are nullable, not fabricated.',
        'files': [JSON_FILENAME,'discogs_vinyl_source_subset.xml'],
        'conclusion': 'target_met' if len(records) == TARGET else 'partial_only',
    }
    (OUT/'discogs_vinyl_validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)
    assert len(records) == TARGET, 'Only a partial subset was obtained; do not claim the target is met.'


if __name__ == '__main__':
    main()
