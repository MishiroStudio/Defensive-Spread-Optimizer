"""Cordy's Lab – persistent Damage Calculator review, v1 (step 7).

An initial catalog baseline is not a certification of calculator correctness.
Track subsequent changes across imports, without requiring Qt or the network.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
import json
import os
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BASELINE_FILE = "tools/calculator_review_baseline.json"
CALC_DIR = "apps/desktop/tools/damage_calculator"
CODE_FILES = ("calculations.py", "data.py", "window.py", "pokemon_editor.py")
KINDS = ("moves", "abilities", "items")
VERSION = 1
# These are provenance or display data, not evidence of a mechanics change.
COMMON_OMIT = {"name_de", "name_en", "name_de_is_fallback", "description_de",
               "description_de_is_fallback", "source", "showdown_rating", "showdown_num",
               "showdown_id", "api_name", "move_id", "ability_id", "item_id"}
MOVE_OMIT = {"pp", "max_pp", "pp_ups_allowed", "pp_by_source", "champions_modified",
             "name_de_is_fallback"}
ITEM_OMIT = {"legal_in_regulations", "legal_in_games", "effect_categories", "category"}
TEXT_OMIT = {"description_de", "summary_de", "summary_de_is_fallback", "description_de_is_fallback"}


def compact(value):
    return "".join(c for c in value.casefold() if c.isascii() and c.isalnum())


def code_locations(root=ROOT):
    """Literal ID references only: possible locations, NOT coverage proof."""
    locations = {}
    class Scan(ast.NodeVisitor):
        def __init__(self, path):
            self.path = path
            self.functions = []
        def visit_FunctionDef(self, node):
            self.functions.append(node.name)
            self.generic_visit(node)
            self.functions.pop()
        visit_AsyncFunctionDef = visit_FunctionDef
        def visit_Constant(self, node):
            if isinstance(node.value, str) and node.value and all(c.isalnum() or c in "-_" for c in node.value):
                location = {"file": self.path, "line": node.lineno,
                            "symbol": self.functions[-1] if self.functions else None}
                locations.setdefault(compact(node.value), []).append(location)
    for name in CODE_FILES:
        relative = f"{CALC_DIR}/{name}"
        path = root / relative
        if path.is_file():
            Scan(relative).visit(ast.parse(path.read_text(encoding="utf-8"), filename=relative))
    return locations


def normalized(value):
    """Make common set-like lists order insensitive, retain ordered rules/effects."""
    if isinstance(value, dict):
        result = {}
        for k, v in value.items():
            if k in TEXT_OMIT:
                continue
            if (k in {"properties", "callback_fields", "showdown_omitted_callbacks", "restricted_to",
                      "tags", "move_types", "move_categories"} and isinstance(v, list)
                    and all(isinstance(x, str) for x in v)):
                result[k] = sorted(v)
            else:
                result[k] = normalized(v)
        return result
    if isinstance(value, list):
        return [normalized(v) for v in value]
    return value


def projection(kind, record, refs):
    omit = COMMON_OMIT | (MOVE_OMIT if kind == "moves" else ITEM_OMIT if kind == "items" else set())
    result = {k: v for k, v in record.items() if k not in omit}
    if kind == "moves":
        effects = record.get("effects", {})
        # Plain fixed-power moves are read directly by the engine. A literal
        # code reference or callback is a conservative signal of special logic.
        special = bool(refs or effects.get("dynamic_power") or effects.get("dynamic_damage")
                       or effects.get("has_custom_logic") or effects.get("callback_fields"))
        if not special:
            result.pop("power", None)
        # Single-hit accuracy is not a damage-on-hit multiplier. Multi-hit
        # accuracy can alter the available outcome distribution.
        if not special and not effects.get("multi_hit") and not effects.get("checks_accuracy_per_hit"):
            result.pop("accuracy", None)
    if kind == "abilities":
        fingerprint = record.get("source", {}).get("showdown_effect_hash")
        if fingerprint is not None:
            result["effect_text_fingerprint"] = fingerprint
    if kind == "items" and isinstance(result.get("mechanics"), dict):
        result["mechanics"] = {k: v for k, v in result["mechanics"].items() if k != "source"}
    return normalized(result)


def scope_sets(data):
    regs = data["regulations"]
    current = regs["current_regulation_id"]
    pools = {r["id"]: set(r["pokemon_ids"]) for r in regs["regulations"]}
    current_ids, all_ids = pools.get(current, set()), set().union(*pools.values())
    forms = {f["pokemon_id"]: f for s in data["pokemon_v2"] for f in s["forms"]}
    learnsets = {r["pokemon_id"]: r for r in data["learnsets"]}
    def get(ids, reg_ids):
        moves = {m for i in ids for m in learnsets.get(i, {}).get("move_ids", [])}
        abilities = {a["api_name"] for i in ids for a in forms.get(i, {}).get("abilities", [])}
        items = {r["api_name"] for r in data["items"] if reg_ids.intersection(r.get("legal_in_regulations", []))}
        return {"moves": moves, "abilities": abilities, "items": items}
    return get(current_ids, {current}), get(all_ids, set(pools))


def catalog_entries(data, locations):
    active, historical = scope_sets(data)
    result = {}
    for kind in KINDS:
        for record in data[kind]:
            slug = record["api_name"]
            ident = record["move_id"] if kind == "moves" else slug
            key = f"{kind}:{slug}"
            if key in result:
                raise ValueError(f"Duplicate calculator review identity {key}")
            references = locations.get(compact(slug), [])
            result[key] = {"values": projection(kind, record, references),
                           "scope": ("current" if ident in active[kind] else
                                     "historical_only" if ident in historical[kind] else "catalog_only"),
                           "name_de": record.get("name_de") or slug, "locations": references}
    return result


def make_baseline(data, locations):
    return {"schema_version": VERSION,
            "initial_catalog_commit": data["regulations"].get("source", {}).get("commit"),
            "entries": {key: {"values": value["values"], "champions_reviewed": value["scope"] != "catalog_only"}
                        for key, value in catalog_entries(data, locations).items()}}


def build_review(data, baseline, locations):
    if baseline.get("schema_version") != VERSION or not isinstance(baseline.get("entries"), dict):
        raise ValueError("Invalid calculator review baseline")
    current = catalog_entries(data, locations)
    pending = []
    for key in sorted(current.keys() | baseline["entries"].keys()):
        before, after = baseline["entries"].get(key), current.get(key)
        if before is None:
            reasons, fields = ["new_catalog_entry"], []
        elif after is None:
            reasons, fields = ["removed_catalog_entry"], []
        else:
            a, b = before["values"], after["values"]
            fields = [{"field": k, "before": a.get(k), "after": b.get(k),
                       "before_present": k in a, "after_present": k in b}
                      for k in sorted(a.keys() | b.keys()) if (k in a) != (k in b) or a.get(k) != b.get(k)]
            reasons = ["mechanics_or_description_changed"] if fields else []
            if not before["champions_reviewed"] and after["scope"] != "catalog_only":
                reasons.append("new_champions_context")
            if not reasons:
                continue
        scope = after["scope"] if after is not None else (
            "historical_only" if before["champions_reviewed"] else "catalog_only")
        pending.append({"key": key, "name_de": after["name_de"] if after else key.split(":", 1)[1],
                        "scope": scope, "reasons": reasons, "fields": fields,
                        "possible_code_locations": after["locations"] if after else []})
    counts = Counter(e["scope"] for e in pending)
    return {"schema_version": VERSION, "catalog_commit": data["regulations"].get("source", {}).get("commit"),
            "initial_baseline_commit": baseline.get("initial_catalog_commit"),
            "pending_count": len(pending), "champions_pending_count": counts["current"] + counts["historical_only"],
            "counts": dict(counts), "pending": pending,
            "limitations": [
                "Initial baseline is a migration starting point, not verified support.",
                "Literal code locations are hints, not proof of implementation.",
                "Callback bodies and shared simulator logic are not in the existing snapshot.",
                "Plain fixed-power changes use the imported move power; Pokémon stats use imported data.",
            ]}


def markdown(review):
    lines = ["# Damage Calculator – offene Mechanikprüfung", "",
             f"- Offene Einträge: {review['pending_count']}",
             f"- Davon in aktuellen oder früheren Champions-Regulations: {review['champions_pending_count']}",
             "- Vergleich gegen die zuletzt bewusst übernommene Prüfbasis, nicht gegen den letzten Import.",
             "- Die initiale Prüfbasis bedeutet keine vollständige Verifikation des Rechenkerns.", ""]
    for e in review["pending"]:
        lines += [f"## {e['name_de']} – {e['key']}", f"- Bezug: {e['scope']}",
                  "- Grund: " + ", ".join(e["reasons"])]
        for field in e["fields"]:
            format_value = lambda v: json.dumps(v, ensure_ascii=False, sort_keys=True)
            lines.append(f"- `{field['field']}`: {format_value(field['before'])} → {format_value(field['after'])}")
        if e["possible_code_locations"]:
            lines.append("- Mögliche Code-Stellen (wörtliche ID-Treffer):")
            lines += [f"  - `{r['file']}:{r['line']}` ({r['symbol'] or 'Modul'})"
                      for r in e["possible_code_locations"]]
        else:
            lines.append("- Kein wörtlicher ID-Treffer; generische Mechanik oder fehlende Implementierung prüfen.")
        lines.append("")
    if not review["pending"]:
        lines.append("Keine neuen offenen Mechanikänderungen gegenüber der Prüfbasis.")
    lines += ["", "## Grenzen", "",
              "- Keine automatische Prüfung aller alten Mechaniken oder exakte Showdown-Schadensparität.",
              "- Änderungen an nicht exportierten Callback-Funktionskörpern und Simulator-Logik können unentdeckt bleiben.",
              "- Normale Basisstärken und Pokémon-Basiswerte werden aus den lokalen Katalogen gelesen.", ""]
    return "\n".join(lines)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_data(root):
    return {name: read(root / "data" / f"{name}.json") for name in
            ("pokemon_v2", "moves", "abilities", "items", "learnsets", "regulations")}


def write_atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        handle.write((json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode())
    try:
        if path.exists():
            temp.chmod(path.stat().st_mode & 0o777)
        else:
            temp.chmod(0o644)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def accept_entries(baseline, data, locations, keys):
    from copy import deepcopy
    review = build_review(data, baseline, locations)
    pending = {entry["key"] for entry in review["pending"]}
    if not keys or not set(keys) <= pending:
        raise ValueError("Only explicitly selected, currently pending mechanic IDs can be accepted.")
    current = catalog_entries(data, locations)
    out = deepcopy(baseline)
    for key in keys:
        if key not in current:
            out["entries"].pop(key)
        else:
            out["entries"][key] = {
                "values": current[key]["values"],
                "champions_reviewed": current[key]["scope"] != "catalog_only",
            }
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--accept", action="append", metavar="KIND:API_NAME",
                        help="After manual review and tests, accept this exact live-catalog entry (repeatable)")
    args = parser.parse_args()
    # Share the coordinator's directory lock; do not change the baseline
    # concurrently with preview or apply.
    if __package__:
        from .update_data import locked
    else:
        from update_data import locked
    try:
        with locked(ROOT):
            data, locations = load_data(ROOT), code_locations(ROOT)
            path = ROOT / BASELINE_FILE
            baseline = read(path)
            if args.accept:
                baseline = accept_entries(baseline, data, locations, args.accept)
                write_atomic(path, baseline)
            review = build_review(data, baseline, locations)
            directory = ROOT / ".cache/data-update"
            write_atomic(directory / "calculator_review_current.json", review)
            (directory / "calculator_review_current.md").write_text(markdown(review), encoding="utf-8")
            print(markdown(review))
    except (ValueError, OSError, KeyError) as error:
        parser.exit(1, f"Calculator review stopped: {error}\n")
    return 2 if review["champions_pending_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
