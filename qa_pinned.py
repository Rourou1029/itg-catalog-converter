"""Run one independently curated category sample. See --help for the CSV contract."""
import argparse
import csv
import hashlib
import io
import json
import re
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin

import requests

import qa_catalog as catalog

MAX_BYTES = 25 * 1024 * 1024
URL = re.compile(r'https://(?:www\.)?itg-electronics\.com/(?:download-detail/[A-Za-z0-9_-]+|upload/download_import_list_file/[A-Za-z0-9_.()-]+\.[pP][dD][fF])')
FIELDS = {'category', 'series', 'revision', 'source_url', 'sha256'}


def public_bytes(url):
    for hop in range(2):
        if not URL.fullmatch(url):
            raise ValueError('unknown manufacturer URL')
        time.sleep(.35)
        with catalog.session.get(url, stream=True, timeout=(8, 20), allow_redirects=False) as response:
            if response.is_redirect:
                url = urljoin(url, response.headers['Location'])
                if hop or not URL.fullmatch(url):
                    raise ValueError('redirect outside allowed route')
                continue
            response.raise_for_status()
            if response.status_code != 200:
                raise ValueError('expected HTTP 200')
            return catalog.read_limited(response, MAX_BYTES)


def local_bytes(root, row):
    name = row.get('archive_path') or row['sha256'] + '.pdf'
    path = (root / name).resolve()
    if Path(name).is_absolute() or not path.is_relative_to(root.resolve()):
        raise ValueError('invalid archive path')
    if not path.is_file():
        raise FileNotFoundError('local original unavailable')
    with path.open('rb') as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError('PDF exceeds byte limit')
    return data


def selected(path, category):
    with path.open('rb') as stream:
        raw = stream.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise ValueError('manifest exceeds 1 MiB')
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')), strict=True)
    if not FIELDS.issubset(reader.fieldnames or []) or len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError('invalid manifest header')
    rows = [row for row in reader if row['category'] == category]
    if not 1 <= len(rows) <= 15:
        raise ValueError('provide 1–15 selected rows for this category')
    return rows


def run(path, category, originals, output, population=None):
    rows = selected(path, category)
    counts = {key: Counter((row[key] or '').strip().casefold() for row in rows)
              for key in ('series', 'sha256', 'source_url')}
    output.mkdir(exist_ok=True, parents=True)
    catalog.OUT = output
    catalog.seen_hash.clear()
    report = dict(category=category, samples=[], selected_files=len(rows),
                  pinned_file_replay_complete=False, replay_count_requirement_met=False,
                  series_revision_verification='manifest_supplied_unverified',
                  declared_category_population=population,
                  census_verification='not_supplied' if population is None else 'caller_supplied_unverified',
                  catalog_coverage='not_assessed',
                  independent_acceptance='pending', discovery='not run')
    stopped = False
    for row in rows:
        item = {key: row[key] for key in sorted(FIELDS)}
        report['samples'].append(item)
        try:
            if not all(isinstance(row[key], str) and row[key].strip() for key in FIELDS):
                raise ValueError('missing pinned identity')
            if not re.fullmatch('[0-9a-f]{64}', row['sha256']) or not URL.fullmatch(row['source_url']):
                raise ValueError('invalid SHA-256 or source URL')
            if any(freq[row[key].strip().casefold()] > 1 for key, freq in counts.items()):
                item['status'] = 'duplicate'
            elif stopped:
                item['status'] = 'unavailable'
                item['reason'] = 'host access or rate limit'
            else:
                data = local_bytes(originals, row) if originals else public_bytes(row['source_url'])
                if not data.startswith(b'%PDF-') or hashlib.sha256(data).hexdigest() != row['sha256']:
                    raise ValueError('signature or hash mismatch')
                with catalog.fitz.open(stream=data, filetype='pdf') as doc:
                    if not doc.page_count or doc.needs_pass:
                        raise ValueError('unreadable PDF')
                item['diagnostic'] = catalog.audit(data, row['source_url'], category)
                item['status'] = 'verified_bytes'
        except (OSError, requests.RequestException) as exc:
            item.update(status='unavailable', reason=type(exc).__name__)
            response = getattr(exc, 'response', None)
            stopped = response is not None and response.status_code in (401, 403, 429)
        except (ValueError, RuntimeError) as exc:
            item.update(status='invalid', reason=str(exc))
        tested = sum(s['status'] == 'verified_bytes' for s in report['samples'])
        report['tested'] = tested
        report['pinned_file_replay_complete'] = tested == len(rows)
        report['replay_count_requirement_met'] = report['pinned_file_replay_complete'] and (
            tested >= 10 if population is None else tested == population)
        tmp = output / 'pinned.json.tmp'
        tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        tmp.replace(output / 'pinned.json')
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__, epilog='CSV columns: category, series, revision, source_url, sha256. Supply one preselected row per series. The runner checks pinned PDF bytes. Series, revision and census are caller-supplied and unverified. Exit 0 means all pinned files replayed and the count requirement was met. Catalog coverage and numeric acceptance require independent review. Optional archive_path is relative to --originals; default is SHA256.pdf. Local mode makes no network requests.')
    cli.add_argument('manifest', type=Path)
    cli.add_argument('--category', choices=catalog.c.CATS, required=True)
    source = cli.add_mutually_exclusive_group(required=True)
    source.add_argument('--originals', type=Path)
    source.add_argument('--public', action='store_true')
    cli.add_argument('--entire-small-category', type=int, choices=range(1, 10), metavar='N',
                     help='caller-supplied census for count comparison only (1–9)')
    cli.add_argument('--output', type=Path, required=True, help='dedicated local diagnostic directory')
    args = cli.parse_args()
    report = run(args.manifest, args.category, args.originals, args.output, args.entire_small_category)
    raise SystemExit(0 if report['replay_count_requirement_met'] else 1)
