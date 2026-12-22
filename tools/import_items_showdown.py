"""Cordy's Lab — targeted Showdown item migration, version 1 (step 3a).

Preview by default. Only the 20 reviewed missing mechanics are changed;
all identities, legality, categories and other item records stay intact.
--apply also installs a guarded extension hook in the legacy importer and
restores the strict current-regulation unit test. No network is used.
"""
from __future__ import annotations

import argparse
import ast
import copy
import json
from pathlib import Path
import tempfile
import textwrap
import os

if __package__:
    from .item_mechanics_champions import DE, reviewed_rules, fingerprint, REVIEWED_EFFECT_HASHES
else:
    from item_mechanics_champions import DE, reviewed_rules, fingerprint, REVIEWED_EFFECT_HASHES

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


def en_effect(entry):
    en = entry.get("text", {}).get("en", {})
    return en.get("shortDesc") or en.get("desc") or ""


def migrate(records, snapshot, current_id):
    if snapshot.get("schema_version") != 1 or snapshot.get("mod") != "champions":
        raise ValueError("Expected schema 1 Champions snapshot")
    table = snapshot["tables"]["Items"]
    result = copy.deepcopy(records)
    changes = []
    audit = []
    encountered = set()
    blockers = []
    for item in result:
        name = item["api_name"]
        if name in encountered:
            raise ValueError(f"Duplicate item {name}")
        encountered.add(name)
        entry = table.get(item["showdown_id"])
        if name not in DE:
            if item.get("legal_in_regulations"):
                before = item.get("mechanics", {}).get("summary_en", "")
                current = en_effect(entry) if entry else ""
                if not current or fingerprint(before) != fingerprint(current):
                    audit.append({"api_name": name, "previous_summary_en": before, "snapshot_summary_en": current or None})
            continue
        if not entry:
            blockers.append(f"{name}: missing Showdown entry")
            continue
        en = entry["text"]["en"]
        de = entry["text"]["de"]
        statuses = entry["text"]["de_status"]
        description = en_effect(entry)
        curated = reviewed_rules({**item, "showdown_description_en": description})
        if curated is None:
            blockers.append(f"{name}: Showdown description differs from reviewed mechanics")
            continue
        data = entry["data"]
        if data.get("num") != item.get("showdown_num"):
            blockers.append(f"{name}: Showdown number mismatch")
            continue
        tags, rules = curated
        before = copy.deepcopy(item)
        item["name_en"] = en.get("name") or data["name"]
        if statuses.get("name") == "showdown_de" and de.get("name"):
            item["name_de"] = de["name"]
            item["name_de_is_fallback"] = False
        item["description_en"] = description
        translation = next((de[key] for key in ("shortDesc", "desc") if statuses.get(key) == "showdown_de" and de.get(key)), None)
        item["description_de"] = translation or DE[name]
        item["description_de_is_fallback"] = False  # German text, not English fallback
        item["mechanics"] = {"schema_version": 1, "status": "structured", "source": {"database": "pokemon-showdown", "mod": "champions"}, "summary_en": description, "tags": sorted(set(tags)), "rules": rules}
        item["is_choice_item"] = bool(data.get("isChoice", False))
        changes.append({"api_name": name, "changed_fields": sorted(k for k in item if before.get(k) != item[k]), "description_de_source": "showdown_de" if translation else "curated_translation", "rules": rules})
    missing = sorted(set(DE) - encountered)
    if missing:
        blockers.append("Missing reviewed catalog items: " + ", ".join(missing))
    current = [item for item in result if current_id in item.get("legal_in_regulations", [])]
    if not current:
        blockers.append(f"No legal items in {current_id}")
    unstructured = sorted(item["api_name"] for item in current if item.get("mechanics", {}).get("status") != "structured")
    if unstructured:
        blockers.append("Remaining unstructured legal items: " + ", ".join(unstructured))
    for old, new in zip(records, result):
        for field in ("item_id", "api_name", "showdown_id", "showdown_num", "legal_in_regulations", "legal_in_games", "effect_categories", "mega_stone", "restricted_to"):
            if old.get(field) != new.get(field):
                raise ValueError(f"Unexpected change to {field}: {old['api_name']}")
    report = {"commit": snapshot["commit"], "current_regulation": current_id, "catalog_size": len(result), "current_legal_items": len(current), "reviewed_items": len(changes), "changed_items": sum(bool(x["changed_fields"]) for x in changes), "remaining_unstructured": unstructured, "blockers": blockers, "changes": changes, "other_champions_description_differences_for_review": audit}
    return result, report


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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--apply", action="store_true", help="Write the validated catalog and restore strict tests")
    args = parser.parse_args()
    items_path = ROOT / "data" / "items.json"
    regs = read_json(ROOT / "data" / "regulations.json")
    current_id = regs["current_regulation_id"]
    result, report = migrate(read_json(items_path), read_json(args.snapshot), current_id)
    cache = ROOT / ".cache" / "item-migration"
    atomic_write(cache / "items_preview.json", json_text(result))
    atomic_write(cache / "items_import_report.json", json_text(report))
    print(json.dumps({k: v for k, v in report.items() if k not in {"changes", "other_champions_description_differences_for_review"}}, indent=2, ensure_ascii=False))
    print(f"Report: {cache / 'items_import_report.json'}")
    if report["blockers"]:
        raise SystemExit("Migration blocked; production files untouched.")
    # Use the actual installed project validator (not a substitute schema).
    if __package__:
        from .import_items import validate_items
    else:
        from import_items import validate_items
    validate_items(result, {reg["id"] for reg in regs["regulations"]})
    if not args.apply:
        print("Preview validated; no production files changed.")
        return
    mechanics_path = ROOT / "tools" / "item_mechanics.py"
    test_path = ROOT / "tests" / "test_items.py"
    # Prepare and compile both patches before touching any production file.
    new_mechanics = patch_mechanics(mechanics_path.read_text(encoding="utf-8"))
    new_test = patch_test(test_path.read_text(encoding="utf-8"))
    compile(new_mechanics, str(mechanics_path), "exec")
    compile(new_test, str(test_path), "exec")
    # Preserve originals in ignored cache; rollback if an actual write fails.
    paths = (items_path, mechanics_path, test_path)
    previous = {path: path.read_text(encoding="utf-8") for path in paths}
    for path, content in previous.items():
        atomic_write(cache / (path.name + ".before-step3a"), content)
    try:
        for path, content in zip(paths, (json_text(result), new_mechanics, new_test)):
            atomic_write(path, content)
    except BaseException:
        for path, content in previous.items():
            atomic_write(path, content)
        raise
    print("Applied. Run Python and PWA tests before committing.")


if __name__ == "__main__":
    main()
