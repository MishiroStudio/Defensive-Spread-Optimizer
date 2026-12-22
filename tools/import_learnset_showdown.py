"""Cordy's Lab — snapshot-based learnset migration, step 3e (version 1)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile

if __package__:
    from . import import_learnset as catalog
    from .showdown_data import resolved_learnset_sources, validate_snapshot
else:
    import import_learnset as catalog
    from showdown_data import resolved_learnset_sources, validate_snapshot

CACHE = catalog.PROJECT_DIRECTORY / ".cache" / "learnset-migration" / "step3e"


def regulation_scope(regulations: dict, forms: list[dict]) -> tuple[str, set[int], set[int], dict[str, int]]:
    """Use the union of supported regulations, not only the active format.

    This is solely a movepool-source decision. No regulation membership is
    edited, and a Pokémon is not made legal in another format by its movepool.
    """
    if not isinstance(regulations, dict):
        raise ValueError("Invalid regulation catalog")
    current = regulations.get("current_regulation_id")
    entries = regulations.get("regulations")
    if not isinstance(current, str) or not isinstance(entries, list) or not entries:
        raise ValueError("Missing current regulation or regulation entries")
    known_ids = {form["pokemon_id"] for form in forms}
    legal_by_reg = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Invalid regulation entry")
        key, mod = entry.get("id"), entry.get("mod")
        ids = entry.get("pokemon_ids")
        if (not isinstance(key, str) or not key or key in legal_by_reg
                or not isinstance(mod, str) or not mod.startswith("champions")
                or not isinstance(ids, list) or not ids
                or any(type(i) is not int or i <= 0 for i in ids)
                or len(ids) != len(set(ids))):
            raise ValueError(f"Invalid/duplicate Champions regulation: {key}")
        missing = set(ids) - known_ids
        if missing:
            raise ValueError(f"{key} references missing Pokémon IDs: {sorted(missing)}")
        legal_by_reg[key] = set(ids)
    if current not in legal_by_reg:
        raise ValueError(f"Current regulation {current!r} is missing")
    union = set().union(*legal_by_reg.values())
    return current, legal_by_reg[current], union, {key: len(ids) for key, ids in legal_by_reg.items()}


def move_index(moves: list[dict], snapshot: dict) -> dict[int, str]:
    """Check that the current Champions catalog comes from this same commit.

    Fallback games' values may come from earlier imports, but every selected
    learnset move must match the stable ID AND slug of the offline catalog.
    """
    if not isinstance(moves, list) or not moves:
        raise ValueError("Missing/empty moves.json")
    by_id, by_name = {}, {}
    for move in moves:
        number, name = move.get("move_id"), move.get("api_name")
        if (type(number) is not int or number <= 0 or number in by_id
                or not isinstance(name, str) or not name or name in by_name):
            raise ValueError(f"Invalid/duplicate move identity: {name}/{number}")
        by_id[number], by_name[name] = name, move
    active = {}
    for key, entry in snapshot["tables"]["Moves"].items():
        raw = entry["data"]
        number = raw.get("num")
        if raw.get("isNonstandard") or type(number) is not int or number <= 0 or number == 1000:
            continue
        active[key] = number
        move = by_name.get(key, {})
        source = move.get("source", {})
        if (move.get("move_id") != number or move.get("values_source") != "champions"
                or source.get("mod") != "champions" or source.get("commit") != snapshot["commit"]):
            raise ValueError(
                f"Champions move catalog differs from snapshot at {key}. "
                f"Run tools/import_moves.py --ref {snapshot['commit']} --apply first."
            )
    if not active:
        raise ValueError("Snapshot has no current Champions moves")
    outdated = sorted(name for name, move in by_name.items()
                      if move.get("values_source") == "champions" and name not in active)
    if outdated:
        raise ValueError(f"Move catalog contains stale Champions entries: {outdated}")
    return by_id


def migrate_catalog(forms: list[dict], moves: list[dict], regulations: dict,
                    previous: list[dict], snapshot: dict) -> tuple[list[dict], dict]:
    commit = snapshot["commit"]
    validate_snapshot(snapshot, commit)
    sources = resolved_learnset_sources(snapshot)
    current, current_ids, champions_ids, reg_counts = regulation_scope(regulations, forms)
    index = move_index(moves, snapshot)
    if not isinstance(previous, list) or not previous:
        raise ValueError("Missing/empty previous learnsets.json")
    previous_by_id = {entry["pokemon_id"]: entry for entry in previous}
    if len(previous_by_id) != len(previous):
        raise ValueError("Duplicate Pokémon ID in previous learnsets")

    result, source_counts, inherited, mechanical = catalog.build_learnsets(
        forms, sources, index, "git-" + commit, champions_ids,
    )
    # Confirm that every Champions move is available in the CURRENT Dex and
    # not accidentally reintroduced via a fallback game's learnset.
    current_move_ids = {move["move_id"] for move in moves if move.get("values_source") == "champions"}
    for record in result:
        if record["learnset_source"] == "champions":
            illegal = set(record["move_ids"]) - current_move_ids
            if illegal:
                raise ValueError(f"{record['api_name']}: non-Champions move IDs in resolved pool: {sorted(illegal)}")
    changes = []
    for record in result:
        old = previous_by_id.get(record["pokemon_id"], {})
        before = set(old.get("move_ids", []))
        after = set(record["move_ids"])
        if before != after or old.get("learnset_source") != record["learnset_source"] or not old:
            changes.append({
                "pokemon_id": record["pokemon_id"], "api_name": record["api_name"],
                "source_before": old.get("learnset_source"), "source_after": record["learnset_source"],
                "added_moves": [{"move_id": i, "api_name": index.get(i)} for i in sorted(after - before)],
                "removed_moves": [{"move_id": i, "api_name": index.get(i)} for i in sorted(before - after)],
            })
    result_ids = {record["pokemon_id"] for record in result}
    report = {
        "snapshot_commit": commit, "current_regulation_id": current,
        "regulation_form_counts": reg_counts, "current_regulation_forms": len(current_ids),
        "champions_forms_across_regulations": len(champions_ids),
        "historical_only_champions_forms": len(champions_ids - current_ids),
        "forms": len(result),
        "move_links": sum(len(record["move_ids"]) for record in result),
        "previous_move_links": sum(len(record["move_ids"]) for record in previous),
        "source_counts": dict(source_counts), "inherited_form_matches": inherited,
        "mechanical_form_matches": mechanical,
        "changed_movepools": sum(bool(c["added_moves"] or c["removed_moves"]) for c in changes),
        "forms_with_source_or_movepool_changes": len(changes),
        "new_forms": sorted(result_ids - previous_by_id.keys()),
        "removed_forms": sorted(previous_by_id.keys() - result_ids),
        "forms_without_learnsets": [r["api_name"] for r in result if r["learnset_source"] is None],
        "blockers": [], "changes": changes,
    }
    return result, report


def json_bytes(data: object) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=4) + "\n").encode("utf-8")


def atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="wb", dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        handle.write(content)
    try:
        if path.exists():
            temp.chmod(path.stat().st_mode & 0o777)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def import_learnsets(snapshot: dict, *, apply: bool = False,
                     data_directory: Path = catalog.DATA_DIRECTORY,
                     cache_directory: Path = CACHE) -> tuple[list[dict], dict]:
    files = {key: data_directory / f"{key}.json" for key in ("pokemon_v2", "moves", "regulations", "learnsets")}
    original = {key: path.read_bytes() for key, path in files.items()}
    report_path = cache_directory / "learnsets_import_report.json"
    try:
        forms = catalog.load_pokemon_forms(files["pokemon_v2"])
        old = json.loads(original["learnsets"])
        result, report = migrate_catalog(forms, json.loads(original["moves"]), json.loads(original["regulations"]),
                                         old, snapshot)
        if any(path.read_bytes() != original[key] for key, path in files.items()):
            raise ValueError("Input data changed during import; rerun preview")
    except (ValueError, KeyError, TypeError) as error:
        atomic_write(report_path, json_bytes({"snapshot_commit": snapshot.get("commit"), "blockers": [str(error)]}))
        raise ValueError(f"Learnset import blocked: {error}\nReport: {report_path}") from error

    atomic_write(cache_directory / "learnsets_preview.json", json_bytes(result))
    atomic_write(report_path, json_bytes(report))
    if apply:
        if any(path.read_bytes() != original[key] for key, path in files.items()):
            raise ValueError("Input data changed during import; rerun preview")
        backup = cache_directory / "learnsets.json.before-step3e"
        if not backup.exists():
            atomic_write(backup, original["learnsets"])
        if result != old:
            atomic_write(files["learnsets"], json_bytes(result))
    return result, report
