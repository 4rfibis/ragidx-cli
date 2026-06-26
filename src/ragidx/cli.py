'''Command line interface for the keyword index.'''

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .index import build_index, search

def _positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError('top-k must be at least 1')
    return number

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='ragidx', description='Build and query a keyword index over local notes.')
    subparsers = parser.add_subparsers(dest='command', required=True)
    build = subparsers.add_parser('build', help='scan notes and write the SQLite index')
    build.add_argument('notes', type=Path)
    build.add_argument('--db', type=Path, default=Path('idx.db'))
    query = subparsers.add_parser('query', help='rank notes for a keyword query')
    query.add_argument('query')
    query.add_argument('--db', type=Path, default=Path('idx.db'))
    query.add_argument('--top-k', type=_positive_int, default=5)
    query.add_argument('--json', action='store_true', dest='as_json')
    return parser

def _run_build(args: argparse.Namespace) -> int:
    count = build_index(args.notes, args.db)
    print(f'indexed {count} documents into {args.db}')
    return 0

def _run_query(args: argparse.Namespace) -> int:
    hits = search(args.db, args.query, args.top_k)
    if args.as_json:
        payload = [
            {'path': hit.path, 'title': hit.title, 'score': hit.score, 'snippet': hit.snippet}
            for hit in hits
        ]
        print(json.dumps(payload, indent=2))
        return 0
    if not hits:
        print('no matches', file=sys.stderr)
        return 0
    for rank, hit in enumerate(hits, start=1):
        print(f'{rank}. {hit.title} ({hit.path}) score={hit.score:.4f}')
        if hit.snippet:
            print(f'   {hit.snippet}')
    return 0

def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == 'build':
        return _run_build(args)
    return _run_query(args)
