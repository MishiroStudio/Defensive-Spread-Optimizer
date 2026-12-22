"""Cordy's Lab snapshot-based move migration, step 3d (version 1).

The Champions Dex is authoritative for currently available moves. Other games'
values remain the last exported values from their own Dex, rather than being
silently replaced with Champions' inherited (possibly unusable) data.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import os
import tempfile

if __package__:
    from . import import_moves as legacy
    from .showdown_data import validate_snapshot
else:
    import import_moves as legacy
    from showdown_data import validate_snapshot

CACHE = legacy.PROJECT_DIRECTORY / ".cache" / "move-migration" / "step3d"
# Text-keyed, not move-keyed: changes to the effect cannot keep a stale override.
TRANSLATIONS = {
    "Fails unless a Berry is held. User eats Berry, Def +2.":
        "Der Anwender muss eine Beere tragen. Er isst sie und erhöht seine Verteidigung um 2 Stufen.",
}


def text(entry: dict, language: str, field: str) -> str:
    if language == "de" and entry["text"]["de_status"].get(field) != "showdown_de":
        return ""
    value = entry["text"].get(language, {}).get(field)
    return value.strip() if isinstance(value, str) else ""


def typography(value: str) -> str:
    # Only the multiplication sign differs in numerous updated descriptions.
    # Do not normalize numbers, punctuation, negation, or effect wording.
    return value.replace("×", "x")


def names(old: dict, entry: dict) -> tuple[str, str, bool, str]:
    english = text(entry, "en", "name") or entry["data"]["name"]
    german = text(entry, "de", "name")
    if german:
        return english, german, False, "showdown_de"
    if old.get("name_de") and not old.get("name_de_is_fallback") and old["name_de"] != old.get("name_en"):
        return english, old["name_de"], False, "existing_catalog"
    return english, english, True, "english_fallback"


def german_summary(old: dict, entry: dict, summary: str) -> tuple[str, bool, str]:
    localized = text(entry, "de", "shortDesc")
    if localized:
        return localized, False, "showdown_de"
    effects = old.get("effects", {})
    previous_en = effects.get("summary_en", "")
    if (summary and typography(previous_en) == typography(summary)
            and effects.get("summary_de") and not effects.get("summary_de_is_fallback")):
        previous_source = old.get("source", {}).get("summary_de_source", "existing_catalog")
        # A previous Showdown translation is still a usable cached translation.
        return effects["summary_de"], False, ("cached_showdown_de" if previous_source == "showdown_de" else previous_source)
    for candidate in (summary, typography(summary)):
        translation = TRANSLATIONS.get(candidate) or legacy.SUMMARY_DE_TRANSLATIONS.get(candidate)
        if translation:
            return translation, False, "translation_catalog"
    return summary, bool(summary), "english_fallback" if summary else "missing"


def obj(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def normalized_effects(entry: dict) -> dict:
    raw = entry["data"]
    omitted = entry["omitted_callbacks"]
    # Preserve the old public JSON shape. The shared snapshot records nested
    # callback paths separately; never execute or serialize JS functions.
    callbacks = sorted(name for name in omitted if "." not in name)
    secondaries = raw.get("secondaries")
    prefix = "secondaries"
    if secondaries is None:
        secondaries = [raw["secondary"]] if raw.get("secondary") else []
        prefix = "secondary"
    if not isinstance(secondaries, list):
        raise ValueError(f"{raw['name']}: invalid secondaries")
    effects = []
    for index, effect in enumerate(secondaries):
        path = f"{prefix}.{index}" if prefix == "secondaries" else prefix
        effects.append({
            "chance": effect.get("chance", 100), "status": effect.get("status"),
            "volatile_status": effect.get("volatileStatus"),
            "stat_changes": obj(effect.get("boosts")),
            "self_stat_changes": obj(obj(effect.get("self")).get("boosts")),
            "has_custom_logic": any(p.startswith(path + ".") and "." not in p[len(path) + 1:]
                                    for p in omitted),
        })
    dynamic_source = "attacker_item.fling_power" if raw["name"] == "Fling" else None
    summary = text(entry, "en", "shortDesc") or text(entry, "en", "desc")
    result = {
        "summary_en": summary,
        "description_en": text(entry, "en", "desc") or summary,
        "status": raw.get("status"), "volatile_status": raw.get("volatileStatus"),
        "stat_changes": obj(raw.get("boosts")),
        "self_stat_changes": obj(obj(raw.get("self")).get("boosts") or obj(raw.get("selfBoost")).get("boosts")),
        "secondary_effects": effects,
        "drain": raw.get("drain"), "recoil": raw.get("recoil"), "healing": raw.get("heal"),
        "multi_hit": raw.get("multihit"), "checks_accuracy_per_hit": bool(raw.get("multiaccuracy")),
        "fixed_damage": raw.get("damage") if type(raw.get("damage")) in (int, float, str) else None,
        "one_hit_ko": raw.get("ohko", False), "critical_hit_ratio": raw.get("critRatio", 1),
        "always_critical": bool(raw.get("willCrit")), "self_switch": raw.get("selfSwitch", False),
        "force_switch": bool(raw.get("forceSwitch")), "self_destruct": raw.get("selfdestruct"),
        "breaks_protect": bool(raw.get("breaksProtect")), "ignores_ability": bool(raw.get("ignoreAbility")),
        "ignores_defense": bool(raw.get("ignoreDefensive")), "ignores_evasion": bool(raw.get("ignoreEvasion")),
        "thaws_target": bool(raw.get("thawsTarget")), "weather": raw.get("weather"), "terrain": raw.get("terrain"),
        "pseudo_weather": raw.get("pseudoWeather"), "side_condition": raw.get("sideCondition"),
        "slot_condition": raw.get("slotCondition"),
        "dynamic_power": bool(dynamic_source or "basePowerCallback" in callbacks or "onBasePower" in callbacks),
        "dynamic_damage": "damageCallback" in callbacks,
        "has_custom_logic": bool(callbacks), "callback_fields": callbacks,
    }
    if dynamic_source:
        result["dynamic_power_source"] = dynamic_source
    if text(entry, "de", "desc"):
        result["description_de"] = text(entry, "de", "desc")
    return result


def current_move(old: dict, key: str, entry: dict, commit: str) -> dict:
    raw = entry["data"]
    if raw["num"] != old.get("move_id", raw["num"]):
        raise ValueError(f"{key}: Showdown number changed; stable ID must be reviewed")
    if (type(raw["num"]) is not int or raw["num"] <= 0 or raw["num"] == 1000
            or type(raw["pp"]) is not int or raw["pp"] <= 0
            or not (raw["accuracy"] is True or type(raw["accuracy"]) in (int, float))):
        raise ValueError(f"{key}: invalid move number, PP or accuracy")
    en, de, fallback, name_source = names(old, entry)
    effects = normalized_effects(entry)
    summary_de, summary_fallback, summary_source = german_summary(old, entry, effects["summary_en"])
    effects.update(summary_de=summary_de, summary_de_is_fallback=summary_fallback)
    pp = raw["pp"]
    no_boost = bool(raw.get("noPPBoosts"))
    cap = min(pp, 20)
    # This is the existing Champions display rule, NOT the older games' PP.
    champions_pp = cap if no_boost else (cap / 5 + 1) * 4
    pp_sources = dict(old.get("pp_by_source", {}))
    pp_sources["champions"] = int(champions_pp) if float(champions_pp).is_integer() else champions_pp
    result = deepcopy(old)
    result.update(
        move_id=raw["num"], api_name=key, name_en=en, name_de=de,
        name_de_is_fallback=fallback, type=raw["type"].lower(), category=raw["category"].lower(),
        power=raw["basePower"] if raw["basePower"] > 0 else None,
        accuracy=None if raw["accuracy"] is True else raw["accuracy"], always_hits=raw["accuracy"] is True,
        pp=pp, max_pp=pp if no_boost else pp * 8 // 5, pp_ups_allowed=not no_boost,
        pp_by_source=pp_sources, priority=raw["priority"], target=raw["target"],
        properties=sorted(flag for flag, enabled in raw["flags"].items() if enabled),
        is_spread_move=raw["target"] in ("allAdjacent", "allAdjacentFoes"),
        # Schema 1 doesn't export the set of mod-local overrides. Keep the
        # legacy indicator, rather than conflating all current moves with buffs.
        champions_modified=old.get("champions_modified", False),
        values_source="champions", effects=effects,
        source={
            "database": "pokemon-showdown", "version": "git-" + commit, "commit": commit,
            "mod": "champions", "showdown_id": key, "showdown_num": raw["num"],
            "name_de_source": name_source, "summary_de_source": summary_source,
            "champions_modified_basis": "legacy_indicator",
        },
    )
    return result


def migrate_catalog(records: list[dict], learnsets: list[dict], snapshot: dict) -> tuple[list[dict], dict]:
    commit = snapshot["commit"]
    validate_snapshot(snapshot, commit)
    legacy.validate_moves(records)
    if not isinstance(learnsets, list) or not learnsets:
        raise ValueError("Missing or empty learnset catalog")
    table = snapshot["tables"]["Moves"]
    old_by_key = {old["api_name"]: old for old in records}
    ids = {old["move_id"]: old["api_name"] for old in records}
    result = []
    blockers = []
    new = []
    changes = []
    missing = []
    for old in records:
        key = old["api_name"]
        entry = table.get(key)
        if entry is None:
            missing.append(key)
            if old["values_source"] == "champions":
                blockers.append(f"{key}: current Champions move missing from snapshot")
            result.append(deepcopy(old))
            continue
        raw = entry["data"]
        if raw.get("num") != old["move_id"]:
            blockers.append(f"{key}: Showdown number {raw.get('num')} != stable ID {old['move_id']}")
            result.append(deepcopy(old))
            continue
        if not raw.get("isNonstandard"):
            updated = current_move(old, key, entry, commit)
        else:
            if old["values_source"] == "champions":
                blockers.append(f"{key}: no longer available in Champions; review fallback Dex and learnsets")
            # Names are game-independent; values and their descriptions are not.
            updated = deepcopy(old)
            en, de, fallback, source = names(old, entry)
            updated.update(name_en=en, name_de=de, name_de_is_fallback=fallback)
            updated["source"].update(name_de_source=source, localization_snapshot_commit=commit)
        result.append(updated)
        fields = {}
        for field in ("name_en", "name_de", "type", "category", "power", "accuracy", "always_hits",
                      "pp", "max_pp", "pp_ups_allowed", "pp_by_source", "priority", "target",
                      "properties", "is_spread_move", "values_source"):
            if old.get(field) != updated.get(field):
                fields[field] = {"before": old.get(field), "after": updated.get(field)}
        for field in sorted(old["effects"].keys() | updated["effects"].keys()):
            if old["effects"].get(field) != updated["effects"].get(field):
                fields["effects." + field] = {"before": old["effects"].get(field), "after": updated["effects"].get(field)}
        if fields:
            changes.append({"move_id": old["move_id"], "api_name": key, "fields": fields})

    for key, entry in sorted(table.items()):
        raw = entry["data"]
        if key in old_by_key or raw.get("isNonstandard") or raw.get("num", 0) <= 0 or raw.get("num") == 1000:
            continue
        if raw["num"] in ids:
            blockers.append(f"{key}: new move ID {raw['num']} collides with {ids[raw['num']]}")
            continue
        updated = current_move({}, key, entry, commit)
        result.append(updated)
        new.append(key)
        ids[raw["num"]] = key

    result.sort(key=lambda move: move["move_id"])
    legacy.validate_moves(result)
    referenced = {move_id for record in learnsets for move_id in record["move_ids"]}
    dangling = sorted(referenced - ids.keys())
    if dangling:
        blockers.append(f"Learnsets refer to missing move IDs: {dangling}")
    report = {
        "snapshot_commit": commit, "previous_count": len(records), "move_count": len(result),
        "values_sources": dict(Counter(move["values_source"] for move in result)),
        "new_moves": new, "changed_moves": len(changes),
        "german_name_sources": dict(Counter(m["source"].get("name_de_source", "existing_catalog") for m in result)),
        "champions_german_summary_sources": dict(Counter(m["source"]["summary_de_source"] for m in result
            if m["values_source"] == "champions" and "summary_de_source" in m["source"])),
        "german_name_fallbacks": [m["api_name"] for m in result if m["name_de_is_fallback"]],
        "german_summary_fallbacks": [m["api_name"] for m in result if m["effects"]["summary_de_is_fallback"]],
        "learnset_count": len(learnsets), "referenced_move_ids": len(referenced),
        "missing_from_snapshot": missing, "blockers": blockers, "changes": changes,
    }
    return result, report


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


def json_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=4) + "\n").encode("utf-8")


def import_moves(snapshot: dict, *, apply: bool = False,
                 data_directory: Path = legacy.DATA_DIRECTORY,
                 cache_directory: Path = CACHE) -> tuple[list[dict], dict]:
    path = data_directory / "moves.json"
    learnsets_path = data_directory / "learnsets.json"
    original = path.read_bytes()
    learnset_original = learnsets_path.read_bytes()
    old = json.loads(original)
    result, report = migrate_catalog(old, json.loads(learnset_original), snapshot)
    atomic_write(cache_directory / "moves_preview.json", json_bytes(result))
    report_path = cache_directory / "moves_import_report.json"
    atomic_write(report_path, json_bytes(report))
    if report["blockers"]:
        raise ValueError(f"Move migration blocked; inspect {report_path}")
    if apply:
        if path.read_bytes() != original or learnsets_path.read_bytes() != learnset_original:
            raise ValueError("Production data changed during import; rerun preview")
        backup = cache_directory / "moves.json.before-step3d"
        if not backup.exists():
            atomic_write(backup, original)
        if result != old:
            atomic_write(path, json_bytes(result))
    return result, report
