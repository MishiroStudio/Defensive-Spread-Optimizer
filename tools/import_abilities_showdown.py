"""Showdown-centered ability localization, step 3c (version 1).

Keep the stable application/legacy ability identity separate from Showdown's
number. Ability assignment/legality and battle-engine callbacks are not changed.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import json
import re
from typing import Any

if __package__:
    from .ability_localization import effect_fingerprint, reviewed_german
    from .showdown_data import validate_snapshot
else:
    from ability_localization import effect_fingerprint, reviewed_german
    from showdown_data import validate_snapshot

BASELINE_COMMIT = "8d01c971dc3896917e331e34fa43fe266fc71f93"
# Existing catalog uses the current German game names. Do not replace these
# with the exact known older client translations. A future corrected client
# localization can still take priority.
NAME_CONFLICTS = {
    "own-tempo": ("Tempomacher", "Gleichmut"),
    "tangled-feet": ("Fußangel", "Taumelschritt"),
    "poison-heal": ("Aufheber", "Giftheilung"),
    "snow-warning": ("Hagelalarm", "Schneeschauer"),
    "symbiosis": ("Nutznießer", "Symbiose"),
}
# Existing single entry represents four different battle-only Showdown keys.
# Preserve its application ID instead of inventing or reusing four numeric IDs.
ASPECTS = {
    "embodyaspectteal": ("Teal", "Speed", "Türkisgrüne Maske", "Initiative"),
    "embodyaspectwellspring": ("Wellspring", "Special Defense", "Brunnenmaske", "Spezial-Verteidigung"),
    "embodyaspecthearthflame": ("Hearthflame", "Attack", "Ofenmaske", "Angriff"),
    "embodyaspectcornerstone": ("Cornerstone", "Defense", "Fundamentmaske", "Verteidigung"),
}
REQUIRED_TEXT_FIELDS = ("name_en", "name_de", "description_en", "description_de")


def to_id(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def localized(entry: dict, language: str, fields: tuple[str, ...]) -> str:
    text = entry.get("text", {})
    for field in fields:
        value = text.get(language, {}).get(field)
        if isinstance(value, str) and value.strip():
            if language != "de" or text.get("de_status", {}).get(field) == "showdown_de":
                return " ".join(value.split())
    return ""


def validate_catalog(records: list[dict]) -> None:
    if not isinstance(records, list) or not records:
        raise ValueError("Empty or invalid ability catalog")
    ids, names = set(), set()
    for record in records:
        key, number = record.get("api_name"), record.get("ability_id")
        if not isinstance(key, str) or not key or key in names:
            raise ValueError(f"Missing/duplicate ability slug: {key}")
        if type(number) is not int or number < 1 or number in ids:
            raise ValueError(f"Invalid/duplicate application ability ID: {number} ({key})")
        for field in REQUIRED_TEXT_FIELDS:
            if not isinstance(record.get(field), str) or not record[field].strip():
                raise ValueError(f"{key}: missing {field}")
        for field in ("name_de_is_fallback", "description_de_is_fallback"):
            if field in record and type(record[field]) is not bool:
                raise ValueError(f"{key}: invalid {field}")
        ids.add(number)
        names.add(key)


def pokemon_references(pokemon: list[dict]) -> dict[str, list[dict]]:
    if not isinstance(pokemon, list) or not pokemon:
        raise ValueError("Empty or invalid Pokémon catalog")
    refs: dict[str, list[dict]] = defaultdict(list)
    for species in pokemon:
        for form in species["forms"]:
            for reference in form["abilities"]:
                slug = reference.get("api_name")
                if not isinstance(slug, str) or not slug:
                    raise ValueError(f"Missing ability slug in {form['api_name']}")
                refs[slug].append(reference)
    return dict(refs)


def update_reference_names(pokemon: list[dict], catalog: list[dict]) -> tuple[list[dict], int, list[str]]:
    """Only update display names, never ability slots or form membership."""
    result = deepcopy(pokemon)
    refs = pokemon_references(result)
    by_name = {item["api_name"]: item for item in catalog}
    missing = sorted(refs.keys() - by_name.keys())
    changed = 0
    for slug, references in refs.items():
        if slug not in by_name:
            continue
        target = by_name[slug]
        for reference in references:
            if any(reference.get(field) != target[field] for field in ("name_en", "name_de")):
                changed += 1
                for field in ("name_en", "name_de"):
                    reference[field] = target[field]
    return result, changed, missing


def _source(record: dict) -> dict:
    source = record.get("source", {})
    return source if isinstance(source, dict) else {}


def _has_german(record: dict, field: str) -> bool:
    value = record.get(field + "_de", "")
    return (isinstance(value, str) and bool(value.strip())
            and not record.get(field + "_de_is_fallback", value == record.get(field + "_en"))
            and value != record.get(field + "_en"))


def _fallback_valid(old: dict, fingerprint: str, commit: str) -> bool:
    # First migration may reuse the reviewed existing catalog only against the
    # specific baseline used for the audit. Later imports retain DE only if
    # both English Showdown description fields are unchanged.
    source = _source(old)
    if "showdown_effect_hash" in source:
        return source["showdown_effect_hash"] == fingerprint
    return commit == BASELINE_COMMIT


def _aggregate_aspect(old: dict, table: dict, commit: str) -> dict:
    variants = []
    hashes = []
    for key, (mask, stat, _, _) in ASPECTS.items():
        entry = table.get(key)
        expected = f"Terastallized {mask} Mask Ogerpon: On switch-in, {stat} is raised by 1 stage."
        if (not entry or localized(entry, "en", ("desc",)) != expected
                or localized(entry, "en", ("shortDesc",)) != expected):
            raise ValueError("Embody Aspect variant effect changed; review aggregate ability")
        hashes.append(effect_fingerprint(entry))
        variants.append({"showdown_id": key, "showdown_num": entry["data"]["num"]})
    fingerprint = hashlib.sha256("|".join(hashes).encode()).hexdigest()
    result = deepcopy(old)
    result.update(
        name_en="Embody Aspect", name_de="Erinnerungskraft",
        description_en=("Terastallized Ogerpon gains 1 stat stage when it switches in: Speed with "
                        "the Teal Mask, Special Defense with the Wellspring Mask, Attack with the "
                        "Hearthflame Mask, or Defense with the Cornerstone Mask."),
        description_de=("Terakristallisiertes Ogerpon erhöht beim Einwechseln einen Statuswert um "
                        "1 Stufe: Initiative mit der Türkisgrünen Maske, Spezial-Verteidigung mit "
                        "der Brunnenmaske, Angriff mit der Ofenmaske oder Verteidigung mit der Fundamentmaske."),
        name_de_is_fallback=False, description_de_is_fallback=False,
        showdown_variants=variants,
        source={
            "database": "pokemon-showdown", "showdown_commit": commit,
            "showdown_effect_hash": fingerprint,
            "identity_source": _source(old).get("identity_source", "existing_catalog"),
            "field_sources": {"name_en": "existing_aggregate", "name_de": "existing_aggregate",
                              "description_en": "showdown_aggregate", "description_de": "reviewed_translation"},
        },
    )
    return result


def _merge_ability(old: dict, key: str, entry: dict, commit: str, *, is_new: bool = False) -> dict:
    # Import the old curated fallback lazily so import_abilities.py can also
    # be called directly from the CLI without cyclical top-level imports.
    if __package__:
        from .import_abilities import CHAMPIONS_ABILITY_OVERRIDES
    else:
        from import_abilities import CHAMPIONS_ABILITY_OVERRIDES

    name = old["api_name"]
    data = entry["data"]
    if type(data.get("num")) is not int or data["num"] <= 0:
        raise ValueError(f"{name}: invalid Showdown ability number")
    en_name = localized(entry, "en", ("name",)) or data.get("name")
    description = localized(entry, "en", ("desc", "shortDesc"))
    if not isinstance(en_name, str) or not en_name.strip() or not description:
        raise ValueError(f"{name}: missing English Showdown text")
    if to_id(en_name) != key:
        raise ValueError(f"{name}: Showdown key/name mismatch: {key}, {en_name}")

    result = deepcopy(old)
    fingerprint = effect_fingerprint(entry)
    unchanged = _fallback_valid(old, fingerprint, commit)
    fields = {"name_en": "showdown_en", "description_en": "showdown_en"}
    de_name = localized(entry, "de", ("name",))
    conflict = NAME_CONFLICTS.get(name)
    if conflict and de_name == conflict[0]:
        de_name, fields["name_de"] = conflict[1], "reviewed_name_override"
    elif de_name:
        fields["name_de"] = "showdown_de"
    elif _has_german(old, "name"):
        previous_name_source = _source(old).get("field_sources", {}).get("name_de")
        de_name, fields["name_de"] = old["name_de"], (
            "existing_pokemon_de" if is_new or previous_name_source == "existing_pokemon_de" else "existing_catalog_de"
        )
    else:
        de_name, fields["name_de"] = en_name, "english_fallback"

    # The current client describes Run Away as noncompetitive even though
    # its Champions trapping callbacks exist. Keep the prior reviewed effect
    # until Showdown supplies an actual description. For two field-only
    # abilities, preserve the meaningful legacy text instead of deleting it.
    callbacks = entry.get("omitted_callbacks", [])
    run_away_override = (
        name == "run-away" and description == "No competitive use."
        and {"onTrapPokemon", "onMaybeTrapPokemon"}.issubset(callbacks)
    )
    if (_source(old).get("field_sources", {}).get("description_en") == "reviewed_champions_override"
            and not run_away_override):
        # Even if the generic English string has not changed, removal of the
        # trapping hooks invalidates this special-case translation.
        unchanged = False
    if run_away_override:
        description = CHAMPIONS_ABILITY_OVERRIDES[name]["description_en"]
        fields["description_en"] = "reviewed_champions_override"
    elif description == "No competitive use." and name in {"honey-gather", "ball-fetch"}:
        if unchanged and old.get("description_en") and old["description_en"] != description:
            description = old["description_en"]
            fields["description_en"] = "existing_field_effect"

    de_description = localized(entry, "de", ("desc", "shortDesc"))
    if run_away_override:
        # The verified text is generic for this ability, not its mod effect.
        de_description = CHAMPIONS_ABILITY_OVERRIDES[name]["description_de"]
        fields["description_de"] = "reviewed_champions_override"
    elif de_description:
        fields["description_de"] = "showdown_de"
    elif translation := reviewed_german(name, entry):
        de_description, fields["description_de"] = translation, "reviewed_translation"
    elif unchanged and _has_german(old, "description"):
        de_description = old["description_de"]
        fields["description_de"] = "existing_catalog_de"
    else:
        # Do not keep German text describing an old effect after a buff/nerf.
        de_description, fields["description_de"] = description, "english_fallback"

    result.update(
        name_en=en_name, name_de=de_name, description_en=description, description_de=de_description,
        name_de_is_fallback=fields["name_de"] == "english_fallback",
        description_de_is_fallback=fields["description_de"] == "english_fallback",
        showdown_id=key, showdown_num=data["num"], showdown_flags=deepcopy(data.get("flags", {})),
        showdown_nonstandard=data.get("isNonstandard"), showdown_rating=data.get("rating"),
        showdown_omitted_callbacks=sorted(set(callbacks)),
        source={
            "database": "pokemon-showdown", "showdown_commit": commit,
            "showdown_effect_hash": fingerprint,
            "identity_source": _source(old).get("identity_source", "showdown_num" if is_new else "existing_catalog"),
            "field_sources": fields,
        },
    )
    result.pop("showdown_variants", None)
    if result["ability_id"] != old["ability_id"] or result["api_name"] != old["api_name"]:
        raise ValueError(f"{name}: existing ability identity changed")
    return result


def migrate_catalog(records: list[dict], pokemon: list[dict], snapshot: dict) -> tuple[list[dict], list[dict], dict]:
    commit = snapshot.get("commit", "")
    validate_snapshot(snapshot, commit)
    validate_catalog(records)
    refs = pokemon_references(pokemon)
    table = snapshot["tables"]["Abilities"]
    blockers, changes, new_abilities, number_differences, effect_changes = [], [], [], [], []
    covered: set[str] = set()
    output: list[dict] = []
    used_names = {r["api_name"] for r in records}
    used_ids = {r["ability_id"] for r in records}
    snapshot_numbers = Counter(entry["data"].get("num") for entry in table.values()
                               if type(entry["data"].get("num")) is int)

    for old in records:
        name = old["api_name"]
        key = to_id(name)
        try:
            if name == "embody-aspect" and key not in table:
                item = _aggregate_aspect(old, table, commit)
                covered.update(ASPECTS)
            elif key in table:
                if key in covered:
                    raise ValueError(f"{name}: duplicate Showdown ability mapping: {key}")
                covered.add(key)
                item = _merge_ability(old, key, table[key], commit)
            else:
                raise ValueError(f"{name}: missing Showdown ability (existing ID retained)")
        except ValueError as error:
            blockers.append(str(error))
            output.append(deepcopy(old))
            continue
        output.append(item)
        if "showdown_num" in item and item["ability_id"] != item["showdown_num"]:
            number_differences.append({"api_name": name, "ability_id": item["ability_id"], "showdown_num": item["showdown_num"]})
        if item != old:
            changes.append({"api_name": name, "changed_fields": sorted(k for k in item if item.get(k) != old.get(k) or k not in old)})
        if _source(old).get("showdown_effect_hash") not in {None, _source(item).get("showdown_effect_hash")}:
            effect_changes.append({"api_name": name, "description_en_old": old["description_en"], "description_en_new": item["description_en"],
                                   "description_de_source": _source(item)["field_sources"]["description_de"]})

    # Discover only referenced abilities with a unique, safe local numeric ID.
    # A Showdown number is not necessarily the PokéAPI number: never renumber
    # an existing catalog record and never silently allocate a collision.
    for name in sorted(refs.keys() - used_names):
        key = to_id(name)
        entry = table.get(key)
        if not entry or key in covered:
            blockers.append(f"{name}: unknown or ambiguous ability reference")
            continue
        data = entry["data"]
        number = data.get("num")
        if (type(number) is not int or number <= 0 or number in used_ids
                or snapshot_numbers[number] != 1
                or data.get("isNonstandard") not in {None, "Unobtainable"}):
            blockers.append(f"{name}: cannot assign a safe identity (Showdown number {number})")
            continue
        reference = next((r for r in refs[name] if _has_german(r, "name")), refs[name][0])
        old = {"ability_id": number, "api_name": name, "name_en": reference.get("name_en", ""),
               "name_de": reference.get("name_de", ""), "description_en": "", "description_de": ""}
        try:
            item = _merge_ability(old, key, entry, commit, is_new=True)
        except ValueError as error:
            blockers.append(str(error))
            continue
        output.append(item)
        used_ids.add(number)
        covered.add(key)
        new_abilities.append({"api_name": name, "ability_id": number, "showdown_id": key})

    # Flag an available but unrepresented new ability, instead of guessing a
    # PokéAPI slug or adding battle-only/custom abilities to the catalog.
    new_available = sorted(key for key, entry in table.items() if key not in covered
                          and not entry["data"].get("isNonstandard")
                          and type(entry["data"].get("num")) is int and entry["data"]["num"] > 0)
    blockers.extend(f"{key}: new mod-available ability not represented by Pokémon catalog" for key in new_available)
    output.sort(key=lambda i: i["ability_id"])
    validate_catalog(output)
    updated_pokemon, reference_changes, unresolved = update_reference_names(pokemon, output)
    blockers.extend(f"{name}: missing ability record" for name in unresolved)
    counts = Counter(f"{field}:{source}" for item in output
                     for field, source in _source(item).get("field_sources", {}).items())
    report = {
        "step": "3c", "commit": commit, "catalog_size": len(output),
        "existing_records": len(records), "changed_records": len(changes),
        "new_abilities": new_abilities, "updated_pokemon_ability_names": reference_changes,
        "pokemon_ability_reference_count": sum(map(len, refs.values())),
        "unresolved_pokemon_abilities": unresolved, "new_unmapped_mod_abilities": new_available,
        "source_counts": dict(sorted(counts.items())), "showdown_number_differences": number_differences,
        "name_de_english_fallbacks": [i["api_name"] for i in output if i.get("name_de_is_fallback")],
        "description_de_english_fallbacks": [i["api_name"] for i in output if i.get("description_de_is_fallback")],
        "effect_changes_since_previous_snapshot": effect_changes,
        "blockers": blockers, "changes": changes,
    }
    return output, updated_pokemon, report
