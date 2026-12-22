"""Cordy's Lab — runtime regulation/legality migration, step 4 (version 1)."""
from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile

if __package__:
    from . import import_regulations as legacy
    from .showdown_data import regulation_sources, validate_snapshot
    from .import_items import validate_items
else:
    import import_regulations as legacy
    from showdown_data import regulation_sources, validate_snapshot
    from import_items import validate_items

CACHE = legacy.PROJECT_ROOT / ".cache" / "regulation-migration" / "step4"

# These exact alternate appearances/battle forms are already represented by
# one local form. Never use a blanket 'same national dex' exemption for
# unknown regional formes, Megas, or future releases.
REPRESENTED_VARIANTS = {
    **{f"alcremie{suffix}": "alcremie" for suffix in (
        "caramelswirl", "lemoncream", "matchacream", "mintcream", "rainbowswirl", "rubycream", "rubyswirl")},
    **{f"vivillon{suffix}": "vivillon" for suffix in (
        "archipelago", "continental", "elegant", "fancy", "garden", "highplains", "icysnow",
        "jungle", "marine", "modern", "monsoon", "ocean", "pokeball", "polar",
        "river", "sandstorm", "savanna", "sun", "tundra")},
    "mausholdfour": "maushold-family-of-four", "maushold": "maushold-family-of-four",
    "meowsticfmega": "meowstic-male-mega",
    "mimikyubusted": "mimikyu-disguised", "morpekohangry": "morpeko-full-belly",
    "polteageistantique": "polteageist", "sinistchamasterpiece": "sinistcha",
}


def format_groups(section: dict) -> tuple[str, dict[str, dict]]:
    """One stable regulation ID per code; prefer regular over Bo3.

    If a code returns in a later year, preserve its local ID; for the active
    code use the alias's year. Other duplicate years are resolved to the
    newest announced year. The two formats of that year must agree on legality.
    """
    by_code: dict[str, list[dict]] = {}
    formats = section["formats"]
    active = next(f for f in formats if f["id"] == section["current_format_id"])
    current = "reg-" + active["code"].lower()
    for f in formats:
        by_code.setdefault("reg-" + f["code"].lower(), []).append(f)
    result = {}
    for key, variants in by_code.items():
        year = active["year"] if key == current else max(f["year"] for f in variants)
        candidates = [f for f in variants if f["year"] == year]
        candidates.sort(key=lambda f: (f["is_bo3"], f["id"]))
        primary = candidates[0]
        if len([f for f in candidates if not f["is_bo3"]]) > 1:
            raise ValueError(f"Ambiguous standard formats for {key}")
        for other in candidates[1:]:
            if primary["mod"] != other["mod"] or any(
                {(r["id"], r["num"]) for r in primary[pool] if r["legal"]}
                != {(r["id"], r["num"]) for r in other[pool] if r["legal"]}
                for pool in ("pokemon", "items")
            ):
                raise ValueError(f"{key}: standard/Bo3 legality differs; review before merging")
        result[key] = primary
    return current, result


def map_pokemon(forms: list[dict], pool: list[dict]) -> tuple[list[int], list[str], list[dict]]:
    known = {value["id"]: value for value in pool}
    legal = {key for key, value in known.items() if value["legal"]}
    mapped = {}
    for form in forms:
        for key in legacy.form_showdown_candidates(form):
            value = known.get(key)
            if value and value["num"] == form["national_dex"]:
                mapped[form["pokemon_id"]] = key
                break
    ids = {number for number, key in mapped.items() if key in legal}
    by_name = {form["api_name"]: form for form in forms}
    omitted, represented = [], []
    for key in sorted(legal - set(mapped.values())):
        representative = by_name.get(REPRESENTED_VARIANTS.get(key))
        if (representative and representative["pokemon_id"] in ids
                and representative["national_dex"] == known[key]["num"]):
            represented.append({"showdown_id": key, "local_api_name": representative["api_name"]})
        else:
            omitted.append(key)
    return sorted(ids), omitted, represented


def validate_previous(existing: dict, forms: list[dict], items: list[dict]) -> dict[str, dict]:
    if not isinstance(existing, dict) or not isinstance(existing.get("regulations"), list) or not existing["regulations"]:
        raise ValueError("Missing or empty existing regulation catalog")
    pokemon_ids = {f["pokemon_id"] for f in forms}
    if not pokemon_ids or len(pokemon_ids) != len(forms):
        raise ValueError("Missing or duplicate Pokémon IDs")
    previous = {}
    for record in existing["regulations"]:
        key, ids = record.get("id"), record.get("pokemon_ids")
        if (not isinstance(key, str) or not key or key in previous
                or not isinstance(ids, list) or not ids or any(type(i) is not int for i in ids)
                or len(ids) != len(set(ids)) or not set(ids) <= pokemon_ids):
            raise ValueError(f"Invalid previous regulation: {key}")
        previous[key] = record
    if existing.get("current_regulation_id") not in previous:
        raise ValueError("Previous current regulation missing")
    if not isinstance(items, list) or not items:
        raise ValueError("Missing item catalog")
    if len({item["showdown_id"] for item in items}) != len(items) or len({item["item_id"] for item in items}) != len(items):
        raise ValueError("Duplicate item identity")
    for item in items:
        if not set(item["legal_in_regulations"]) <= previous.keys():
            raise ValueError(f"Unknown previous regulation for {item['api_name']}")
    return previous


def migrate_catalog(forms: list[dict], items: list[dict], existing: dict, snapshot: dict) -> tuple[dict, list[dict], dict]:
    commit = snapshot["commit"]
    validate_snapshot(snapshot, commit)
    section = regulation_sources(snapshot)
    current, discovered = format_groups(section)
    previous = validate_previous(existing, forms, items)
    by_item = {item["showdown_id"]: item for item in items}
    by_pokemon = {f["pokemon_id"]: f["api_name"] for f in forms}
    previous_item_pools = {
        key: {item["showdown_id"] for item in items if key in item["legal_in_regulations"]}
        for key in previous
    }
    records, refreshed, preserved, pools, represented, blockers, deferred = {}, [], [], {}, {}, [], []
    current_mod = discovered[current]["mod"]

    for key, source in discovered.items():
        # A historical format that shares the mutable live mod is not a
        # trustworthy old availability snapshot. Keep the archived local list
        # instead. A separately frozen mod can be refreshed from its own rules.
        if key != current and source["mod"] in {"champions", current_mod}:
            if key not in previous:
                # Could also be an announced upcoming format. It is discovered
                # but not assigned a historical pool until it becomes active or
                # has its own frozen mod.
                deferred.append(key)
            continue
        pokemon_ids, missing, variants = map_pokemon(forms, source["pokemon"])
        represented[key] = variants
        if missing:
            blockers.append(f"{key}: uncatalogued legal Pokémon forms: {', '.join(missing)}")
        if not pokemon_ids:
            blockers.append(f"{key}: empty mapped Pokémon pool")
        legal_item_ids = set()
        for value in source["items"]:
            if not value["legal"]:
                continue
            item = by_item.get(value["id"])
            if item is None:
                blockers.append(f"{key}: missing legal item {value['id']}; add catalog identity and mechanics")
                continue
            if item.get("showdown_num") != value["num"]:
                blockers.append(f"{key}: Showdown item number mismatch for {value['id']}")
                continue
            legal_item_ids.add(value["id"])
            if item.get("mechanics", {}).get("status") != "structured":
                blockers.append(f"{key}: legal item {value['id']} needs structured mechanics")
        if not legal_item_ids:
            blockers.append(f"{key}: empty mapped item pool")
        records[key] = {
            **deepcopy(previous.get(key, {})),
            "id": key, "name": "Regulation " + source["code"], "format_name": source["name"],
            "format_id": source["id"], "year": source["year"], "code": source["code"],
            "mod": source["mod"], "status": "current" if key == current else "expired",
            "showdown_commit": commit, "pokemon_ids": pokemon_ids,
        }
        pools[key] = legal_item_ids
        refreshed.append(key)

    for key, record in previous.items():
        if key in records:
            continue
        archived = deepcopy(record)
        archived["status"] = "expired"
        records[key] = archived
        pools[key] = set(previous_item_pools[key])
        preserved.append(key)
    if current not in records:
        raise ValueError("Current regulation could not be resolved")
    others = sorted((key for key in records if key != current),
                    key=lambda key: (records[key].get("year", 0), records[key].get("code", key)), reverse=True)
    ordered = [current, *others]

    updated = []
    for item in items:
        value = deepcopy(item)
        key = item["showdown_id"]
        membership = [reg for reg in ordered if key in pools[reg]]
        # Preserve the historical relative order of unchanged membership lists
        # to avoid irrelevant JSON churn. Newly legal IDs follow regulation order.
        old_membership = item["legal_in_regulations"]
        value["legal_in_regulations"] = [reg for reg in old_membership if reg in membership] + [
            reg for reg in membership if reg not in old_membership]
        if not value["legal_in_games"] and not membership:
            blockers.append(f"{key}: no remaining legal source; review catalog retention")
        if any(reg in refreshed for reg in membership) or old_membership != value["legal_in_regulations"]:
            source = value.setdefault("source", {})
            source["legality_database"] = "pokemon-showdown"
            source["legality_showdown_commit"] = commit
            source["legality_regulation_commits"] = {
                reg: records[reg].get("showdown_commit") for reg in value["legal_in_regulations"]
            }
        updated.append(value)

    output = {
        **deepcopy(existing), "schema_version": 2,
        "source": {"name": "Pokémon Showdown", "repository": "smogon/pokemon-showdown",
                   "commit": commit, "current_format_id": section["current_format_id"],
                   "resolver": "TeamValidator.checkSpecies/checkItem", "snapshot_schema_version": snapshot["schema_version"]},
        "current_regulation_id": current, "regulations": [records[key] for key in ordered],
    }
    changes = {}
    counts = {}
    for key in ordered:
        new_pokemon = set(records[key]["pokemon_ids"])
        old_pokemon = set(previous.get(key, {}).get("pokemon_ids", []))
        new_items, old_items = pools[key], previous_item_pools.get(key, set())
        changes[key] = {"pokemon_added": [by_pokemon[i] for i in sorted(new_pokemon-old_pokemon)],
                        "pokemon_removed": [by_pokemon[i] for i in sorted(old_pokemon-new_pokemon)],
                        "items_added": sorted(new_items-old_items), "items_removed": sorted(old_items-new_items)}
        counts[key] = {"pokemon": len(new_pokemon), "items": len(new_items)}
    previous_union = set().union(*(set(r["pokemon_ids"]) for r in previous.values()))
    current_union = set().union(*(set(r["pokemon_ids"]) for r in records.values()))
    report = {
        "snapshot_commit": commit, "previous_current_regulation": existing["current_regulation_id"],
        "current_regulation": current, "current_showdown_alias": section["current_format_id"],
        "discovered_formats": len(section["formats"]), "discovered_regulations": len(discovered),
        "new_regulations": [key for key in ordered if key not in previous],
        "refreshed_regulations": [key for key in ordered if key in refreshed],
        "archived_regulations_preserved": [key for key in ordered if key in preserved],
        "deferred_regulations_without_independent_pool": sorted(deferred),
        "counts": counts, "changes": changes,
        "learnsets_need_refresh": previous_union != current_union,
        "new_champions_forms": [by_pokemon[i] for i in sorted(current_union-previous_union)],
        "represented_variants": represented, "blockers": blockers,
    }
    return output, updated, report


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


def import_regulations(snapshot: dict, *, apply: bool = False,
                       data_directory: Path = legacy.DEFAULT_DATA_DIR,
                       cache_directory: Path = CACHE):
    paths = {key: data_directory / f"{key}.json" for key in ("pokemon_v2", "regulations", "items")}
    original = {key: path.read_bytes() for key, path in paths.items()}
    report_path = cache_directory / "regulations_import_report.json"
    try:
        forms = legacy.flatten_forms(json.loads(original["pokemon_v2"]))
        regulations = json.loads(original["regulations"])
        items = json.loads(original["items"])
        output, updated, report = migrate_catalog(forms, items, regulations, snapshot)
        if not report["blockers"]:
            validate_items(updated, {reg["id"] for reg in output["regulations"]})
    except (ValueError, KeyError, TypeError) as error:
        atomic_write(report_path, json_bytes({"snapshot_commit": snapshot.get("commit"), "blockers": [str(error)]}))
        raise ValueError(f"Regulation import blocked: {error}\nReport: {report_path}") from error
    atomic_write(cache_directory / "regulations_preview.json", json_bytes(output))
    atomic_write(cache_directory / "items_preview.json", json_bytes(updated))
    atomic_write(report_path, json_bytes(report))
    if report["blockers"]:
        raise ValueError(f"Regulation import blocked; inspect {report_path}")
    if apply:
        if any(path.read_bytes() != original[key] for key, path in paths.items()):
            raise ValueError("Input files changed during import; rerun preview")
        replacements = {"regulations": output, "items": updated}
        for key in replacements:
            backup = cache_directory / f"{key}.json.before-step4"
            if not backup.exists():
                atomic_write(backup, original[key])
        written = []
        try:
            for key, value in replacements.items():
                if value != json.loads(original[key]):
                    atomic_write(paths[key], json_bytes(value))
                    written.append(key)
        except BaseException:
            for key in written:
                atomic_write(paths[key], original[key])
            raise
    return output, updated, report
