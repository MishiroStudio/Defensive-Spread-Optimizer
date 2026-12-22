"""Cordys Lab – shared Showdown snapshot interface, version 2.

Uses the project's existing showdown_runtime.py; never writes production data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
EXPORTER = Path(__file__).with_name('showdown_export.cjs')
LEARNSET_EXPORTER = Path(__file__).with_name('showdown_learnsets.cjs')
DEFAULT_CACHE = ROOT / '.cache' / 'showdown-data'
SCHEMA_VERSION = 1
COMMIT = re.compile(r'[0-9a-f]{40}')
TABLES = ('Pokedex', 'Moves', 'Abilities', 'Items')
LEARNSET_SOURCE_MODS = {
    'champions': ('champions', 9), 'scarlet-violet': ('gen9', 9),
    'sword-shield': ('gen8', 8), 'bdsp': ('gen8bdsp', 8),
}


def resolved_learnset_sources(snapshot: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Return validated resolved pools; require a fresh v2 export for learnsets."""
    sources = snapshot.get('learnset_sources')
    if not isinstance(sources, dict) or set(sources) != set(LEARNSET_SOURCE_MODS):
        raise ValueError('Snapshot lacks the complete resolved learnset_sources section. '
                         'Regenerate with tools/showdown_data.py --ref <commit> or use the learnset importer --ref.')
    result = {}
    for key, (mod, generation) in LEARNSET_SOURCE_MODS.items():
        source = sources[key]
        if (not isinstance(source, dict) or source.get('key') != key
                or source.get('mod') != mod or source.get('generation') != generation
                or not isinstance(source.get('entries'), list) or not source['entries']):
            raise ValueError(f'Invalid resolved learnset source: {key}')
        seen = set()
        for entry in source['entries']:
            if not isinstance(entry, dict):
                raise ValueError(f'Invalid learnset entry in {key}')
            species_id = entry.get('showdown_id')
            if (not isinstance(species_id, str) or not species_id or species_id in seen
                    or type(entry.get('national_dex')) is not int or entry['national_dex'] <= 0
                    or not isinstance(entry.get('learnset_source_id'), str) or not entry['learnset_source_id']
                    or not isinstance(entry.get('moves'), list) or not entry['moves']):
                raise ValueError(f'Invalid/duplicate learnset entry in {key}: {species_id}')
            numbers = []
            for move in entry['moves']:
                if (not isinstance(move, dict) or type(move.get('move_id')) is not int
                        or move['move_id'] <= 0 or move['move_id'] == 1000
                        or not isinstance(move.get('api_name'), str) or not move['api_name']):
                    raise ValueError(f'Invalid move reference in {key}/{species_id}')
                numbers.append(move['move_id'])
            if numbers != sorted(set(numbers)):
                raise ValueError(f'Unsorted/duplicate move IDs in {key}/{species_id}')
            seen.add(species_id)
        result[key] = source['entries']
    return result



def validate_snapshot(snapshot: dict[str, Any], commit: str) -> None:
    if snapshot.get('schema_version') != SCHEMA_VERSION or snapshot.get('mod') != 'champions':
        raise ValueError('Wrong snapshot schema or mod')
    if not COMMIT.fullmatch(commit) or snapshot.get('commit') != commit:
        raise ValueError('Showdown commit mismatch')
    for table in TABLES:
        entries = snapshot.get('tables', {}).get(table)
        if not isinstance(entries, dict) or not entries:
            raise ValueError(f'Missing table: {table}')
        for key, entry in entries.items():
            if not isinstance(entry.get('data'), dict) or not isinstance(entry.get('text', {}).get('en'), dict) or not isinstance(entry.get('text', {}).get('de_status'), dict):
                raise ValueError(f'Invalid record: {table}/{key}')
    for key in ('learnsets', 'type_chart', 'natures', 'names', 'format_candidates'):
        if not snapshot.get(key):
            raise ValueError(f'Missing export section: {key}')
    if 'learnset_sources' in snapshot:
        resolved_learnset_sources(snapshot)


def cache_path(cache: Path, commit: str) -> Path:
    if not COMMIT.fullmatch(commit):
        raise ValueError('Expected full Showdown Git SHA')
    fingerprint = hashlib.sha256(EXPORTER.read_bytes() + LEARNSET_EXPORTER.read_bytes() + Path(__file__).read_bytes()).hexdigest()[:16]
    return cache / f'{commit}-{fingerprint}.json'


def load_snapshot(ref: str = 'master', cache: Path = DEFAULT_CACHE, force: bool = False) -> dict[str, Any]:
    """Return a snapshot for a fixed ref. Only full SHA refs can skip checkout."""
    if ref.startswith('-') or not ref.strip():
        raise ValueError('Invalid Showdown ref')
    if COMMIT.fullmatch(ref) and not force:
        existing = cache_path(cache, ref)
        if existing.is_file():
            data = json.loads(existing.read_text(encoding='utf-8'))
            validate_snapshot(data, ref)
            return data
    if __package__:
        from .showdown_runtime import prepare_showdown_runtime, require_node, showdown_ref_from_version
    else:
        from showdown_runtime import prepare_showdown_runtime, require_node, showdown_ref_from_version
    node = require_node()
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='cordys-showdown-') as tmp:
        runtime, version = prepare_showdown_runtime(Path(tmp) / 'pokemon-showdown', ref=ref, node_executable=node)
        commit = showdown_ref_from_version(version)
        if not commit or (COMMIT.fullmatch(ref) and commit != ref):
            raise ValueError(f'Unexpected runtime version: {version}')
        target = cache_path(cache, commit)
        if target.is_file() and not force:
            data = json.loads(target.read_text(encoding='utf-8'))
            validate_snapshot(data, commit)
            return data
        # Same filesystem as the cache: replace only after a complete export validates.
        with tempfile.TemporaryDirectory(prefix='export-', dir=cache) as stage:
            output = Path(stage) / 'snapshot.json'
            subprocess.run([node, str(EXPORTER), str(runtime), str(output)], check=True)
            data = json.loads(output.read_text(encoding='utf-8'))
            validate_snapshot(data, commit)
            output.replace(target)
        return data


def summary(data: dict[str, Any]) -> dict[str, Any]:
    from collections import Counter
    return {'commit': data['commit'], 'mod': data['mod'], 'learnset_sources': {
        key: len(source['entries']) for key, source in data.get('learnset_sources', {}).items()
    }, 'tables': {
        table: {'entries': len(entries), 'german_field_status': dict(Counter(
            status for entry in entries.values() for status in entry['text']['de_status'].values()
        ))} for table, entries in data['tables'].items()},
        'learnsets_raw': len(data['learnsets']), 'format_candidates': [
            {key: fmt.get(key) for key in ('id', 'name', 'mod')} for fmt in data['format_candidates']
        ]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ref', default='master', help='Showdown Git branch, tag or full commit SHA')
    parser.add_argument('--cache-dir', type=Path, default=DEFAULT_CACHE)
    parser.add_argument('--force', action='store_true')
    args = parser.parse_args()
    data = load_snapshot(args.ref, args.cache_dir, args.force)
    print(json.dumps(summary(data), ensure_ascii=False, indent=2))
    print(f'Snapshot: {cache_path(args.cache_dir, data["commit"])}')


if __name__ == '__main__':
    main()
