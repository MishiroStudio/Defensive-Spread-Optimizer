"""Isolated pre-publication tests of the exact staged Cordy's Lab update."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT_DIRS = ("apps", "shared", "tools", "tests", "assets")
IGNORED = {".git", ".cache", "__pycache__", "node_modules", "dist", "build", ".pytest_cache",
           ".vite", ".vite-temp", ".venv", "venv", ".DS_Store", ".idea", ".vscode"}
GENERATED = {Path("apps/website/public/data"), *(
    Path("apps/website/public/assets") / d for d in
    ("sprites", "types", "move-types", "move-categories", "items"))}
DEPENDENCIES = Path("apps/website/node_modules")


def excluded(relative):
    return (any(part in IGNORED for part in relative.parts)
            or relative in GENERATED
            or relative.name.startswith(".env")
            or relative.suffix in {".pyc", ".pyo", ".tsbuildinfo", ".log"})


def source_paths(root):
    """Only inputs to the app/tests, excluding generated/scratch artifacts."""
    paths = []
    for dirname in ROOT_DIRS:
        directory = root / dirname
        if not directory.is_dir():
            raise ValueError(f"Missing project directory: {directory}")
        for folder, dirs, names in os.walk(directory):
            parent = Path(folder)
            dirs[:] = [d for d in dirs if not excluded((parent / d).relative_to(root))]
            for child in dirs:
                if (parent / child).is_symlink():
                    raise ValueError(f"Unexpected symlink in project inputs: {parent / child}")
            for name in names:
                file = parent / name
                rel = file.relative_to(root)
                if excluded(rel):
                    continue
                if file.is_symlink() or not file.is_file():
                    raise ValueError(f"Unexpected file in project inputs: {file}")
                paths.append(rel)
    return sorted(paths)


def fingerprint(root):
    h = hashlib.sha256()
    for rel in source_paths(root):
        h.update(rel.as_posix().encode() + b"\0")
        h.update(hashlib.sha256((root / rel).read_bytes()).digest())
    return h.hexdigest()


def copy_project(root, workspace):
    """Use independent copies, including installed Node dependencies."""
    for rel in source_paths(root):
        target = workspace / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / rel, target)
    # Node toolchains are not production project inputs, but copy them rather
    # than linking them: Vite/TypeScript can write caches inside node_modules.
    source = root / DEPENDENCIES
    if not source.is_dir():
        raise ValueError("Missing website node_modules. Run npm ci in apps/website first.")
    destination = workspace / DEPENDENCIES
    shutil.copytree(source, destination, symlinks=True, ignore=shutil.ignore_patterns(
        ".cache", ".vite", ".vite-temp", "*.tsbuildinfo"))
    for folder, dirs, names in os.walk(destination, followlinks=False):
        for name in dirs + names:
            path = Path(folder) / name
            if path.is_symlink() and not path.resolve().is_relative_to(destination.resolve()):
                raise ValueError(f"External npm symlink: {path}; reinstall using npm ci.")


def apply_staged_files(stage, workspace, staged):
    # Caller checks path whitelist and production hashes. Recheck the
    # exact bytes before putting them into the test workspace.
    for filename, expected in staged.items():
        relative = Path(filename)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError(f"Unsafe staged file: {filename}")
        content = (stage / relative).read_bytes()
        if hashlib.sha256(content).hexdigest() != expected:
            raise ValueError(f"Staged file changed before verification: {filename}")
        target = workspace / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)


def verify_staged(root, stage, manifest):
    """Run all three checks with copied source + staged catalog and sprites."""
    source_hash = fingerprint(root)
    node = shutil.which("node")
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not node or not npm:
        raise ValueError("Missing Node.js/npm: install Node.js 22 and run npm ci in apps/website.")
    logfile = stage / "verification.log"
    checks = [
        ("python", [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], Path(".")),
        ("showdown_exporter", [node, "tests/test_showdown_export.cjs"], Path(".")),
        ("pwa", [npm, "run", "verify"], Path("apps/website")),
    ]
    completed = []
    with logfile.open("w", encoding="utf-8") as log:
        log.write(f"Testing prepared run {manifest['run_id']} at {manifest['commit']}\n")
        log.flush()
        with tempfile.TemporaryDirectory(prefix="verify-", dir=stage) as tmp:
            workspace = Path(tmp)
            print("  Copying local project and Node dependencies for isolated verification …", flush=True)
            copy_project(root, workspace)
            # Ensure copied sources are exactly those captured before copy.
            if fingerprint(workspace) != source_hash or fingerprint(root) != source_hash:
                raise ValueError("Project inputs changed while preparing verification.")
            apply_staged_files(stage, workspace, manifest["staged"])
            env = dict(os.environ)
            # Do not let an external PYTHONPATH select the production modules.
            env.pop("PYTHONPATH", None)
            for name, command, relative in checks:
                print(f"  Verify {name} …", flush=True)
                log.write("\n=== " + name + " ===\n")
                log.flush()
                outcome = subprocess.run(command, cwd=workspace / relative, env=env,
                                         stdout=log, stderr=subprocess.STDOUT, check=False)
                if outcome.returncode:
                    raise ValueError(f"Verification failed ({name}, exit {outcome.returncode}); see {logfile}")
                completed.append(name)
            # Test processes must not have modified staged data in their copy.
            for filename, expected in manifest["staged"].items():
                if hashlib.sha256((workspace / filename).read_bytes()).hexdigest() != expected:
                    raise ValueError(f"Test changed prepared file: {filename}")
    if fingerprint(root) != source_hash:
        raise ValueError("Project inputs changed during verification; rerun preview.")
    return {"status": "passed", "checks": completed, "source_sha256": source_hash,
            "log": logfile.name, "log_sha256": hashlib.sha256(logfile.read_bytes()).hexdigest()}
