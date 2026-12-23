"""Cordy's Lab consolidated data change report v1 (step 6).

Compare the offline baseline against the fully validated staged catalogs.
Numeric directions are observations, not automatic balance judgements.
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path

SCHEMA_VERSION = 1
SECTIONS = {
    "species": "Pokémon-Arten", "pokemon": "Pokémon-Formen",
    "abilities": "Fähigkeiten", "moves": "Attacken", "items": "Items",
    "learnsets": "Movepools", "regulations": "Regulations",
}
CATEGORIES = {
    "mechanics": "Strukturierte Spielwerte / Mechanik",
    "review": "Mögliche Mechanikänderung (prüfen)",
    "availability": "Verfügbarkeit / Legalität",
    "localization": "Namen / Übersetzungen",
    "presentation": "Darstellung",
}
FIELD_NAMES = {
    "base_stats.hp": "Basis-KP", "base_stats.atk": "Basis-Angriff",
    "base_stats.def": "Basis-Verteidigung", "base_stats.spa": "Basis-Sp.-Angriff",
    "base_stats.spd": "Basis-Sp.-Verteidigung", "base_stats.spe": "Basis-Initiative",
    "power": "Stärke", "accuracy": "Genauigkeit", "pp": "AP", "max_pp": "Maximale AP",
    "priority": "Priorität", "type": "Typ", "types": "Typen", "category": "Kategorie",
    "weight_kg": "Gewicht (kg)", "abilities": "Fähigkeiten",
    "name_de": "Deutscher Name", "name_en": "Englischer Name",
    "description_en": "Englische Beschreibung", "description_de": "Deutsche Beschreibung",
    "effects.summary_en": "Englischer Effekttext", "effects.summary_de": "Deutscher Effekttext",
    "mechanics.rules": "Strukturierte Item-Regeln", "fling_power": "Schleuder-Stärke",
    "learnset_source": "Movepool-Quelle", "source.showdown_effect_hash": "Effekt-Fingerabdruck",
}
FILES = ("pokemon_v2", "abilities", "moves", "items", "learnsets", "regulations", "usage_stats")
MISSING = object()


def load_catalogs(root: Path) -> dict:
    return {name: json.loads((root / "data" / f"{name}.json").read_text(encoding="utf-8"))
            for name in FILES}


def index(records, key):
    result = {}
    for record in records:
        identifier = record[key]
        if identifier in result:
            raise ValueError(f"Duplicate report identity: {key}={identifier}")
        result[identifier] = record
    return result


def normalized(section, record):
    """Normalize sets and redundant localized references without hiding order
    where it can be semantically relevant (e.g. Pokémon primary type).
    """
    from copy import deepcopy
    value = deepcopy(record)
    if section == "species":
        value.pop("forms", None)
    if section == "pokemon":
        value["abilities"] = sorted([
            {k: v for k, v in ability.items() if k not in {"name_en", "name_de"}}
            for ability in value.get("abilities", [])
        ], key=lambda a: (a.get("slot", 0), a.get("api_name", "")))
    for field in ("properties", "attributes", "restricted_to", "legal_in_games",
                  "legal_in_regulations", "effect_categories", "callback_fields",
                  "showdown_omitted_callbacks", "move_ids", "pokemon_ids"):
        if isinstance(value.get(field), list):
            value[field] = sorted(value[field], key=lambda v: json.dumps(v, sort_keys=True))
    for container, fields in (("effects", ("callback_fields",)), ("mechanics", ("tags",))):
        for field in fields:
            if isinstance(value.get(container, {}).get(field), list):
                value[container][field] = sorted(value[container][field])
    return value


def category(section: str, path: str) -> str:
    top = path.split(".")[0]
    leaf = path.split(".")[-1]
    if path == "source.showdown_effect_hash":
        return "review"
    if top == "source" or path.startswith("mechanics.source.") or path == "mechanics.source":
        return "metadata"
    if (top in {"showdown_id", "showdown_num", "showdown_rating", "showdown_commit",
                "champions_modified", "learnset_source_id", "source_generation", "note",
                "schema_version", "national_dex", "is_default", "format_id", "format_name",
                "year", "code", "mod", "evolves_from_species_id"}
            or path == "mechanics.schema_version"):
        return "metadata"
    if leaf in {"name_de", "name_en", "name_de_is_fallback", "description_de",
                "description_de_is_fallback", "summary_de", "summary_de_is_fallback",
                "name"}:
        return "localization"
    if top == "sprites":
        return "presentation"
    if top in {"legal_in_games", "legal_in_regulations", "available_in_champions", "move_ids",
               "values_source", "learnset_source", "is_fallback", "showdown_nonstandard",
               "pokemon_ids"} or (section == "regulations" and top == "status"):
        return "availability"
    if (leaf in {"description_en", "summary_en", "callback_fields", "has_custom_logic",
                 "dynamic_power", "dynamic_damage"}
            or top in {"showdown_omitted_callbacks", "showdown_flags", "showdown_variants"}
            or path == "mechanics.status"):
        return "review"
    if (section == "pokemon" and top in {"base_stats", "types", "weight_kg", "abilities"}
            or section == "moves" and top in {"power", "accuracy", "always_hits", "pp", "max_pp",
                "pp_ups_allowed", "pp_by_source", "priority", "type", "category", "target",
                "properties", "is_spread_move", "effects"}
            or section == "items" and (top in {"fling_power", "fling_effect", "restricted_to",
                "mega_stone", "is_choice_item"} or path.startswith("mechanics.rules")
                or path.startswith("mechanics.tags"))):
        return "mechanics"
    if section == "items" and top in {"item_class", "category", "attributes", "effect_categories"}:
        return "presentation"
    # Unknown schema fields are surfaced conservatively, never silently muted.
    return "review"


def diff_record(section, before, after):
    changes, metadata = [], []
    def visit(a, b, path):
        if a is not MISSING and b is not MISSING and a == b:
            return
        if isinstance(a, dict) and isinstance(b, dict):
            for key in sorted(a.keys() | b.keys()):
                visit(a.get(key, MISSING), b.get(key, MISSING), f"{path}.{key}" if path else key)
            return
        kind = category(section, path)
        if kind == "metadata":
            metadata.append(path)
            return
        change = {"field": path, "category": kind,
                  "before": None if a is MISSING else a, "after": None if b is MISSING else b}
        if a is MISSING:
            change["before_missing"] = True
        if b is MISSING:
            change["after_missing"] = True
        if (kind == "mechanics" and type(a) in (int, float) and type(b) in (int, float)):
            change["delta"] = round(b - a, 8)
        changes.append(change)
    visit(normalized(section, before), normalized(section, after), "")
    return changes, metadata


def catalog_indexes(data):
    pokemon = data["pokemon_v2"]
    return {
        "species": index(pokemon, "dex"),
        "pokemon": index((form for s in pokemon for form in s["forms"]), "pokemon_id"),
        "abilities": index(data["abilities"], "ability_id"),
        "moves": index(data["moves"], "move_id"),
        "items": index(data["items"], "item_id"),
        "learnsets": index(data["learnsets"], "pokemon_id"),
        "regulations": index(data["regulations"]["regulations"], "id"),
    }


def label(record, identifier):
    return {"id": identifier, "api_name": record.get("api_name"),
            "name_de": record.get("name_de") or record.get("name") or record.get("name_en")
                        or record.get("api_name") or str(identifier),
            "name_en": record.get("name_en") or record.get("name")}


def named_ids(ids, records):
    return [label(records.get(i, {}), i) for i in sorted(ids)]


def set_delta(before, after, before_records, after_records):
    return {"added": named_ids(after - before, after_records),
            "removed": named_ids(before - after, before_records),
            "before_count": len(before), "after_count": len(after)}


def legality(idx, current):
    pools = {i: set(reg["pokemon_ids"]) for i, reg in idx["regulations"].items()}
    item_pools = {i: set() for i in pools}
    for i, item in idx["items"].items():
        for reg in item.get("legal_in_regulations", []):
            if reg in item_pools:
                item_pools[reg].add(i)
    current_pokemon = pools.get(current, set())
    union_pokemon = set().union(*pools.values())
    current_items = item_pools.get(current, set())
    union_items = set().union(*item_pools.values())
    def derived(ids):
        ability_names = {a["api_name"] for i in ids for a in idx["pokemon"].get(i, {}).get("abilities", [])}
        ability_ids = {i for i, rec in idx["abilities"].items() if rec["api_name"] in ability_names}
        move_ids = {m for i in ids for m in idx["learnsets"].get(i, {}).get("move_ids", [])}
        species_ids = {i for i, s in idx["species"].items()
                       if ids.intersection(f["pokemon_id"] for f in s["forms"])}
        return {"pokemon": ids, "learnsets": ids, "abilities": ability_ids,
                "moves": move_ids, "species": species_ids}
    current_sets, all_sets = derived(current_pokemon), derived(union_pokemon)
    current_sets["items"], all_sets["items"] = current_items, union_items
    return pools, item_pools, current_sets, all_sets


def scope(section, identifier, current_sets, all_sets):
    if section == "regulations":
        return None
    if identifier in current_sets[section]:
        return "current"
    if identifier in all_sets[section]:
        return "historical_only"
    return "catalog_only"


def details_for_new(section, record):
    """Useful initial values for new and removed entries, without raw provenance."""
    value = normalized(section, record)
    omit = {"source", "api_name", "name_de", "name_en", "name", "pokemon_ids", "move_ids",
            "pokemon_id", "ability_id", "move_id", "item_id", "dex", "id"}
    detail = {k: v for k, v in value.items() if k not in omit and category(section, k) != "metadata"}
    if isinstance(detail.get("mechanics"), dict):
        detail["mechanics"].pop("source", None)
    return detail


def usage_changes(before, after):
    result = []
    a, b = before.get("formats", {}), after.get("formats", {})
    for key in sorted(a.keys() | b.keys()):
        old, new = a.get(key), b.get(key)
        if old != new:
            def info(value):
                if value is None:
                    return None
                return {k: value.get(k) for k in ("month", "rating_cutoff", "total_battles", "format_id")} | {
                    "entries": len(value.get("entries", [])), "unresolved": len(value.get("unresolved", []))}
            result.append({"regulation_id": key, "before": info(old), "after": info(new),
                           "entries_changed": (old or {}).get("entries", []) != (new or {}).get("entries", [])})
    return {"datasets": result, "metadata_changed": before.get("source") != after.get("source"),
            "current_before": before.get("current_regulation_id"), "current_after": after.get("current_regulation_id")}


def build_report(before, after, *, commit, run_id, changed_files=(), warnings=()):
    old, new = catalog_indexes(before), catalog_indexes(after)
    old_current = before["regulations"]["current_regulation_id"]
    new_current = after["regulations"]["current_regulation_id"]
    op, oi, oc, oa = legality(old, old_current)
    np, ni, nc, na = legality(new, new_current)

    sections = {}
    for section in SECTIONS:
        entries, metadata_only = [], []
        a, b = old[section], new[section]
        counts = Counter(added=0, removed=0, modified=0, metadata_only=0)
        cats, active = Counter(), Counter()
        for identifier in sorted(a.keys() | b.keys()):
            prior, next_record = a.get(identifier), b.get(identifier)
            entry = label(next_record if next_record is not None else prior, identifier)
            entry["scope_before"] = scope(section, identifier, oc, oa) if prior is not None else None
            entry["scope_after"] = scope(section, identifier, nc, na) if next_record is not None else None
            if prior is None or next_record is None:
                action = "added" if prior is None else "removed"
                entry.update(action=action, details=details_for_new(section, next_record if prior is None else prior),
                             categories=["availability"] + (["review"] if section in {"moves", "items", "abilities"} else []))
            else:
                fields, metadata = diff_record(section, prior, next_record)
                if not fields:
                    if metadata:
                        counts["metadata_only"] += 1
                        metadata_only.append({"id": identifier, "fields": metadata})
                    continue
                action = "modified"
                entry.update(action=action, fields=fields,
                             categories=sorted({f["category"] for f in fields}))
                if metadata:
                    entry["metadata_fields"] = metadata
            if section == "learnsets":
                entry["moves"] = set_delta(set((prior or {}).get("move_ids", [])),
                                           set((next_record or {}).get("move_ids", [])),
                                           old["moves"], new["moves"])
                # The named delta is clearer and smaller than two full ID lists.
                if action == "modified":
                    entry["fields"] = [f for f in entry["fields"] if f["field"] != "move_ids"]
            if section == "regulations":
                entry["pokemon"] = set_delta(op.get(identifier, set()), np.get(identifier, set()),
                                             old["pokemon"], new["pokemon"])
                if action == "modified":
                    entry["fields"] = [f for f in entry["fields"] if f["field"] != "pokemon_ids"]
            entries.append(entry)
            counts[action] += 1
            cats.update(entry["categories"])
            if "current" in (entry["scope_before"], entry["scope_after"]):
                active.update(entry["categories"])
        sections[section] = {"counts": dict(counts), "by_category": dict(cats),
                             "current_by_category": dict(active), "entries": entries,
                             "metadata_only": metadata_only}

    # Report item legality independently of regulation-record changes, and
    # compare the outgoing and incoming active formats (not an empty new ID).
    regulation_pools = []
    for identifier in sorted(op.keys() | np.keys()):
        pokemon_delta = set_delta(op.get(identifier, set()), np.get(identifier, set()),
                                  old["pokemon"], new["pokemon"])
        item_delta = set_delta(oi.get(identifier, set()), ni.get(identifier, set()),
                               old["items"], new["items"])
        if (identifier not in op or identifier not in np or pokemon_delta["added"] or pokemon_delta["removed"]
                or item_delta["added"] or item_delta["removed"]):
            regulation_pools.append({"id": identifier, "new_regulation": identifier not in op,
                                     "removed_regulation": identifier not in np,
                                     "pokemon": pokemon_delta, "items": item_delta})
    return {
        "schema_version": SCHEMA_VERSION, "run_id": run_id, "snapshot_commit": commit,
        "previous_commit": before["regulations"].get("source", {}).get("commit"),
        "changed_files": list(changed_files), "warnings": list(warnings),
        "current_transition": {"before": old_current, "after": new_current,
            "pokemon": set_delta(op.get(old_current, set()), np.get(new_current, set()), old["pokemon"], new["pokemon"]),
            "items": set_delta(oi.get(old_current, set()), ni.get(new_current, set()), old["items"], new["items"])},
        "regulation_pools": regulation_pools, "sections": sections,
        "usage": usage_changes(before["usage_stats"], after["usage_stats"]),
        "new_sprites": [f for f in changed_files if f.startswith("assets/sprites/home/")],
        "new_list_sprites": [f for f in changed_files if f.startswith("assets/sprites/list/normal/")],
        "limitations": [
            "Numeric changes are not automatically buffs or nerfs.",
            "Descriptions, fingerprints and callback lists are review signals; omitted callback bodies are not compared.",
            "Scope describes catalog references and individual legality, not full team validation.",
            "Metadata-only changes are listed by field, not by old and new metadata values.",
        ],
    }


def esc(text):
    return str(text).replace("\\", "\\\\").replace("\n", " ").replace("|", "\\|").replace("<", "&lt;").replace(">", "&gt;")


def fmt(value):
    if value is None:
        return "–"
    if isinstance(value, bool):
        return "ja" if value else "nein"
    if isinstance(value, str):
        return "„" + esc(value) + "“"
    if isinstance(value, (list, dict)):
        return esc(json.dumps(value, ensure_ascii=False, sort_keys=True))
    return str(value)


def name_list(records):
    return ", ".join(esc(r["name_de"]) + " (" + esc(r["api_name"] or r["id"]) + ")" for r in records)


def pool_lines(title, delta, *, show_members=True):
    lines = [f"- **{title}:** {delta['before_count']} → {delta['after_count']} "
             f"(+{len(delta['added'])}, −{len(delta['removed'])})"]
    if show_members:
        if delta["added"]:
            lines.append("  - Neu: " + name_list(delta["added"]))
        if delta["removed"]:
            lines.append("  - Entfernt: " + name_list(delta["removed"]))
    return lines


def render_markdown(report):
    transition = report["current_transition"]
    lines = ["# Cordy's Lab – Datenänderungsbericht", "",
             f"- Run: `{report['run_id']}`",
             f"- Vorheriger Showdown-Stand: `{report['previous_commit'] or 'unbekannt'}`",
             f"- Neuer Showdown-Stand: `{report['snapshot_commit']}`",
             "- Vergleich vor der Freigabe: lokale Produktionsdaten → validierte Vorschau.",
             "- Keine automatische Aussage, dass ein positiver Zahlenwert ein Buff ist.",
             "", "## Übersicht", "",
             "| Katalog | Neu | Entfernt | Geändert | Nur Metadaten | Spielwerte | Prüfhinweise |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for key, title in SECTIONS.items():
        section = report["sections"][key]
        c = section["counts"]
        lines.append(f"| {title} | {c['added']} | {c['removed']} | {c['modified']} | {c['metadata_only']} | "
                     f"{section['by_category'].get('mechanics', 0)} | {section['by_category'].get('review', 0)} |")
    current_mechanics = sum(s["current_by_category"].get("mechanics", 0) for s in report["sections"].values())
    current_review = sum(s["current_by_category"].get("review", 0) for s in report["sections"].values())
    lines += ["", "Ein Eintrag kann mehrere Änderungskategorien haben. Reine Commit-, Quellen- und "
              "Ratingänderungen zählen nicht als Buffs oder Nerfs.", "",
              f"**Bezug zur alten oder neuen aktiven Regulation:** {current_mechanics} Einträge mit "
              f"strukturierten Spielwertänderungen; {current_review} mit Prüfhinweisen.", "",
              "## Aktuelle Regulation", "",
              f"**{esc(transition['before'])} → {esc(transition['after'])}**"]
    lines += pool_lines("Pokémon", transition["pokemon"]) + pool_lines("Items", transition["items"])
    if report["regulation_pools"]:
        lines += ["", "### Änderungen je Regulation"]
        for reg in report["regulation_pools"]:
            lines += ["", f"#### {esc(reg['id'])}" + (" (neu)" if reg["new_regulation"] else
                      " (entfernt)" if reg["removed_regulation"] else "")]
            show = not reg["new_regulation"] and not reg["removed_regulation"]
            lines += pool_lines("Pokémon", reg["pokemon"], show_members=show)
            lines += pool_lines("Items", reg["items"], show_members=show)
            if not show:
                lines.append("  - Vollständige Mitgliederliste im JSON-Bericht; der Wechsel der aktiven "
                             "Regulation steht oben.")
    scope_labels = {"current": "aktuelle Regulation", "historical_only": "nur andere Regulations",
                    "catalog_only": "außerhalb der Regulation-Pools", None: "–"}
    for key, title in SECTIONS.items():
        section = report["sections"][key]
        if not section["entries"] and not section["metadata_only"]:
            continue
        lines += ["", f"## {title}", ""]
        if section["metadata_only"]:
            lines.append(f"{len(section['metadata_only'])} Einträge ausschließlich mit Metadatenänderungen "
                         "(IDs und Felder im JSON).")
        membership_only = 0
        for entry in section["entries"]:
            # Regulation-specific item membership is already described above.
            if (key == "items" and entry["action"] == "modified"
                    and all(f["field"] == "legal_in_regulations" for f in entry["fields"])):
                membership_only += 1
                continue
            action = {"added": "neu", "removed": "entfernt", "modified": "geändert"}[entry["action"]]
            lines += ["", f"### {esc(entry['name_de'])} ({esc(entry['api_name'] or entry['id'])}) – {action}"]
            if key != "regulations":
                lines.append(f"- Bezug: {scope_labels[entry['scope_before']]} → {scope_labels[entry['scope_after']]}")
            for field in entry.get("fields", []):
                delta = f" ({field['delta']:+g})" if "delta" in field else ""
                before = "nicht vorhanden" if field.get("before_missing") else fmt(field["before"])
                after = "nicht vorhanden" if field.get("after_missing") else fmt(field["after"])
                field_name = FIELD_NAMES.get(field["field"], field["field"])
                lines.append(f"- **{esc(field_name)}** ({CATEGORIES[field['category']]}): {before} → {after}{delta}")
            if "details" in entry:
                for field, value in entry["details"].items():
                    lines.append(f"- {esc(field)}: {fmt(value)}")
            if key == "learnsets":
                lines += pool_lines("Attacken", entry["moves"])
        if membership_only:
            lines += ["", f"{membership_only} Items mit ausschließlich geänderter Regulation-Zuordnung "
                      "(siehe Regulation-Pools oben)."]
    lines += ["", "## Usage, Sprites und Dateien", ""]
    usage = report["usage"]
    if not usage["datasets"]:
        lines.append("- Keine geänderten Usage-Datensätze.")
    for dataset in usage["datasets"]:
        lines.append(f"- {esc(dataset['regulation_id'])}: {fmt(dataset['before'])} → {fmt(dataset['after'])}")
    if usage["metadata_changed"] or usage["current_before"] != usage["current_after"]:
        lines.append("- Usage-Metadaten aktualisiert; keine Aussage über Spielmechaniken.")
    lines.append(f"- Neue HOME-Sprites: {len(report['new_sprites'])}.")
    lines.append(f"- Neue Listen-Sprites: {len(report.get('new_list_sprites', []))}.")
    lines += [f"- {esc(file)}" for file in report["changed_files"]] or ["- Keine geänderten Dateien."]
    if report["warnings"]:
        lines += ["", "## Warnungen", ""] + ["- " + esc(w) for w in report["warnings"]]
    lines += ["", "## Grenzen des Vergleichs", "",
              "- Der Bericht vergleicht gespeicherte Daten, nicht die Ausführung des Simulators. "
              "Unveränderte Beschreibungen bei geänderten, nicht exportierten Callback-Inhalten können unentdeckt bleiben.",
              "- Änderungen an Beschreibungen, Callback-Listen oder Effekt-Fingerprints sind Prüfhinweise, "
              "keine bestätigten Mechanikänderungen.",
              "- Der Bezug zur Regulation basiert auf den einzelnen legalen Pokémon und Items sowie deren "
              "Fähigkeiten und Movepools; er ersetzt keine Teamvalidierung.",
              "- Die Detaildaten und Metadatenfelder befinden sich in change_report.json.", ""]
    return "\n".join(lines)


def summary(report):
    """Small manifest/terminal summary, detailed changes remain in the report."""
    return {"current_before": report["current_transition"]["before"],
            "current_after": report["current_transition"]["after"],
            "counts": {name: section["counts"] | {
                "mechanics": section["by_category"].get("mechanics", 0),
                "review": section["by_category"].get("review", 0)}
                for name, section in report["sections"].items()}}
