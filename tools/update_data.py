"""Cordy's Lab update coordinator v4 (step 8).

Preview the complete offline catalog from one Showdown snapshot; publish only
the exact successful preview. No application runtime dependency on Showdown.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import uuid

if __package__:
    from . import (import_pokemon_v2 as pokemon, import_abilities as abilities,
                   import_moves as moves, import_regulations as regulations,
                   import_items as items, import_learnset as learnsets,
                   import_usage_stats as usage, showdown_data, data_change_report, check_calculator_mechanics as calculator_review,
                   update_thumbnails, verify_data_update)
else:
    import import_pokemon_v2 as pokemon
    import import_abilities as abilities
    import import_moves as moves
    import import_regulations as regulations
    import import_items as items
    import import_learnset as learnsets
    import import_usage_stats as usage
    import showdown_data
    import data_change_report
    import check_calculator_mechanics as calculator_review
    import update_thumbnails
    import verify_data_update

ROOT = Path(__file__).resolve().parents[1]
FILES = tuple(f"data/{name}.json" for name in
              ("pokemon_v2", "abilities", "moves", "regulations", "items", "learnsets", "usage_stats"))
SPRITES = "assets/sprites/home"
MANIFEST_VERSION = 1


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        handle.write(content)
    try:
        if path.exists():
            temp.chmod(path.stat().st_mode & 0o777)
        else:
            temp.chmod(0o644)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def write_json(path, value):
    atomic_write(path, (json.dumps(value, ensure_ascii=False, indent=4) + "\n").encode("utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def cache(root):
    return root / ".cache" / "data-update"


@contextmanager
def locked(root):
    directory = cache(root)
    directory.mkdir(parents=True, exist_ok=True)
    lock = directory / "lock"
    try:
        lock.mkdir()
    except FileExistsError as error:
        raise ValueError(f"Another update is running. If no updater is running, remove {lock}") from error
    try:
        yield
    finally:
        lock.rmdir()


def checked_path(root, filename):
    # Only the seven catalog files and new HOME/list PNG files may be published.
    if filename not in FILES and not re.fullmatch(
            r"assets/sprites/(?:home/(?:normal|shiny)|list/normal)/[a-zA-Z0-9_-]+\.png", filename):
        raise ValueError(f"Unexpected update path: {filename}")
    path = root / filename
    if not path.resolve().is_relative_to(root.resolve()) or path.is_symlink():
        raise ValueError(f"Unsafe update path: {filename}")
    return path


def stable_ids(before, after, id_field, label):
    new = {record[id_field]: record["api_name"] for record in after}
    if len(new) != len(after):
        raise ValueError(f"Duplicate {label} IDs")
    if any(new.get(record[id_field]) != record["api_name"] for record in before):
        raise ValueError(f"Existing {label} identity removed or changed")


def validate_catalogs(stage, root, commit):
    """Cross-file checks in addition to each importer's own validations."""
    def catalog(name):
        return read(stage / "data" / (name + ".json"))
    def baseline(name):
        return read(root / "data" / (name + ".json"))
    mons = catalog("pokemon_v2")
    forms = [f for s in mons for f in s["forms"]]
    form_ids = {f["pokemon_id"] for f in forms}
    pokemon.validate_pokemon_data(mons)
    stable_ids([f for s in baseline("pokemon_v2") for f in s["forms"]], forms,
               "pokemon_id", "Pokémon")
    ab, mv, it, ls, regs = (catalog(n) for n in
                           ("abilities", "moves", "items", "learnsets", "regulations"))
    for name, result, key in (("abilities", ab, "ability_id"), ("moves", mv, "move_id"),
                              ("items", it, "item_id")):
        stable_ids(baseline(name), result, key, name)
    if any(record["source"].get("showdown_commit") != commit for record in ab + it):
        raise ValueError("Mixed ability or item snapshot commits")
    ab_by_name = {a["api_name"]: a for a in ab}
    for form in forms:
        for reference in form["abilities"]:
            target = ab_by_name.get(reference["api_name"])
            if not target or any(reference[k] != target[k] for k in ("name_en", "name_de")):
                raise ValueError(f"Invalid ability reference for {form['api_name']}: {reference['api_name']}")
    reg_ids = {r["id"] for r in regs["regulations"]}
    legal = set().union(*(set(r["pokemon_ids"]) for r in regs["regulations"]))
    if (regs["source"]["commit"] != commit or regs["current_regulation_id"] not in reg_ids
            or not legal <= form_ids):
        raise ValueError("Invalid regulation source or Pokémon references")
    items.validate_items(it, reg_ids)
    moves.validate_moves(mv)
    current_moves = {m["move_id"] for m in mv if m["values_source"] == "champions"}
    if any(m["source"].get("commit") != commit for m in mv if m["move_id"] in current_moves):
        raise ValueError("Mixed Champions move commits")
    move_ids = {m["move_id"] for m in mv}
    if len(ls) != len(forms) or {r["pokemon_id"] for r in ls} != form_ids:
        raise ValueError("Learnsets do not cover the full Pokémon catalog")
    for record in ls:
        if not set(record["move_ids"]) <= move_ids:
            raise ValueError(f"Unknown move for {record['api_name']}")
        if record["pokemon_id"] in legal and (
                record["learnset_source"] != "champions" or record["is_fallback"]
                or not set(record["move_ids"]) <= current_moves
                or record["source"]["version"] != "git-" + commit):
            raise ValueError(f"Invalid current Champions movepool for {record['api_name']}")
    return {"pokemon_forms": len(forms), "abilities": len(ab), "moves": len(mv),
            "items": len(it), "regulations": len(reg_ids), "legal_forms_across_regulations": len(legal),
            "learnsets": len(ls), "current_regulation": regs["current_regulation_id"]}


def preview(root=ROOT, *, ref=None, snapshot_path=None, discover_new=False,
            refresh_missing_sprites=False, include_usage=False, verify=False):
    root = root.resolve()
    with locked(root):
        directory = cache(root)
        manifest_path = directory / "update_report.json"
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
        stage = directory / "runs" / run_id
        reports = stage / "reports"
        manifest = {"schema_version": MANIFEST_VERSION, "run_id": run_id, "status": "building",
                    "steps": [], "warnings": [], "base": {}, "staged": {}}
        # Replace any prior candidate immediately, including when snapshot loading fails.
        write_json(manifest_path, manifest)
        try:
            def begin(name):
                manifest["active_step"] = name
                write_json(manifest_path, manifest)
                print(f"  {name} …", flush=True)

            def done(name):
                manifest["steps"].append(name)
                write_json(manifest_path, manifest)

            baseline_catalogs = {}
            for filename in FILES:
                source = checked_path(root, filename)
                content = source.read_bytes()
                manifest["base"][filename] = hashlib.sha256(content).hexdigest()
                baseline_catalogs[Path(filename).stem] = json.loads(content)
                atomic_write(stage / filename, content)
            begin("snapshot")
            snapshot = read(snapshot_path) if snapshot_path else showdown_data.load_snapshot(ref or "master")
            commit = snapshot["commit"]
            showdown_data.validate_snapshot(snapshot, commit)
            showdown_data.resolved_learnset_sources(snapshot)
            showdown_data.regulation_sources(snapshot)
            manifest["commit"] = commit
            done("snapshot")

            begin("pokemon")
            pfile = stage / FILES[0]
            previous = read(pfile)
            catalog, report = pokemon.migrate_catalog(previous, snapshot)
            if discover_new:
                catalog = pokemon.discover_new_forms(catalog, snapshot, report, output_root=stage)
            else:
                report["new_forms_pending"] = [c for c in report["unrepresented_showdown_forms"]
                                               if not c["baseline_omission"] and not c["placeholder"]]
            if refresh_missing_sprites:
                pokemon.refresh_missing_sprites(catalog, report, output_root=stage, existing_root=root)
            write_json(reports / "pokemon_import_report.json", report)
            if any(report.get(k) for k in ("unmatched", "new_forms_pending", "new_forms_unresolved")):
                raise ValueError("Unresolved Pokémon forms. Review the Pokémon report; try --discover-new for new forms.")
            if catalog != previous:
                write_json(pfile, catalog)
            done("pokemon")

            for name, importer in (("abilities", abilities.import_abilities), ("moves", moves.import_moves),
                                   ("regulations", regulations.import_regulations), ("items", items.import_items),
                                   ("learnsets", learnsets.import_learnsets)):
                begin(name)
                importer(snapshot, apply=True, data_directory=stage / "data", cache_directory=reports / name)
                done(name)

            begin("usage")
            if include_usage:
                try:
                    usage.import_usage_stats(stage / "data")
                    done("usage")
                except FileNotFoundError as error:
                    manifest["warnings"].append(f"Usage unchanged: {error}")
            else:
                manifest["warnings"].append("Usage refresh skipped (optional --usage).")
            stats = read(stage / "data/usage_stats.json")
            current = read(stage / "data/regulations.json")["current_regulation_id"]
            if current not in stats.get("formats", {}):
                manifest["warnings"].append(f"No usage dataset for {current}; previous datasets retained.")
            elif stats.get("current_regulation_id") != current:
                manifest["warnings"].append("Usage metadata points to an earlier regulation; not relabelled.")

            begin("thumbnails")
            manifest["new_list_sprites"] = update_thumbnails.prepare_thumbnails(root, stage)
            done("thumbnails")
            begin("validation")
            manifest["counts"] = validate_catalogs(stage, root, commit)
            # New sprites only. No overwrite of existing HOME assets.
            staged_sprites = list((stage / SPRITES).rglob("*.png")) + list(
                (stage / "assets/sprites/list/normal").glob("*.png"))
            for path in sorted(staged_sprites):
                filename = path.relative_to(stage).as_posix()
                target = checked_path(root, filename)
                if target.exists():
                    if digest(path) != digest(target):
                        raise ValueError(f"Refusing to overwrite existing sprite: {filename}")
                    continue
                if not path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"):
                    raise ValueError(f"Downloaded sprite is not a PNG: {filename}")
                manifest["base"][filename] = None
            # Report unavailable HOME images for newly discovered forms as well.
            added = {r["api_name"] for r in report.get("new_forms_added", [])}
            if added and any(not f["sprites"].get(k)
                             for species in catalog for f in species["forms"]
                             if f["api_name"] in added for k in ("home", "home_shiny")):
                manifest["warnings"].append("Some new forms lack HOME sprites upstream.")
            if report.get("sprite_missing"):
                manifest["warnings"].append("Some HOME sprites unavailable; inspect Pokémon report.")
            staged_catalogs = {}
            for filename, original in manifest["base"].items():
                if digest(checked_path(root, filename)) != original:
                    raise ValueError(f"Production changed during preview: {filename}")
                result = digest(checked_path(stage, filename))
                if result is None:
                    raise ValueError(f"Missing staged file: {filename}")
                if filename in FILES:
                    staged_content = checked_path(stage, filename).read_bytes()
                    if hashlib.sha256(staged_content).hexdigest() != result:
                        raise ValueError(f"Staged file changed during preview: {filename}")
                    staged_catalogs[Path(filename).stem] = json.loads(staged_content)
                manifest["staged"][filename] = result
            manifest["changed_files"] = [f for f in manifest["base"]
                                         if manifest["base"][f] != manifest["staged"][f]]
            done("validation")
            begin("change_report")
            changes = data_change_report.build_report(
                baseline_catalogs, staged_catalogs, commit=commit, run_id=run_id,
                changed_files=manifest["changed_files"], warnings=manifest["warnings"])
            write_json(stage / "change_report.json", changes)
            atomic_write(stage / "change_report.md", data_change_report.render_markdown(changes).encode("utf-8"))
            manifest["change_summary"] = data_change_report.summary(changes)
            manifest["change_report"] = {"markdown": "change_report.md", "json": "change_report.json",
                                         "sha256": {name: digest(stage / name) for name in
                                                    ("change_report.md", "change_report.json")}}
            done("change_report")
            begin("calculator_review")
            baseline_path = root / calculator_review.BASELINE_FILE
            baseline_bytes = baseline_path.read_bytes()
            baseline_hash = hashlib.sha256(baseline_bytes).hexdigest()
            review = calculator_review.build_review(
                staged_catalogs, json.loads(baseline_bytes), calculator_review.code_locations(root))
            write_json(stage / "calculator_review.json", review)
            atomic_write(stage / "calculator_review.md", calculator_review.markdown(review).encode("utf-8"))
            manifest["calculator_review"] = {
                "baseline_sha256": baseline_hash,
                "pending_count": review["pending_count"],
                "champions_pending_count": review["champions_pending_count"],
                "sha256": {name: digest(stage / name) for name in
                           ("calculator_review.md", "calculator_review.json")},
            }
            if digest(baseline_path) != baseline_hash:
                raise ValueError("Calculator review baseline changed while preparing preview.")
            if review["champions_pending_count"]:
                manifest["warnings"].append(
                    f"{review['champions_pending_count']} Champions calculator mechanics need review. "
                    "Inspect calculator_review.md; --apply requires explicit --allow-calculator-review.")
            done("calculator_review")
            if verify:
                begin("verification")
                manifest["verification"] = verify_data_update.verify_staged(root, stage, manifest)
                # Revalidate base and candidate after the isolated test.
                for filename, original in manifest["base"].items():
                    if digest(checked_path(root, filename)) != original or digest(
                            checked_path(stage, filename)) != manifest["staged"][filename]:
                        raise ValueError(f"Candidate changed during verification: {filename}")
                if digest(baseline_path) != baseline_hash:
                    raise ValueError("Calculator review baseline changed during verification.")
                done("verification")
            manifest["status"] = "ready"
            manifest.pop("active_step", None)
            write_json(manifest_path, manifest)
            return manifest
        except BaseException as error:
            manifest["status"] = "blocked"
            manifest["error"] = str(error)
            write_json(manifest_path, manifest)
            raise


def apply_preview(root=ROOT, *, allow_calculator_review=False, require_verified=False):
    root = root.resolve()
    with locked(root):
        directory = cache(root)
        manifest_path = directory / "update_report.json"
        if not manifest_path.is_file():
            raise ValueError("No preview yet. Run tools/update_data.py first.")
        manifest = read(manifest_path)
        if manifest.get("schema_version") != MANIFEST_VERSION or manifest.get("status") != "ready":
            raise ValueError("No applicable successful preview. Run the preview again.")
        run_id = manifest["run_id"]
        if not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}", run_id):
            raise ValueError("Invalid preview run ID")
        stage = directory / "runs" / run_id
        # Legacy step-5 previews have no change report. New previews bind
        # both review artifacts to the same candidate as the staged data.
        if "change_report" in manifest:
            report_hashes = manifest["change_report"].get("sha256", {})
            if set(report_hashes) != {"change_report.md", "change_report.json"} or any(
                    digest(stage / name) != checksum for name, checksum in report_hashes.items()):
                raise ValueError("Change report changed or is missing; rerun preview.")
        # A step-7 preview is required: old previews do not include the
        # persistent review evidence.
        review = manifest.get("calculator_review")
        if not isinstance(review, dict):
            raise ValueError("Preview lacks calculator review; rerun the preview with step 7.")
        if digest(root / calculator_review.BASELINE_FILE) != review.get("baseline_sha256"):
            raise ValueError("Calculator review baseline changed; rerun preview.")
        hashes = review.get("sha256", {})
        if set(hashes) != {"calculator_review.md", "calculator_review.json"} or any(
                digest(stage / name) != checksum for name, checksum in hashes.items()):
            raise ValueError("Calculator review report changed or is missing; rerun preview.")
        if review["champions_pending_count"] and not allow_calculator_review:
            raise ValueError("Champions calculator mechanics need review. Inspect calculator_review.md; "
                             "use --apply --allow-calculator-review only to knowingly publish pending changes.")
        verification = manifest.get("verification")
        if require_verified and not verification:
            raise ValueError("No verified candidate; run preview with --verify.")
        if verification:
            if (verification.get("status") != "passed"
                    or verification.get("checks") != ["python", "showdown_exporter", "pwa"]
                    or digest(stage / "verification.log") != verification.get("log_sha256")
                    or verify_data_update.fingerprint(root) != verification.get("source_sha256")):
                raise ValueError("Verification evidence or project inputs changed; rerun preview with --verify.")
        base, staged = manifest["base"], manifest["staged"]
        if set(base) != set(staged) or not set(FILES) <= set(base):
            raise ValueError("Incomplete preview manifest")
        changed = [f for f in base if base[f] != staged[f]]
        if changed != manifest["changed_files"]:
            raise ValueError("Invalid changed-file list")
        # Freeze the exact bytes that passed validation; reject all stale inputs.
        contents, originals = {}, {}
        for filename in base:
            target = checked_path(root, filename)
            source = checked_path(stage, filename)
            if digest(target) != base[filename]:
                raise ValueError(f"Production changed since preview: {filename}; rerun preview.")
            content = source.read_bytes()
            if hashlib.sha256(content).hexdigest() != staged[filename]:
                raise ValueError(f"Preview changed: {filename}; rerun preview.")
            if filename in changed:
                originals[filename] = target.read_bytes() if target.exists() else None
                if (hashlib.sha256(originals[filename]).hexdigest()
                        if originals[filename] is not None else None) != base[filename]:
                    raise ValueError(f"Production changed: {filename}")
                contents[filename] = content
        backup = stage / "backup"
        for filename, content in originals.items():
            if content is not None:
                atomic_write(backup / filename, content)
        # Recheck after backup creation, immediately before publication.
        if any(digest(checked_path(root, f)) != base[f] for f in base):
            raise ValueError("Production changed during apply; rerun preview.")
        manifest["status"] = "applying"
        write_json(manifest_path, manifest)
        written = []
        try:
            for filename in changed:
                atomic_write(checked_path(root, filename), contents[filename])
                written.append(filename)
            manifest["status"] = "applied"
            write_json(manifest_path, manifest)
        except BaseException as error:
            # Individual file replacements are atomic; roll back completed
            # replacements on ordinary failures. Backups also survive crashes.
            failures = []
            for filename in reversed(written):
                try:
                    target = checked_path(root, filename)
                    if originals[filename] is None:
                        target.unlink()
                    else:
                        atomic_write(target, originals[filename])
                except Exception as rollback_error:
                    failures.append(f"{filename}: {rollback_error}")
            manifest["status"] = "rollback_failed" if failures else "blocked"
            manifest["error"] = str(error)
            manifest["rollback_errors"] = failures
            write_json(manifest_path, manifest)
            raise
        return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--ref", help="Showdown Git ref (default: master)")
    source.add_argument("--snapshot", type=Path, help="Local complete step-4 snapshot; no Showdown network")
    parser.add_argument("--discover-new", action="store_true", help="Resolve new Pokémon forms via PokéAPI")
    parser.add_argument("--refresh-missing-sprites", action="store_true", help="Fetch absent HOME PNGs via PokéAPI")
    parser.add_argument("--usage", action="store_true", help="Also try Smogon usage statistics")
    parser.add_argument("--verify", action="store_true",
                        help="Also test the preview in an isolated copy: Python, exporter, PWA build")
    parser.add_argument("--apply", action="store_true", help="Publish the exact last successful preview")
    parser.add_argument("--require-verified", action="store_true",
                        help="With --apply only: require a successfully verified candidate")
    parser.add_argument("--allow-calculator-review", action="store_true",
                        help="With --apply only: knowingly publish pending Champions mechanics; does not accept review")
    args = parser.parse_args()
    if args.apply and (args.ref or args.snapshot or args.discover_new or args.refresh_missing_sprites or args.usage or args.verify):
        parser.error("--apply publishes a preview and cannot be combined with preview options")
    if (args.allow_calculator_review or args.require_verified) and not args.apply:
        parser.error("--allow-calculator-review and --require-verified are only valid with --apply")
    try:
        result = (apply_preview(allow_calculator_review=args.allow_calculator_review,
                                require_verified=args.require_verified) if args.apply else
                  preview(ref=args.ref, snapshot_path=args.snapshot,
                          discover_new=args.discover_new, refresh_missing_sprites=args.refresh_missing_sprites,
                          include_usage=args.usage, verify=args.verify))
    except Exception as error:
        parser.exit(1, f"Update stopped: {error}\nReport: {cache(ROOT) / 'update_report.json'}\n")
    print(json.dumps({k: result[k] for k in ("status", "commit", "counts", "changed_files", "warnings")},
                     ensure_ascii=False, indent=2))
    print("Report:", cache(ROOT) / "update_report.json")
    run_directory = cache(ROOT) / "runs" / result["run_id"]
    print("Run directory:", run_directory)
    if "change_summary" in result:
        for name, counts in result["change_summary"]["counts"].items():
            print(f"  {data_change_report.SECTIONS[name]}: +{counts['added']} / -{counts['removed']} / "
                  f"{counts['modified']} changed / {counts['metadata_only']} metadata-only "
                  f"({counts['mechanics']} mechanics, {counts['review']} review)")
        print("Change report (Markdown):", run_directory / "change_report.md")
        print("Change report (JSON):", run_directory / "change_report.json")
    if "calculator_review" in result:
        review = result["calculator_review"]
        print(f"Calculator review: {review['pending_count']} pending "
              f"({review['champions_pending_count']} Champions)")
        print("Calculator review (Markdown):", run_directory / "calculator_review.md")
        print("Calculator review (JSON):", run_directory / "calculator_review.json")
    if result.get("verification"):
        print("Isolated verification: passed")
        print("Verification log:", run_directory / "verification.log")
    if result.get("new_list_sprites"):
        print(f"New compact list sprites: {len(result['new_list_sprites'])}")
    if not args.apply:
        if result.get("calculator_review", {}).get("champions_pending_count"):
            print("Production unchanged. Inspect the mechanic review before publishing.")
        else:
            print("Production unchanged. Review the report, then run: python3 tools/update_data.py --apply")


if __name__ == "__main__":
    main()
