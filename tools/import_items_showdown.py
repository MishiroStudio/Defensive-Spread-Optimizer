"""Cordy's Lab — full Showdown item migration, version 2 (step 3b).

Pure merge of a validated current Champions snapshot and the existing catalog.
Use tools/import_items.py (or this script as a compatibility alias).
The former step 3a patch helpers are retained for its regression tests.
"""
from __future__ import annotations

import ast
import copy
import json
from pathlib import Path
import tempfile
import textwrap
import os

if __package__:
    from .item_mechanics_champions import DE, reviewed_rules
else:
    from item_mechanics_champions import DE, reviewed_rules

ROOT = Path(__file__).resolve().parents[1]
MARKER = "# Step 3a: reviewed Champions item mechanics"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def json_text(data):
    return json.dumps(data, ensure_ascii=False, indent=4) + "\n"


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(content)
    try:
        if path.exists():
            temporary.chmod(path.stat().st_mode & 0o777)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


# Known name conflicts: main-series German names already held in the existing
# PokéAPI catalog versus older or conflicting Showdown localization. Override
# only the exact known conflicting translation, not a future corrected one.
NAME_CONFLICTS = {
    "macho-brace": ("Machoband", "Machoschiene"),
    "deep-sea-scale": ("Abyssplatte", "Abyssschuppe"),
    "dragon-scale": ("Drachenhaut", "Drachenschuppe"),
    "up-grade": ("Up-Grade", "Upgrade"),
}

# Reviewed clarification, not a changed effect: Slowbronite was already
# restricted to base Slowbro by mega_stone and its structured transformation.
REVIEWED_CLARIFICATIONS = {
    "slowbronite": (
        "If held by a Slowbro, this item allows it to Mega Evolve in battle.",
        "If held by a Slowbro (not Galarian Slowbro), this item allows it to Mega Evolve.",
    )
}

IDENTITY_AND_LEGALITY = (
    "item_id", "api_name", "showdown_id", "showdown_num",
    "legal_in_games", "legal_in_regulations", "category", "attributes",
    "fling_effect",
)


def canonical_effect(value):
    """Only normalize whitespace and the mathematical multiplication sign."""
    return " ".join(value.replace("×", "x").split())


def localized(entry, language, fields):
    text = entry["text"].get(language, {})
    status = entry["text"].get("de_status", {})
    for field in fields:
        value = text.get(field)
        if isinstance(value, str) and value.strip():
            if language != "de" or status.get(field) == "showdown_de":
                return " ".join(value.split())
    return ""


def en_effect(entry):
    return localized(entry, "en", ("shortDesc", "desc"))


def eligible_in_mod(entry):
    """Availability in the mod, NOT proof of legality in a named format."""
    data = entry["data"]
    return (not data.get("isNonstandard") and
            isinstance(data.get("num"), int) and data["num"] > 0 and
            not data.get("isPokeball"))


def migrate_catalog(records, snapshot, regulations):
    from collections import Counter
    if __package__:
        from .showdown_data import validate_snapshot
        from .import_items import to_showdown_id, build_item_effect_categories
        from .item_mechanics import build_item_mechanics
    else:
        from showdown_data import validate_snapshot
        from import_items import to_showdown_id, build_item_effect_categories
        from item_mechanics import build_item_mechanics

    validate_snapshot(snapshot, snapshot.get("commit", ""))
    current_id = regulations["current_regulation_id"]
    reg_ids = {reg["id"] for reg in regulations["regulations"]}
    if current_id not in reg_ids:
        raise ValueError(f"Unknown current regulation: {current_id}")
    table = snapshot["tables"]["Items"]
    by_id = {item["showdown_id"]: item for item in records}
    if len(by_id) != len(records):
        raise ValueError("Duplicate Showdown IDs in existing catalog")
    unknown_available = sorted(key for key, entry in table.items()
                               if eligible_in_mod(entry) and key not in by_id)
    blockers = [f"New Champions-available item needs catalog identity and legality: {key}"
                for key in unknown_available]
    changes, review_items, name_conflicts = [], [], []
    source_counts = Counter()
    updated = []
    for old in records:
        item = copy.deepcopy(old)
        updated.append(item)
        name = item["api_name"]
        entry = table.get(item["showdown_id"])
        if not entry:
            blockers.append(f"{name}: item missing from Showdown snapshot")
            continue
        data = entry["data"]
        if data.get("num") != item["showdown_num"]:
            blockers.append(f"{name}: Showdown number mismatch; preserve PokéAPI identity")
            continue

        description = en_effect(entry)
        en_name = localized(entry, "en", ("name",)) or data.get("name")
        if not description or not en_name:
            blockers.append(f"{name}: missing English Showdown name or description")
            continue

        mechanics = item["mechanics"]
        old_summary = mechanics["summary_en"]
        equal_effect = canonical_effect(old_summary) == canonical_effect(description)
        reviewed_clarification = REVIEWED_CLARIFICATIONS.get(name) == (old_summary, description)
        safe_effect = equal_effect or reviewed_clarification
        champions = bool(item["legal_in_regulations"])
        structured = mechanics["status"] == "structured"
        if not safe_effect:
            review_items.append({"api_name": name, "old_summary_en": old_summary,
                                 "new_summary_en": description, "structured": structured})
            if structured or champions:
                blockers.append(f"{name}: changed battle effect needs review before applying")

        # Keep the original API ID, slug, art mapping and legacy membership.
        item["name_en"] = en_name
        item["description_en"] = description
        fields = {"name_en": "showdown_en", "description_en": "showdown_en"}
        de_name = localized(entry, "de", ("name",))
        conflict = NAME_CONFLICTS.get(name)
        if conflict and de_name == conflict[0]:
            name_conflicts.append({"api_name": name, "showdown_de": de_name,
                                   "retained": conflict[1]})
            item["name_de"], item["name_de_is_fallback"] = conflict[1], False
            fields["name_de"] = "reviewed_name_override"
        elif de_name:
            item["name_de"], item["name_de_is_fallback"] = de_name, False
            fields["name_de"] = "showdown_de"
        elif not old["name_de_is_fallback"] and old["name_de"].strip():
            fields["name_de"] = "existing_catalog_de"
        else:
            item["name_de"], item["name_de_is_fallback"] = en_name, True
            fields["name_de"] = "english_fallback"

        de_description = localized(entry, "de", ("shortDesc", "desc"))
        # Reuse the reviewed Champions translations only with matching EN text.
        if de_description:
            item["description_de"], item["description_de_is_fallback"] = de_description, False
            fields["description_de"] = "showdown_de"
        elif name in DE and reviewed_rules({**item, "showdown_description_en": description}):
            item["description_de"], item["description_de_is_fallback"] = DE[name], False
            fields["description_de"] = "reviewed_translation"
        elif safe_effect and not old["description_de_is_fallback"] and old["description_de"].strip():
            fields["description_de"] = "existing_catalog_de"
        else:
            # A changed effect must not carry a stale German description.
            item["description_de"], item["description_de_is_fallback"] = description, True
            fields["description_de"] = "english_fallback"

        # Raw snapshot properties are authoritative for Champions; for
        # main-series-only items retain historical mechanics/holder restrictions.
        # Fling is a partial raw table: absent basePower is NOT a zero.
        fling = data.get("fling") or {}
        if isinstance(fling.get("basePower"), int) and not isinstance(fling["basePower"], bool):
            if champions or safe_effect:
                item["fling_power"] = fling["basePower"]
                fields["fling_power"] = "showdown"
            else:
                fields["fling_power"] = "existing_catalog"
        else:
            fields["fling_power"] = "existing_catalog"

        callbacks = entry.get("omitted_callbacks", [])
        if champions:
            mega = data.get("megaStone") or {}
            if isinstance(mega, str):
                mega = {"result": mega}
            if not isinstance(mega, dict):
                blockers.append(f"{name}: unsupported megaStone value")
                continue
            mega_map = {to_showdown_id(base): to_showdown_id(target) for base, target in mega.items()}
            holders = sorted({to_showdown_id(holder) for holder in data.get("itemUser", [])})
            item_class = "mega-stone" if mega_map else "berry" if data.get("isBerry") else "held-item"
            choice = bool(data.get("isChoice"))
            if structured and (item_class != old["item_class"] or choice != old["is_choice_item"]
                               or (holders != old["restricted_to"] and not mega_map)):
                blockers.append(f"{name}: changed structured metadata needs review")
            item.update(mega_stone=mega_map, restricted_to=holders,
                        item_class=item_class, is_choice_item=choice,
                        callback_fields=sorted({cb for cb in callbacks if "." not in cb}),
                        has_custom_logic=bool(callbacks))
            if item_class != old["item_class"] or bool(mega_map) != bool(old["mega_stone"]):
                item["effect_categories"] = build_item_effect_categories(item)
            fields["battle_metadata"] = "showdown_champions"
            if mega_map and safe_effect and mega_map != old["mega_stone"]:
                # Mega evolution is directly representable from Showdown's map;
                # regenerate only that rule instead of overwriting other rules.
                mechanics = build_item_mechanics({
                    **item, "showdown_description_en": description,
                    "mechanics_source_mod": "champions",
                })
                item["mechanics"] = mechanics
        else:
            fields["battle_metadata"] = "existing_game_catalog"

        if champions or safe_effect:
            item["mechanics"]["summary_en"] = description
        if champions:
            item["mechanics"]["source"]["mod"] = "champions"

        # Source metadata differentiates this snapshot from older legality.
        prev_source = old.get("source", {})
        item["source"] = {
            "database": "pokemon-showdown",
            "showdown_commit": snapshot["commit"],
            "showdown_version": "git-" + snapshot["commit"],
            "legality_database": prev_source.get("legality_database", "pokemon-showdown"),
            "legality_showdown_commit": prev_source.get("legality_showdown_commit",
                prev_source.get("showdown_commit") or regulations.get("source", {}).get("commit")),
            "metadata_database": "pokeapi",
            "field_sources": fields,
        }
        if "legality_regulation_commits" in prev_source:
            item["source"]["legality_regulation_commits"] = copy.deepcopy(prev_source["legality_regulation_commits"])
        source_counts.update(f"{field}:{source}" for field, source in fields.items())
        for field in IDENTITY_AND_LEGALITY:
            if old[field] != item[field]:
                raise ValueError(f"{name}: unexpectedly changed {field}")
        changed = sorted(key for key in item if old.get(key) != item[key])
        if changed:
            changes.append({"api_name": name, "changed_fields": changed})

    current = [item for item in updated if current_id in item["legal_in_regulations"]]
    missing_rules = sorted(item["api_name"] for item in current if item["mechanics"]["status"] != "structured")
    if not current:
        blockers.append(f"No legal items in {current_id}")
    if missing_rules:
        blockers.append("Missing structured mechanics: " + ", ".join(missing_rules))
    return updated, {
        "step": "3b", "commit": snapshot["commit"],
        "current_regulation": current_id, "catalog_size": len(updated),
        "current_legal_items": len(current), "changed_items": len(changes),
        "regulation_counts": {reg: sum(reg in item["legal_in_regulations"] for item in updated)
                              for reg in sorted(reg_ids)},
        "source_counts": dict(sorted(source_counts.items())),
        "new_mod_available_items": unknown_available,
        "current_legal_not_mod_available": [item["api_name"] for item in current
            if item["showdown_id"] not in table or not eligible_in_mod(table[item["showdown_id"]])],
        "missing_current_mechanics": missing_rules, "blockers": blockers,
        "review_items": review_items, "name_conflicts": name_conflicts, "changes": changes,
    }


def patch_mechanics(source):
    """Insert a fallback hook without replacing existing mechanics."""
    if MARKER in source:
        return source
    tree = ast.parse(source)
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "build_item_mechanics"]
    if len(functions) != 1:
        raise ValueError("Unexpected build_item_mechanics layout")
    node = functions[0]
    last = node.body[-1]
    if not (isinstance(last, ast.Return) and isinstance(last.value, ast.Call) and isinstance(last.value.func, ast.Name) and last.value.func.id == "unstructured"):
        raise ValueError("Expected final unstructured fallback; refusing to patch")
    block = textwrap.indent(textwrap.dedent('''\
        # Step 3a: reviewed Champions item mechanics
        if __package__:
            from .item_mechanics_champions import reviewed_rules
        else:
            from item_mechanics_champions import reviewed_rules
        additional = reviewed_rules(item)
        if additional is not None:
            tags, rules = additional
            return structured(
                item["showdown_description_en"],
                item["mechanics_source_mod"],
                tags,
                rules,
            )

        '''), " " * last.col_offset)
    lines = source.splitlines(keepends=True)
    lines.insert(last.lineno - 1, block)
    result = "".join(lines)
    ast.parse(result)
    return result


def patch_test(source):
    """Restore the strict dynamic test, leaving every other test alone."""
    tree = ast.parse(source)
    classes = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "ItemCatalogTests"]
    if len(classes) != 1:
        raise ValueError("Unexpected ItemCatalogTests layout")
    nodes = [n for n in classes[0].body if isinstance(n, ast.FunctionDef) and n.name == "test_current_regulation_has_fully_structured_mechanics"]
    if len(nodes) != 1:
        raise ValueError("Expected one current-regulation test")
    node = nodes[0]
    body = textwrap.indent(textwrap.dedent('''\
        def test_current_regulation_has_fully_structured_mechanics(self) -> None:
            data = json.loads((PROJECT_ROOT / "data" / "regulations.json").read_text(encoding="utf-8"))
            current_id = data["current_regulation_id"]
            self.assertIn(current_id, self.regulation_ids)
            current_items = [item for item in self.records if current_id in item["legal_in_regulations"]]
            self.assertTrue(current_items, f"No legal items for {current_id}")
            unstructured = [item["api_name"] for item in current_items if item["mechanics"]["status"] != "structured"]
            self.assertEqual(unstructured, [], f"Items with missing structured mechanics in {current_id}")
        '''), " " * node.col_offset)
    lines = source.splitlines(keepends=True)
    lines[node.lineno-1:node.end_lineno] = [body]
    result = "".join(lines)
    ast.parse(result)
    return result


def main():
    """Compatibility entry point; all full imports use the production importer."""
    if __package__:
        from .import_items import main as importer_main
    else:
        from import_items import main as importer_main
    importer_main()


if __name__ == "__main__":
    main()
