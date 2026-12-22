"""Cordys Lab – commit-pinned Pokémon Showdown runtime, version 1.

Fetch and build one exact upstream revision in a dedicated directory.
Does not modify the application's data or source files.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Sequence

SHOWDOWN_REPOSITORY_URL = 'https://github.com/smogon/pokemon-showdown.git'
DEFAULT_SHOWDOWN_REF = 'master'
GIT_VERSION_RE = re.compile(r'\+git\.([0-9a-f]{40})$')


def _run_command(command: Sequence[str], *, cwd: Path, description: str) -> str:
    try:
        result = subprocess.run(list(command), cwd=cwd, check=True,
                                capture_output=True, text=True, encoding='utf-8', errors='replace')
    except subprocess.CalledProcessError as error:
        details = '\n'.join(x.strip() for x in (error.stdout or '', error.stderr or '') if x.strip())
        raise RuntimeError(f'{description} failed (exit {error.returncode}):\n{details or "No diagnostics"}') from error
    return result.stdout.strip()


def require_executable(name: str, purpose: str) -> str:
    executable = shutil.which(name)
    if executable is None:
        raise RuntimeError(f'{name} was not found. Install {name} to {purpose}.')
    return executable


def require_node() -> str:
    return require_executable('node', 'load Pokémon Showdown')


def showdown_ref_from_version(version: object) -> str | None:
    match = GIT_VERSION_RE.search(version) if isinstance(version, str) else None
    return match.group(1) if match else None


def checkout_showdown_source(destination: Path, *, ref: str = DEFAULT_SHOWDOWN_REF) -> tuple[Path, str]:
    if not ref.strip() or ref.startswith('-') or '\x00' in ref:
        raise ValueError('Invalid Showdown ref')
    git = require_executable('git', 'download Pokémon Showdown')
    destination = destination.resolve()
    if destination.exists() and (not destination.is_dir() or any(destination.iterdir())):
        raise ValueError(f'Showdown checkout destination is not empty: {destination}')
    destination.mkdir(parents=True, exist_ok=True)
    print(f'Downloading Pokémon Showdown source ({ref})...', flush=True)
    for args, description in [
        (['init', '--quiet'], 'Repository initialization'),
        (['remote', 'add', 'origin', SHOWDOWN_REPOSITORY_URL], 'Remote configuration'),
        (['fetch', '--quiet', '--depth=1', 'origin', ref], 'Showdown download'),
        (['checkout', '--quiet', '--detach', 'FETCH_HEAD'], 'Showdown checkout'),
    ]:
        _run_command([git, *args], cwd=destination, description=description)
    commit = _run_command([git, 'rev-parse', 'HEAD'], cwd=destination, description='Commit detection')
    if not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise RuntimeError(f'Unexpected Git commit: {commit}')
    if re.fullmatch(r'[0-9a-f]{40}', ref) and ref != commit:
        raise RuntimeError(f'Requested commit {ref} but received {commit}')
    try:
        version = json.loads((destination / 'package.json').read_text(encoding='utf-8'))['version']
        if not isinstance(version, str) or not version:
            raise ValueError('Invalid version')
    except (OSError, KeyError, ValueError, TypeError) as error:
        raise RuntimeError('Showdown checkout has no valid package version') from error
    return destination, f'{version}+git.{commit}'


def build_showdown_runtime(source_directory: Path, *, node_executable: str | None = None) -> Path:
    node = node_executable or require_node()
    npm = require_executable('npm', 'build Pokémon Showdown')
    print('Installing Pokémon Showdown build dependencies...', flush=True)
    _run_command([npm, 'ci', '--omit=optional', '--no-audit', '--no-fund'], cwd=source_directory,
                 description='Showdown dependency installation')
    print('Building Pokémon Showdown runtime...', flush=True)
    _run_command([node, 'build'], cwd=source_directory, description='Showdown build')
    if not (source_directory / 'dist' / 'sim' / 'dex.js').is_file():
        raise RuntimeError('Showdown built without dist/sim/dex.js')
    return source_directory


def prepare_showdown_runtime(destination: Path, *, ref: str = DEFAULT_SHOWDOWN_REF,
                             node_executable: str | None = None) -> tuple[Path, str]:
    source, version = checkout_showdown_source(destination, ref=ref)
    build_showdown_runtime(source, node_executable=node_executable)
    return source, version
